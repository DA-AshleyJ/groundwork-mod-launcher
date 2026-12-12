"""Non-destructive authoring. Drafts never enter the runtime importer."""
import base64
import copy
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import vehicle_package as vp
from convert_assets import normalise_glb
from runtime.vehicle_dealer_ids import STEAM_01410_LOADER_IDS

TRACTOR = ["Semi_Day_Cab_" + part for part in
           ("Chassis", "Body", "Wheels_L1", "Wheels_R1", "Wheels_L2", "Wheels_R2", "Wheels_L3", "Wheels_R3")]
PARTS = {"wl19": vp.WL19_PARTS, "volvo-full-dash": vp.WL19_PARTS, "tt64-tractor": TRACTOR,
         vp.EC530EL_RUNTIME: sorted(vp.EX76_PARTS), vp.CRANE_RUNTIME: sorted(vp.DR64_PARTS)}
PARTS.update({key:value[1] for key,value in vp.STOCK.items()})
DEALERS = {vp.JD50G_ID:["stock-ex-20c"], vp.EC950EL_ID:[vp.EC530EL_RUNTIME], "volvo-l120h": ["wl19", "volvo-full-dash"], "scania-xt-6x4": ["tt64-tractor"],
           vp.EC530EL_ID: [vp.EC530EL_RUNTIME], vp.CRANE_ID: [vp.CRANE_RUNTIME]}


def unpack(source, notes):
    if source.suffix.lower() == ".glb":
        name = source.stem.replace("_", " ").replace("-", " ")
        return dict(name=name, mod_id=re.sub("[^a-z0-9]+", "-", name.lower()).strip("-")[:64],
                    runtime="wl19", audio={}), {"model.glb": vp._bounded_file(source, vp.MAX_STOCK_MODEL)}
    if source.suffix.lower() not in (".gwsvehicle", ".gwsdraft", ".zip"):
        raise ValueError("Choose a GLB, vehicle ZIP, draft or unsealed package")
    with source.open("rb") as stream:
        size = stream.seek(0, 2)
        if size > vp.MAX_ZIP:
            raise ValueError("Vehicle exceeds the ZIP size limit")
        vp._check_directory(stream, size)
        stream.seek(0)
        with ZipFile(stream) as archive:
            originals = {}
            aliases = {key.casefold(): key for key in vp.MEMBER_LIMITS}
            prefix = None
            for item in archive.infolist():
                path = item.orig_filename
                if (path != item.filename or "\\" in path or ":" in path or
                        any(p in ("", ".", "..") for p in path.rstrip("/").split("/"))):
                    raise ValueError("Unsafe ZIP path")
                if item.is_dir():
                    if item.file_size:
                        raise ValueError("Unexpected directory payload")
                    continue
                root, _, leaf = path.rpartition("/")
                if root.lower().split("/")[-1] == "audio" and leaf.lower().endswith(".wav"):
                    root = root.rpartition("/")[0]
                    leaf = "audio/" + leaf
                if prefix is None:
                    prefix = root
                if prefix != root:
                    raise ValueError("Keep all vehicle files together in one folder")
                canonical = aliases.get(leaf.casefold())
                if not canonical and leaf.lower().endswith(".ron"):
                    canonical = vp.RIG_PATH
                if not canonical and leaf.lower().endswith(".glb"):
                    canonical = vp.MODEL_PATH
                if not canonical and leaf.lower().endswith(".png"):
                    canonical = vp.THUMBNAIL_PATH
                if not canonical or canonical in originals:
                    raise ValueError(f"Unknown or duplicate file: {path}")
                originals[canonical] = item
                if leaf != canonical and canonical != vp.RIG_PATH:
                    notes.append(f"Rename {leaf} to {canonical}")
            if prefix:
                notes.insert(0, f"Remove enclosing folder {prefix}/")
            # Apply the normal package limits without altering ZIP header names.
            class View:
                def infolist(self):
                    entries = []
                    for key, original in originals.items():
                        alias = copy.copy(original)
                        alias.filename = alias.orig_filename = key
                        entries.append(alias)
                    return entries
            vp._members(View())
            data = {key: vp._member_data(archive, item) for key, item in originals.items()}
            m = vp._json(data.pop("manifest.json"))
            if (m.get("format") != vp.FORMAT or m.get("version") != 1 or
                    set(m) - {"format","version","runtime","name","mod_id","model","audio","thumbnail","rig","listing"}):
                raise ValueError("Unsupported manifest. Preserve the original package.")
            records = {"model.glb": m["model"], **{"audio/"+k: val for k,val in m["audio"].items()}}
            if "thumbnail" in m:
                records["thumbnail.png"] = m["thumbnail"]
            if "rig" in m:
                key = next((k for k in (vp.CRANE_RIG_PATH, vp.EXCAVATOR_RIG_PATH, vp.RIG_PATH) if k in data), vp.RIG_PATH)
                records[key] = m["rig"]
                final = key if m["runtime"] in PARTS else "vehicle.rig.ron"
                if originals[key].filename.split("/")[-1] != final or m["rig"]["path"] != final:
                    notes.append(f"Match rig and manifest to {final}")
            if records.keys() != data.keys():
                raise ValueError("Manifest and files disagree. Check missing or extra assets.")
            for key, record in records.items():
                if record["size"] != len(data[key]) or record["sha256"] != sha256(data[key]).hexdigest():
                    raise ValueError(f"Integrity check failed for {key}. Re-export from the original source.")
            return m, data


