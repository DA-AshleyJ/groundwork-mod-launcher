"""Bounded point-cloud preview of embedded GLB geometry for the WinForms authoring view."""
import json
import math
import struct
from pathlib import Path
from vehicle_nodes import header
from vehicle_package import MAX_STOCK_MODEL

def multiply(a,b):
    return [sum(a[k*4+r]*b[c*4+k] for k in range(4)) for c in range(4) for r in range(4)]

def local(node):
    if 'matrix' in node:
        m=node['matrix']
        if len(m)!=16:return None
        return m
    x,y,z,w=node.get('rotation',[0,0,0,1])
    sx,sy,sz=node.get('scale',[1,1,1])
    tx,ty,tz=node.get('translation',[0,0,0])
    return [(1-2*(y*y+z*z))*sx,2*(x*y+z*w)*sx,2*(x*z-y*w)*sx,0,
            2*(x*y-z*w)*sy,(1-2*(x*x+z*z))*sy,2*(y*z+x*w)*sy,0,
            2*(x*z+y*w)*sz,2*(y*z-x*w)*sz,(1-2*(x*x+y*y))*sz,0,
            tx,ty,tz,1]

def preview(source, output, *, samples=48, triangles=False):
    path=Path(source)
    with path.open('rb') as stream:
        size=stream.seek(0,2);stream.seek(0)
        if size>MAX_STOCK_MODEL:raise ValueError('Model exceeds the 160 MiB preview limit.')
        doc,_=header(stream,size)
        length,kind=struct.unpack('<I4s',stream.read(8))
        if kind!=b'BIN\0':raise ValueError('Missing GLB binary buffer.')
        binary=stream.read(length)
    if len(binary)!=length:raise ValueError('Truncated GLB binary buffer.')
    nodes=doc['nodes'];meshes=doc['meshes'];accessors=doc['accessors'];views=doc['bufferViews']
    parents={}
    for i,node in enumerate(nodes):
        for child in node.get('children',[]):
            if child in parents:raise ValueError('Shared node in GLB hierarchy.')
            parents[child]=i
    identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
    world={}
    def matrix(i):
        if i in world:return world[i]
        if i<0 or i>=len(nodes):raise ValueError('Invalid node reference.')
        m=local(nodes[i]); parent=parents.get(i)
        world[i]=multiply(matrix(parent),m) if parent is not None else m
        return world[i]
    primitives = sum(len(meshes[node['mesh']]['primitives']) for node in nodes if 'mesh' in node)
    if primitives > 120000:
        raise ValueError("Too many primitives to preview.")
    budget = max(1, min(samples, 100000 // max(1, primitives)))
    points=[]
    geometries = bytearray()
    remaining = 800000
    for i,node in enumerate(nodes):
        if 'mesh' not in node:continue
        m=matrix(i)
        for primitive in meshes[node['mesh']]['primitives']:
            accessor=accessors[primitive['attributes']['POSITION']]
            if accessor['componentType']!=5126 or accessor['type']!='VEC3' or 'bufferView' not in accessor:continue
            view=views[accessor['bufferView']];stride=view.get('byteStride',12)
            if stride<12:continue
            start=view.get('byteOffset',0)+accessor.get('byteOffset',0)
            count=accessor['count'];step=max(1,(count+budget-1)//budget)
            if triangles:
                if primitive.get("mode", 4) != 4 or "sparse" in accessor:
                    raise ValueError("Triangle mesh required")
                remaining -= count
                if remaining < 0 or count < 1 or start < 0 or start+(count-1)*stride+12 > len(binary):
                    raise ValueError("Model too large for triangle view")
                if "indices" in primitive:
                    idx = accessors[primitive["indices"]]
                    fmt = {5121:"B",5123:"H",5125:"I"}[idx["componentType"]]
                    iv = views[idx["bufferView"]]
                    width = struct.calcsize("<"+fmt)
                    offset = iv.get("byteOffset",0)+idx.get("byteOffset",0)
                    length = idx["count"]
                    if ("sparse" in idx or idx["type"]!="SCALAR" or iv.get("byteStride",width)!=width
                            or length<1 or length>2400000 or offset<0 or offset+length*width>len(binary)):
                        raise ValueError("Invalid triangle indices")
                    indices = struct.unpack_from("<"+str(length)+fmt, binary, offset)
                else:
                    indices = range(count)
                if len(indices)%3 or max(indices)>=count or len(geometries)+12+12*count+4*len(indices)>8000000:
                    raise ValueError("Model exceeds the interactive triangle budget")
                geometries.extend(struct.pack("<III",i,count,len(indices)))
                geometries.extend(struct.pack("<"+str(len(indices))+"I",*indices))
                step = 1
            for j in range(0,count,step):
                off=start+j*stride
                if off+12>len(binary):raise ValueError('Position outside GLB buffer.')
                x,y,z=struct.unpack_from('<3f',binary,off)
                pos=(m[0]*x+m[4]*y+m[8]*z+m[12],m[1]*x+m[5]*y+m[9]*z+m[13],m[2]*x+m[6]*y+m[10]*z+m[14])
                if triangles:
                    if not all(math.isfinite(v) and abs(v)<1e7 for v in pos):
                        raise ValueError("Invalid model coordinates")
                    geometries.extend(struct.pack("<3f",*pos))
                elif all(math.isfinite(v) for v in pos):
                    points.append((i,*pos))
    if triangles and geometries:
        with Path(output).open("xb") as stream:
            stream.write(b"GWTR"+geometries)
        return len(geometries)
    if not points:raise ValueError('No previewable mesh positions.')
    if len(points)>120000:points=points[::math.ceil(len(points)/120000)]
    with Path(output).open('xb') as stream:
        stream.write(struct.pack('<4sII',b'GWPV',1,len(points)))
        for row in points:stream.write(struct.pack('<I3f',*row))
    return len(points)
