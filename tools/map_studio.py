"""Bounded map read/edit bridge for the native Mod Studio. Never extracts map paths."""
from array import array
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import math
import re
import sys
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from modkit import (ASSETS, MAP, archive_names, bounded_json, check, encode, finite,
                    map_manifest, map_content, placement_manifest, write_new, write_member)


def load(archive):
    names = archive_names(archive)
    if len(names) > 512 or sum(i.file_size for i in archive.infolist()) > 512*1024**2:
        raise ValueError("Map exceeds the editor size limit")
    meta = bounded_json(archive.open, "manifest.json")
    # Stock campaigns can be opened as a source, never exported under their reserved IDs.
    entries, dims = map_manifest(dict(meta, slug="editor-source"))
    if not set(entries.values()) <= set(names):
        raise ValueError("Map is missing required files")
    if dims["pointsX"]*dims["pointsZ"] > 4194304 or max(dims["pointsX"],dims["pointsZ"]) > 8192:
        raise ValueError("Terrain exceeds four million points or 8192 points on one axis")
    if map_content(archive.open, names, meta, entries, dims) != meta["contentHash"]:
        raise ValueError("Map content hash mismatch. Re-export a clean copy.")
    project = bounded_json(archive.open, "project.json", 64*1024**2)
    if len(project["entities"])+len(project["spawns"]) > 120000:
        raise ValueError("Map exceeds 120,000 objects")
    return meta, project, names


def catalogue(stock):
    with ZipFile(stock) as archive:
        doc = bounded_json(archive.open, "project.json", 64*1024**2)
    assets = {}
    for obj in doc["entities"]:
        key = obj.get("assetId", "")
        if re.fullmatch("[a-z0-9][a-z0-9_-]{0,79}", key):
            assets.setdefault(key, ("Prefabs", obj))
    for obj in doc["spawns"]:
        if obj.get("kind") == "item":
            key = obj["prototypeId"]
            for kind in ("Items", "Production Facilities"):
                if key in ASSETS[kind]:
                    assets[key] = kind, obj
    return assets


def floats(data):
    values = array("f")
    values.frombytes(data)
    if sys.byteorder != "little":
        values.byteswap()
    if not all(math.isfinite(v) and abs(v) < 100000 for v in values):
        raise ValueError("Invalid terrain height")
    return values


def describe(archive, meta, project, assets, folder):
    d = meta["dimensions"]
    entries = meta["entries"]
    count = d["pointsX"]*d["pointsZ"]
    heights = archive.read(entries["runtimeHeight"])
    floats(heights)
    def layer(key, size):
        if key not in entries:
            return bytes(size)
        data = archive.read(entries[key])
        if len(data) != size:
            raise ValueError(f"Invalid {key} layer")
        return data
    water = floats(layer("waterDepth", 4*count))
    with (folder/"terrain.bin").open("xb") as file:
        file.write(heights)
        file.write(layer("runtimeSurface",count))
        file.write(layer("protectedMask",count))
        file.write(bytes(1 if v > .025 else 0 for v in water))
    points = []
    for field in ("entities","spawns"):
        for obj in project[field]:
            key = obj.get("assetId") or obj.get("prototypeId") or obj.get("kind","marker")
            x,y,z = obj["position"]
            kind = "Prefabs" if field=="entities" else assets[key][0] if key in assets else obj.get("kind","spawn")
            points.append(dict(id=obj["id"], asset=key, label=obj.get("label") or key,
                               x=x,y=y,z=z, angle=obj.get("heading",0), scale=obj.get("scale",1),kind=kind))
    items = [dict(asset=k,kind=cat,label=obj.get("label") or k) for k,(cat,obj) in assets.items()]
    result = dict(slug=meta["slug"],name=meta["name"],digest=meta["contentHash"],dims=d,items=items,points=points)
    with (folder/"layout.json").open("x",encoding="utf8") as file:
        json.dump(result,file,allow_nan=False,separators=(",",":"))
    return meta["name"]


