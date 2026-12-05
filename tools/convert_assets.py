"""Convert source assets to Groundwork's authoring formats."""

import argparse
from array import array
from collections import Counter
from io import BytesIO
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from modkit import write_new
from vehicle_package import (
    AUDIO_TARGETS, MAX_AUDIO, MAX_MODEL, MAX_THUMBNAIL, WL19_PARTS,
    _bounded_file, _json, _model_layout, _thumbnail, _wave_clip,
)


def command(program, fallback, arguments):
    executable = shutil.which(program or fallback)
    if executable is None:
        raise ValueError(f"Install {fallback} and add it to PATH, or pass --{fallback} with its executable path")
    subprocess.run([executable, *arguments], check=True)


def normalise_glb(data):
    if len(data) < 28 or struct.unpack_from("<4sII", data) != (b"glTF", 2, len(data)):
        raise ValueError("Expected a binary glTF 2.0 file")
    length, chunk = struct.unpack_from("<I4s", data, 12)
    if chunk != b"JSON" or length % 4 or 28 + length > len(data):
        raise ValueError("Invalid GLB JSON chunk")
    document = _json(data[20:20 + length])
    if not isinstance(document, dict) or not isinstance(document.get("nodes"), list):
        raise ValueError("GLB has no node list. Export the 14 named WL-19 parts")
    nodes = document["nodes"]
    if any(not isinstance(node, dict) or not isinstance(node.get("name"), str) for node in nodes):
        raise ValueError("Every GLB node must have a WL-19 part name")
    names = [node.get("name") for node in nodes]
    counts = Counter(names)
    missing = [name for name in WL19_PARTS if name not in names]
    unexpected = [name for name, count in counts.items() if name not in WL19_PARTS or count > 1]
    if missing or unexpected:
        problems = []
        if missing:
            problems.append("missing WL-19 parts: " + ", ".join(missing))
        if unexpected:
            problems.append("unexpected or duplicate nodes: " + ", ".join(unexpected))
        raise ValueError(" | ".join(problems))
    if tuple(names) == WL19_PARTS:
        try:
            _model_layout(data)
            return data
        except ValueError:
            # The node array can already be correct while the root order differs.
            pass
    scenes = document.get("scenes")
    if (not isinstance(scenes, list) or len(scenes) != 1 or not isinstance(scenes[0], dict)
            or any(node.get("children") for node in nodes)):
        raise ValueError("Use a single scene with 14 unparented mesh roots")
    roots = scenes[0].get("nodes")
    if (not isinstance(roots, list) or any(type(index) is not int for index in roots)
            or sorted(roots) != list(range(len(WL19_PARTS)))):
        raise ValueError("All 14 WL-19 parts must be roots of the exported scene")
    if (document.get("animations") or document.get("skins") or document.get("extensions")
            or document["scenes"][0].get("extensions") or any(node.get("extensions") for node in nodes)):
        raise ValueError("Export a static GLB without skins, animation or scene/node extensions before reordering")
    by_name = dict(zip(names, nodes))
    document["nodes"] = [by_name[name] for name in WL19_PARTS]
    document["scenes"][0]["nodes"] = list(range(len(WL19_PARTS)))
    metadata = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    metadata += b" " * (-len(metadata) % 4)
    binary_chunk = data[20 + length:]
    result = (struct.pack("<4sIII4s", b"glTF", 2, 20 + len(metadata) + len(binary_chunk), len(metadata), b"JSON")
              + metadata + binary_chunk)
    _model_layout(result)
    return result


def convert_model(args):
    source = args.source.resolve()
    suffix = source.suffix.casefold()
    if suffix == ".glb":
        data = normalise_glb(_bounded_file(source, MAX_MODEL))
    else:
        if suffix not in (".blend", ".fbx", ".obj", ".gltf"):
            raise ValueError("Model source must be BLEND, FBX, OBJ, glTF or GLB")
        with TemporaryDirectory() as temp:
            exported = Path(temp) / "model.glb"
            script = Path(__file__).with_name("blender_export.py").resolve()
            launch = ["--background", "--factory-startup", "--disable-autoexec"]
            if suffix == ".blend":
                launch.append(str(source))
            launch.extend(("--python-exit-code", "1", "--python", str(script), "--", str(source), str(exported)))
            command(args.blender, "blender", launch)
            data = normalise_glb(_bounded_file(exported, MAX_MODEL))
    write_new(args.output, ".glb", lambda stream: stream.write(data))