def thumbnail(raw, notes):
    if raw is None:
        return None
    from PIL import Image
    with Image.open(BytesIO(raw), formats=["PNG"]) as image:
        if image.width * image.height > 16000000:
            raise ValueError("Choose artwork below 16 megapixels")
        image.load()
        if max(image.size) <= 1024 and len(raw) <= vp.MAX_THUMBNAIL:
            return raw
        notes.append(f"Resize {image.width} × {image.height} artwork for the shop")
        for size in (1024, 800, 640):
            image.thumbnail((size, size), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            image.save(buffer, "PNG")
            if buffer.tell() <= vp.MAX_THUMBNAIL:
                return buffer.getvalue()
    raise ValueError("Choose a smaller PNG")


def rig_nodes(text):
    block = re.search(r'\brequired_nodes\s*:\s*\[([^]]*)\]', text, re.S)
    return re.findall(r'"([^"]+)"', block[1]) if block else []


def run(source, recipe=None, output=None):
    notes = []
    m, data = unpack(source, notes)
    raw = data["model.glb"]
    if m.get("mod_id") == vp.JD50G_ID and m.get("runtime") == "stock-ex-20c":
        # Match the runtime reader before renames change the donor model digest.
        from Steam01410.jd50g_fit import fit_model
        fitted = fit_model(raw)
        if fitted != raw:
            notes.append("Applied the John Deere 50G compatibility fit to the editable copy.")
            raw = fitted
    if len(raw) < 28 or struct.unpack_from("<4sII", raw) != (b"glTF", 2, len(raw)):
        raise ValueError("Expected a GLB 2.0 model")
    length, kind = struct.unpack_from("<I4s", raw, 12)
    end = 20 + length
    if kind != b"JSON" or length > vp.MAX_MODEL_JSON or end+8 > len(raw):
        raise ValueError("Invalid GLB JSON chunk")
    doc = vp._json(raw[20:end])
    nodes = doc["nodes"]
    if not 0 < len(nodes) <= 10000:
        raise ValueError("Expected 1 to 10,000 nodes")
    names = [node.get("name", "") for node in nodes]
    art = thumbnail(data.get("thumbnail.png"), notes)
    rig = data.get(vp.RIG_PATH) or data.get(vp.CRANE_RIG_PATH) or data.get(vp.EXCAVATOR_RIG_PATH)
    profile = m["runtime"]
    if not recipe:
        if rig:
            required = rig_nodes(rig.decode())
            absent = sorted(set(required) - set(names))
            if absent:
                notes.append("Missing rig nodes: " + ", ".join(absent))
            elif required:
                notes.append(f"All {len(required)} required rig nodes found")
        if profile not in PARTS:
            notes.append(f"No {profile} adapter. Save a draft. Shop and import are unavailable.")
        if profile == "low-loader":
            notes.append("Stock low-loader needs a ramp, gooseneck and six wheel bindings. It cannot operate the mast.")
        cloud = ""
        try:
            from vehicle_preview import preview
            with TemporaryDirectory() as tmp:
                model = Path(tmp)/"model.glb"
                model.write_bytes(raw)
                points = Path(tmp)/"model.points"
                try:
                    preview(model, points, triangles=True)
                except (ValueError, IndexError, TypeError, KeyError, OverflowError, struct.error):
                    preview(model, points, samples=2400)
                    notes.append("Point preview only. Triangle data unavailable or over 8 MB.")
                cloud = base64.b64encode(points.read_bytes()).decode()
        except (ValueError, KeyError, IndexError, TypeError, OverflowError, OSError, struct.error, RecursionError):
            notes.append("3D preview unavailable. Check mesh buffers and transforms.")
        return dict(cloud=cloud, name=m["name"], id=m["mod_id"], runtime=profile, names=names, notes=notes,
                    parts=PARTS, dealers=DEALERS, reserved=sorted(STEAM_01410_LOADER_IDS), listing=m.get("listing"), rig=rig.decode() if rig else "",
                    image=base64.b64encode(art).decode() if art else "", fingerprint=sha256(raw).hexdigest())
    options = vp._json(recipe.read_bytes().decode("utf-8-sig").encode())
    if options["fingerprint"] != sha256(raw).hexdigest():
        raise ValueError("Model changed. Open the source again.")
    profile = options["runtime"]
    updated = options["names"]
    if len(updated) != len(nodes):
        raise ValueError("Node count changed")
    if updated != names:
        for node, before, after in zip(nodes, names, updated):
            if before != after:
                if not after.strip() or not after.isprintable() or updated.count(after) != 1:
                    raise ValueError(f"Choose a unique, printable node name for {before}")
                node["name"] = after
        chunk = json.dumps(doc, separators=(",", ":")).encode()
        chunk += b" " * (-len(chunk) % 4)
        raw = struct.pack("<4sIII4s", b"glTF", 2, 20+len(chunk)+len(raw)-end, len(chunk), b"JSON") + chunk + raw[end:]
    if len(raw) > vp.MAX_STOCK_MODEL:
        raise ValueError("Model exceeds package size")
    if options.get("imagePath"):
        art = thumbnail(vp._bounded_file(Path(options["imagePath"]), 16000000), notes)
    rig = options.get("rig", "").encode()
    if rig and updated != names:
        # Rewrite only declared node lists, never pivot keys or asset paths.
        renames = {a:b for a,b in zip(names,updated) if a!=b and names.count(a)==1 and a not in updated}
        def rewrite(match):
            return re.sub(r'"([^"]+)"', lambda token: json.dumps(renames[token[1]]) if token[1] in renames else token[0], match[0])
        rig = re.sub(r'\b(?:required|optional)_nodes\s*:\s*\[[^]]*\]', rewrite, rig.decode()).encode()
    if len(rig) > vp.MAX_RIG:
        raise ValueError("Rig exceeds 64 KiB")
    listing = vp.check_listing(options["listing"]) if options.get("listing") else None
    name, ident = options["name"], options["id"]
    draft = output and output.suffix.lower() == ".gwsdraft"
    if output and not draft and output.suffix.lower() != ".gwsvehicle":
        raise ValueError("Choose .gwsvehicle or .gwsdraft")
    clips = {key: val for key,val in data.items() if key.startswith("audio/")}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if draft:
            files = {"model.glb": raw, **clips}
            if art:
                files["thumbnail.png"] = art
            if rig:
                key = {vp.EC530EL_RUNTIME:vp.EXCAVATOR_RIG_PATH, vp.CRANE_RUNTIME:vp.CRANE_RIG_PATH, "tt64-tractor":vp.RIG_PATH}.get(profile,"vehicle.rig.ron")
                files[key] = rig
            manifest = dict(format=vp.FORMAT, version=1, runtime=profile, name=name, mod_id=ident,
                            model=vp._entry("model.glb", raw), audio={k[6:]:vp._entry(k,b) for k,b in clips.items()})
            if rig:
                manifest["rig"] = vp._entry(key, rig)
            if art:
                manifest["thumbnail"] = vp._entry("thumbnail.png", art)
        else:
            if profile not in PARTS:
                raise ValueError(f"No {profile} runtime. Save a draft instead.")
            if profile in ("wl19","volvo-full-dash"):
                raw = normalise_glb(raw)
            if profile == vp.CRANE_RUNTIME and rig:
                from crane_rig_01410 import rig_ron
                rig_ron(vp._json(rig))
            if profile == "tt64-tractor" and rig:
                from scania_cab_binding_01410 import read_cab_rig
                required = rig_nodes(rig.decode())
                if not required or set(required) - set(updated):
                    raise ValueError("Check required_nodes in the tractor rig against the exported model")
                read_cab_rig(rig)
                if ident == "scania-xt-6x4" and not art:
                    raise ValueError("Choose a dealer PNG for the Scania")
            def save(key, content):
                if content:
                    path = folder / key
                    path.write_bytes(content)
                    return path
            for key, content in clips.items():
                save(key[6:], content)
            files = vp.vehicle_payloads(name, save("model.glb", raw), mod_id=ident, runtime=profile,
                                        audio_dir=folder, thumbnail_path=save("thumbnail.png", art),
                                        rig_path=save("rig", rig))
            manifest = vp._json(files["manifest.json"])
        if listing:
            if profile in vp.STOCK and profile not in DEALERS.get(ident, []) and not draft:
                raise ValueError("Stock replacements retain their shop listing. Clear both shop fields.")
            manifest["listing"] = listing
        files["manifest.json"] = json.dumps(manifest, separators=(",", ":")).encode()
        candidate = folder / ("candidate.gwsdraft" if draft else "candidate.gwsvehicle")
        with ZipFile(candidate, "x", ZIP_DEFLATED) as archive:
            for key, content in files.items():
                archive.writestr(key, content)
        if draft:
            unpack(candidate, [])
        else:
            vp.read_package(candidate)
        if output:
            with output.open("xb") as dest:
                dest.write(candidate.read_bytes())
    local = profile == "wl19" and ident not in STEAM_01410_LOADER_IDS and bool(listing and art)
    return dict(valid=not draft, dealer=not draft and (local or profile in DEALERS.get(ident, [])))