def position(row, dims):
    x,y,z = (row[k] for k in ("x","y","z"))
    if not all(finite(v) for v in (x,y,z,row["angle"],row["scale"])):
        raise ValueError("Transforms must be finite numbers")
    if not (dims["originX"] <= x <= dims["originX"]+dims["widthM"] and
            dims["originZ"] <= z <= dims["originZ"]+dims["lengthM"]):
        raise ValueError("A placement is outside the worksite")
    if not 0 < row["scale"] <= 8:
        raise ValueError("Use a scale above zero and up to 8")
    if not 1 <= len(row["label"]) <= 120 or not row["label"].isprintable():
        raise ValueError("Use a printable placement label of up to 120 characters")
    return [x,y,z]


def overlay(meta, recipe, assets, output):
    category = recipe["category"]
    rows = []
    for row in recipe["adds"]:
        if row["asset"] not in assets:
            raise ValueError("Unknown stock asset")
        if assets[row["asset"]][0]!=category:
            continue
        placement = dict(asset_id=row["asset"],label=row["label"],position=position(row,meta["dimensions"]),heading=row["angle"])
        if category=="Prefabs":
            placement["scale"]=row["scale"]
        rows.append(placement)
    doc = dict(format="groundwork-mod",version=1,name=recipe["name"],mod_id=recipe["slug"],
               category=category,target_map=meta["slug"],placements=rows)
    placement_manifest(doc)
    def write(stream):
        with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
            write_member(archive,"manifest.json",encode(doc))
    write_new(output,".gwsmod",write,check)
    return f"{len(rows)} placements for {meta['slug']}"


def place_objects(project, meta, recipe, assets):
    fields = ("entities","spawns")
    records = {obj["id"]:obj for field in fields for obj in project[field]}
    if len(records)!=sum(len(project[k]) for k in fields):
        raise ValueError("Source has duplicate object IDs")
    remove = set(recipe["removed"])
    if any(key not in records or not key.startswith("studio-") for key in remove):
        raise ValueError("Only Studio objects can be removed")
    for field in fields:
        project[field]=[obj for obj in project[field] if obj["id"] not in remove]
    for add in (False, True):
        for row in recipe["adds" if add else "moves"]:
            key = row["asset"]
            if add:
                if key not in assets:
                    raise ValueError("Unknown stock asset "+key)
                category,template=assets[key]
                prefab=category=="Prefabs"
                obj = {"assetId":key,"tags":[]} if prefab else dict(template)
                obj["id"]="studio-"+uuid4().hex
                project["entities" if prefab else "spawns"].append(obj)
            else:
                obj=records[row["id"]]
                prefab="assetId" in obj
            obj["position"]=position(row,meta["dimensions"])
            obj["heading"]=row["angle"]
            rotation=list(obj.get("rotation",[0,0,0]))
            rotation[1]=row["angle"]
            obj["rotation"]=rotation
            obj["label"]=row["label"]
            if prefab:
                obj["scale"]=row["scale"]
    for key in fields:
        meta["counts"][key]=len(project[key])


def terrain_changes(archive, meta, folder):
    dims=meta["dimensions"]
    entries=meta["entries"]
    count=dims["pointsX"]*dims["pointsZ"]
    runtime=entries["runtimeHeight"]
    base=entries["baseHeight"]
    file=folder/"edited.bin"
    if not file.exists():
        return {}
    if file.stat().st_size!=count*4:
        raise ValueError("Terrain dimensions changed")
    raw=file.read_bytes()
    updated=floats(raw)
    initial=floats(archive.read(runtime))
    base_values=floats(archive.read(base))
    mask=archive.read(entries["protectedMask"]) if "protectedMask" in entries else bytes(count)
    for i,(before,after) in enumerate(zip(initial,updated)):
        if before==after:
            continue
        if mask[i]:
            raise ValueError("Cannot sculpt protected ground")
        base_values[i]+=after-before
    if sys.byteorder!="little":
        base_values.byteswap()
    return {runtime:raw,base:base_values.tobytes()}


