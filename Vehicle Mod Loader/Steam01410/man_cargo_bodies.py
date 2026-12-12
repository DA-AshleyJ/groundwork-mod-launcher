"""Build three steel cargo bodies on the MAN's calibrated roller frame."""
from math import cos, sin
from struct import pack

from man_tipper_asset_01410 import read, write_model

# Linear base colours. The rake follows the parked deck, as do its rail caps.
PAINT = {"dropside": (.91, .15, .018), "cage": (.028, .32, .185),
         "bolster": (.98, .55, .026), "frame": (.048, .068, .083),
         "zinc": (.45, .51, .54), "reflector": (1., .82, .55),
         "red": (.88, .018, .009)}


def steelwork(style):
    """Yield material, centre and full dimensions in the level load space."""
    for sign in (-1, 1):
        x = 1.183*sign
        def rail(material, depth, y, z, width, height, length):
            return (material, (x + sign*depth, y, z), (width, height, length))
        yield rail("frame", 0, -.035, 1.708, .092, .13, 4.87)
        for z in (-.61, .28, 1.16, 2.04, 2.92, 3.8):
            yield rail("reflector", .048, -.027, z, .006, .041, .17)
        if style == "bolster":
            for z in (-.5, 1., 2.5, 3.99):
                yield rail("frame", -.016, .06, z, .156, .24, .174)
                yield rail(style, -.016, .84, z, .105, 1.67, .11)
                yield rail("frame", -.016, 1.675, z, .115, .032, .126)
                for k in range(3):
                    yield rail("red" if k==1 else "reflector", -.016, 1.39+k*.08, z, .108, .074, .113)
                yield rail("zinc", .068, .098, z, .02, .044, .044)
            continue
        height = .54 if style=="dropside" else 1.48
        for z in (-.68, .92, 2.52, 4.12):
            yield rail("frame", 0, height/2, z, .09, height+.045, .083)
            yield rail("zinc", 0, height+.03, z, .093, .02, .087)
        for z in (.12,1.72,3.32):
            yield rail(style, 0, height-.01, z, .073, .063, 1.53)
            yield rail(style, 0, .044, z, .065, .085, 1.53)
            if style=="dropside":
                yield rail(style, -.02, .285, z, .034, .44, 1.53)
                for row in range(3):
                    yield rail(style, .012, .15+.115*row, z, .034, .045, 1.5)
                for side in (-1,1):
                    yield rail("zinc", .045, .39, z+side*.678, .025, .142, .056)
                    yield rail("frame", .067, .415, z+side*.678, .022, .024, .119)
                    yield rail("zinc", .044, .054, z+side*.49, .045, .077, .152)
            else:
                yield rail(style, 0, .725, z, .05, .05, 1.53)
                for i in range(14):
                    yield rail(style, 0, .747, z+(i-6.5)*.104, .013, 1.35, .014)
                for i in range(11):
                    yield rail(style, 0, .157+i*.118, z, .014, .013, 1.53)


def cargo_body(base, style):
    if style not in ("bolster","dropside","cage"):
        raise ValueError(style)
    doc, data = read(base)
    binary = bytearray(data)
    node = next(n for n in doc["nodes"] if n["name"]=="Lowboy_Trailer")
    mesh = doc["meshes"][node["mesh"]]
    mesh["name"] = "MAN " + style
    parts = {}
    c,s=cos(.03823376),sin(.03823376)

    def rotate(x,y,z):
        return x,c*y-s*z,s*y+c*z

    for paint,centre,dims in steelwork(style):
        xyz,normals,indices = parts.setdefault(paint, ([],[],[]))
        for axis in range(3):
            for sign in (-1,1):
                u,v=(axis+sign)%3,(axis-sign)%3
                face=[0.,0.,0.]
                face[axis]=sign
                n=len(xyz)
                for a,b in ((-1,-1),(1,-1),(1,1),(-1,1)):
                    unit=list(face)
                    unit[u],unit[v]=a,b
                    x,y,z=rotate(*(pos+f*size*.5 for pos,f,size in zip(centre,unit,dims)))
                    xyz.append((x,y+.50709,z))
                    normals.append(rotate(*face))
                indices.extend((n,n+1,n+2,n,n+2,n+3))

    def add(values, scalar=False, bounds=False):
        start=len(binary)
        if scalar:
            binary.extend(pack("<%dI"%len(values),*values))
        else:
            binary.extend(b"".join(pack("<3f",*p) for p in values))
        entry=dict(bufferView=len(doc["bufferViews"]),componentType=5125 if scalar else 5126,
                   count=len(values),type="SCALAR" if scalar else "VEC3")
        if bounds:
            entry.update(min=list(map(min,zip(*values))),max=list(map(max,zip(*values))))
        doc["bufferViews"].append(dict(buffer=0,byteOffset=start,byteLength=len(binary)-start,
                                       target=34963 if scalar else 34962))
        doc["accessors"].append(entry)
        return len(doc["accessors"])-1

    for paint,(xyz,normals,indices) in parts.items():
        mesh["primitives"].append(dict(material=len(doc["materials"]),indices=add(indices,True),
            attributes=dict(POSITION=add(xyz,bounds=True),NORMAL=add(normals))))
        doc["materials"].append(dict(name="MAN_"+style+"_"+paint,
            pbrMetallicRoughness=dict(baseColorFactor=[*PAINT[paint],1.],
                metallicFactor=.56 if paint in ("zinc","frame") else .18,roughnessFactor=.43)))
    doc["buffers"][0]["byteLength"]=len(binary)
    return write_model(doc,binary)