def convert_audio(args):
    target = {name.casefold(): name for name in AUDIO_TARGETS}
    if args.output.name.casefold() not in target:
        raise ValueError("Use a supported clip filename. Run modkit.py requirements vehicle for the list")
    maximum_seconds = (MAX_AUDIO - 1024) / (48000 * 2)
    with TemporaryDirectory() as temp:
        converted = Path(temp) / "clip.wav"
        command(args.ffmpeg, "ffmpeg", [
            "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file",
            "-i", str(args.source.resolve()), "-map", "0:a:0", "-map_metadata", "-1",
            "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", "-t", str(maximum_seconds + 1),
            str(converted),
        ])
        data = _bounded_file(converted, MAX_AUDIO)
        _wave_clip(data, args.output.name)
    write_new(args.output, ".wav", lambda stream: stream.write(data))


def pillow():
    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise ValueError("Install Pillow with python -m pip install Pillow") from error
    return Image, ImageOps


def convert_thumbnail(args):
    image_api, ops = pillow()
    with image_api.open(args.source) as original:
        image = ops.exif_transpose(original).convert("RGBA")
    image.thumbnail((1024, 1024), image_api.Resampling.LANCZOS)
    image.info.clear()
    while True:
        output = BytesIO()
        image.save(output, format="PNG", optimize=True)
        data = output.getvalue()
        if len(data) <= MAX_THUMBNAIL:
            break
        image.thumbnail(tuple(max(1, int(dimension * 0.85)) for dimension in image.size),
                        image_api.Resampling.LANCZOS)
    _thumbnail(data)
    write_new(args.output, ".png", lambda stream: stream.write(data))


def convert_height(args):
    image_api, _ = pillow()
    if not math.isfinite(args.minimum) or not math.isfinite(args.maximum) or args.minimum >= args.maximum:
        raise ValueError("Height range needs a finite minimum below its maximum")
    with image_api.open(args.source) as image:
        if image.size != (args.points_x, args.points_z):
            raise ValueError(f"Expected {args.points_x} × {args.points_z} pixels for the map point grid, got {image.size}")
        if image.mode == "L":
            maximum_sample = 255
        elif image.mode.startswith("I;16"):
            maximum_sample = 65535
        else:
            raise ValueError("Use an 8-bit or 16-bit greyscale height image")
        if args.flip_z:
            image = image.transpose(image_api.Transpose.FLIP_TOP_BOTTOM)
        step = (args.maximum - args.minimum) / maximum_sample
        samples = array("f", (args.minimum + sample * step for sample in image.get_flattened_data()))
    if not all(map(math.isfinite, samples)):
        raise ValueError("Height range does not fit finite float32 metres")
    if sys.byteorder != "little":
        samples.byteswap()
    write_new(args.output, ".f32", lambda stream: samples.tofile(stream))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, action in (("model", convert_model), ("audio", convert_audio),
                         ("thumbnail", convert_thumbnail), ("height", convert_height)):
        sub = commands.add_parser(name)
        sub.set_defaults(action=action)
        sub.add_argument("source", type=Path)
        sub.add_argument("output", type=Path)
        if name in ("model", "audio"):
            sub.add_argument("--blender" if name == "model" else "--ffmpeg")
        if name == "height":
            sub.add_argument("--points-x", required=True, type=int)
            sub.add_argument("--points-z", required=True, type=int)
            sub.add_argument("--minimum", required=True, type=float)
            sub.add_argument("--maximum", required=True, type=float)
            sub.add_argument("--flip-z", action="store_true")
    args = parser.parse_args()
    try:
        if not args.source.is_file():
            raise ValueError(f"Missing source file: {args.source}")
        if args.output.exists():
            raise ValueError(f"Output already exists: {args.output}")
        args.action(args)
    except (OSError, ValueError, OverflowError, KeyError, TypeError, struct.error, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