def save(archive, meta, project, names, assets, folder, output):
    recipe=bounded_json(lambda _: (folder/"edits.json").open("rb"),"edits.json",32*1024**2)
    if recipe["digest"]!=meta["contentHash"]:
        raise ValueError("Map changed since opening. Reopen before exporting.")
    if recipe.get("category"):
        return overlay(meta,recipe,assets,output)
    original=meta["slug"]
    if original==recipe["slug"] and original in ("main-map","main-map-v2"):
        raise ValueError("Give the map a new ID")
    for obj in (project,meta):
        obj.update(name=recipe["name"],slug=recipe["slug"])
    map_manifest(meta)
    if recipe["slug"]!=original:
        project["id"]=meta["id"]="map-"+str(uuid4())
    project["updatedAt"]=meta["updatedAt"]=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
    place_objects(project,meta,recipe,assets)
    changes=terrain_changes(archive,meta,folder)
    changes.update(surfaces(archive,meta,folder))
    changes["project.json"]=json.dumps(project,allow_nan=False,ensure_ascii=False,separators=(",",":")).encode("utf8")
    thumb=meta["entries"].get("thumbnail","")
    if thumb.endswith(".webp") and (folder/"preview.png").exists():
        from PIL import Image
        with Image.open(folder/"preview.png",formats=["PNG"]) as pic:
            if max(pic.size)>8192:
                raise ValueError("Preview too large")
            pic.thumbnail((1024,1024))
            buf=BytesIO()
            pic.convert("RGB").save(buf,format="WEBP",quality=89)
            changes[thumb]=buf.getvalue()
    write_archive(archive,meta,names,changes,output)
    return meta["name"]


def write_archive(archive,meta,names,changes,output):
    def write(stream):
        digest=sha256()
        for name in names:
            if name!="manifest.json":
                digest.update(changes[name] if name in changes else archive.read(name))
        meta["contentHash"]=digest.hexdigest()
        with ZipFile(stream,"w",ZIP_DEFLATED,compresslevel=4) as dest:
            write_member(dest,"manifest.json",encode(meta))
            for name in names:
                if name=="manifest.json":
                    continue
                raw=changes[name] if name in changes else archive.read(name)
                write_member(dest,name,raw)
    write_new(output,MAP,write,check)


def surfaces(archive, meta, folder):
    file = folder/"surface.bin"
    if not file.exists():
        return {}
    d, entries = meta["dimensions"], meta["entries"]
    w, h = d["pointsX"], d["pointsZ"]
    if file.stat().st_size != w*h:
        raise ValueError("Invalid painted surface grid")
    pixels = file.read_bytes()
    old = archive.read(entries["runtimeSurface"])
    mask = archive.read(entries["protectedMask"]) if "protectedMask" in entries else bytes(w*h)
    layers = {k:bytearray(archive.read(entries[k])) for k in
              ("baseSurface","runtimeGrass","baseGrass","materialSurface") if k in entries}
    for i, (a, b) in enumerate(zip(old, pixels)):
        if a == b:
            continue
        if mask[i] or b > 7:
            raise ValueError("Invalid or protected surface")
        layers["baseSurface"][i] = b
        for name in ("baseGrass","runtimeGrass"):
            if name in layers:
                layers[name][i] = 255 if b == 0 else 0
        z, x = divmod(i,w)
        if "materialSurface" in layers and x<w-1 and z<h-1:
            pitch = (w-1)*4
            for row in range(z*4,z*4+4):
                start = row*pitch+x*4
                layers["materialSurface"][start:start+4] = bytes([b or 13])*4
    return {entries["runtimeSurface"]:pixels, **{entries[k]:bytes(v) for k,v in layers.items()}}


def generate(archive, meta, project, names, folder):
    # Only the embedded, empty worksite is a template. Never resize imported campaigns.
    if meta["slug"] != "starter-worksite" or project["entities"]:
        raise ValueError("Create terrain from the empty starter")
    spec = bounded_json(lambda _: (folder/"create.json").open("rb"),"create.json",4096)
    width, length, seed, shape, relief, surface = (spec[k] for k in
        ("width","length","seed","shape","relief","surface"))
    if (not all(type(v) is int for v in (width,length,seed,shape,relief,surface))
        or width not in (64,128,256,512,1024) or length not in (64,128,256,512,1024)
        or shape not in range(4) or surface not in range(8) or not 0<=seed<=999999 or not 0<=relief<=100):
        raise ValueError("Invalid terrain settings")
    count=(width+1)*(length+1)
    dims=dict(cellSizeM=1,originX=-width//2,originZ=-length//2,widthM=width,lengthM=length,
              cellsX=width,cellsZ=length,pointsX=width+1,pointsZ=length+1,pointCount=count)
    now=datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
    new_id="map-"+str(uuid4())
    for obj in (project,meta):
        obj.update(id=new_id,slug=spec["slug"],name=spec["name"],dimensions=dims,
                   description="Created in Groundwork Mod Studio",createdAt=now,updatedAt=now)
    project["seed"]=seed
    entries,_=map_manifest(meta)
    import random
    rng=random.Random(seed)
    waves=[(rng.uniform(.5,1.5)/period,rng.uniform(-1.5,1.5)/period,rng.uniform(0,6.28),gain)
           for period,gain in [(38,.47),(29,.28),(17,.16),(9,.065),(4,.025)]]
    heights=array("f")
    for z in range(-length//2,length//2+1):
        for x in range(-width//2,width//2+1):
            if shape==0:
                heights.append(0)
                continue
            nx,nz=2*x/width,2*z/length
            n=sum(math.sin(a*x+b*z+c)*gain for a,b,c,gain in waves)
            if shape==1:
                value=.48+.52*n
            elif shape==2:
                value=min(1,abs(nx+.23*math.sin(nz*4+waves[0][2]))**1.65)+.23*n
            else:
                radius=math.sqrt(nx*nx+nz*nz)+n*.16
                t=max(0,min(1,(radius-.38)*1.75))*5
                value=(math.floor(t)+min(1,(t%1)*2.6))/5+.04*n
            # The on-foot start and linked pickup share a flat staging area.
            t=max(0,min(1,(math.hypot(x-3,z-16)-10)/16))
            heights.append(relief*value*t*t*(3-2*t))
    if sys.byteorder!="little":
        heights.byteswap()
    changes={"project.json":encode(project)}
    for key, path in entries.items():
        if key in ("baseHeight","runtimeHeight"):
            changes[path]=heights.tobytes()
        elif key in ("baseSurface","runtimeSurface"):
            changes[path]=bytes([surface])*count
        elif key in ("baseGrass","runtimeGrass"):
            changes[path]=bytes([255 if surface==0 else 0])*count
        elif key=="materialSurface":
            changes[path]=bytes([surface or 13])*(width*length*16)
        elif path.endswith((".u8",".f32")):
            changes[path]=bytes(count*(4 if path.endswith(".f32") else 1))
    output=folder/("generated"+MAP)
    write_archive(archive,meta,names,changes,output)
    return output


def run(args):
    assets=catalogue(args.stock)
    with ZipFile(args.source) as archive:
        meta,project,names=load(archive)
        if args.output:
            return save(archive,meta,project,names,assets,args.folder,args.output)
        if (args.folder/"create.json").exists():
            path=generate(archive,meta,project,names,args.folder)
            with ZipFile(path) as created:
                generated,doc,_=load(created)
                return describe(created,generated,doc,assets,args.folder)
        return describe(archive,meta,project,assets,args.folder)
