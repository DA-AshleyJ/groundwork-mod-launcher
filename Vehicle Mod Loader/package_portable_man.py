"""Make the clean-install MAN package from the checked authoring package."""

from argparse import ArgumentParser
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from pefile import PE
from struct import unpack_from

from vehicle_man import (
    PATCHED_ASSETS, PORTABLE_MEMBERS, STOCK_SHA256, asset_base, digest, manifest,
    read_man, restore_segments,
)


def same_prefix(a, b):
    low, high = 0, min(len(a), len(b))
    while low < high:
        middle = (low + high + 1) // 2
        if a[:middle] == b[:middle]:
            low = middle
        else:
            high = middle - 1
    return low


def unwind_references(stock, appendix):
    """Refer to the player's existing exception table in the generated code image."""
    image = PE(data=stock, fast_load=True)
    directory = image.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    base = image.get_offset_from_rva(directory.VirtualAddress)
    unwind = stock[base:base + directory.Size]
    row_size = 12
    index = {unwind[offset:offset + row_size]: offset for offset in range(0, len(unwind), row_size)}
    marker = unwind[:120]
    cursor = 0
    while (start := appendix.find(marker, cursor)) != -1:
        cursor = start
        while cursor + row_size <= len(appendix):
            original = index.get(appendix[cursor:cursor + row_size])
            if original is None:
                # A MAN function can appear between runs of stock entries.
                cursor += row_size
                continue
            size = same_prefix(memoryview(unwind)[original:], memoryview(appendix)[cursor:])
            size = size // row_size * row_size
            yield cursor, base + original, size
            cursor += size
            if original + size == len(unwind):
                break


def write_data(literals, data):
    origin = len(literals)
    literals.extend(data)
    return "data", origin, len(data)


def executable_patch(original_recipe, stock, old_data, literals):
    replace = []
    for target, source, size in original_recipe["replace"]:
        # Replace only changed runs, even when the local authoring recipe captured nearby stock bytes.
        old = stock[target:target + size]
        new = old_data[source:source + size]
        cursor = 0
        while cursor < size:
            if old[cursor] == new[cursor]:
                cursor += 1
                continue
            start = cursor
            while cursor < size and old[cursor] != new[cursor]:
                cursor += 1
            _, at, written = write_data(literals, new[start:cursor])
            replace.append([target + start, at, written])

    appendix = old_data[original_recipe["append_at"]:]
    append = []
    cursor = 0
    borrowed = 0
    for position, source, size in unwind_references(stock, appendix):
        if position > cursor:
            append.append(write_data(literals, appendix[cursor:position]))
        append.append(("base", source, size))
        borrowed += size
        cursor = position + size
    if cursor < len(appendix):
        append.append(write_data(literals, appendix[cursor:]))
    if borrowed < 40 * 1024**2 or restore_segments(stock, literals, append) != appendix:
        raise ValueError("Could not separate the original Steam unwind tables from the MAN patch.")
    return {
        "stock_sha256": original_recipe["stock_sha256"],
        "target_sha256": original_recipe["target_sha256"],
        "profile": original_recipe["profile"],
        "replace": replace,
        "append": append,
    }


def asset_patch(name, stock, target, literals):
    modes = ("none", "crlf", "json") if name.endswith(".json") else ("none", "crlf")
    target_rows = target.splitlines(keepends=True)
    target_offsets = list(accumulate(map(len, target_rows), initial=0))
    matches = []
    for mode in modes:
        base = asset_base(stock, mode)
        base_rows = base.splitlines(keepends=True)
        base_offsets = list(accumulate(map(len, base_rows), initial=0))
        blocks = SequenceMatcher(None, base_rows, target_rows, autojunk=False).get_matching_blocks()
        matches.append((
            sum(target_offsets[b + size] - target_offsets[b] for _, b, size in blocks),
            mode, base_offsets, blocks,
        ))
    _, transform, offsets, blocks = max(matches, key=lambda match: match[0])
    parts = []
    cursor = 0
    for base_row, target_row, row_count in blocks:
        at = target_offsets[target_row]
        if at > cursor:
            parts.append(write_data(literals, target[cursor:at]))
        length = target_offsets[target_row + row_count] - at
        if length:
            parts.append(("base", offsets[base_row], length))
        cursor = at + length
    if restore_segments(asset_base(stock, transform), literals, parts) != target:
        raise ValueError(f"The MAN {name} patch is incomplete.")
    return {
        "stock_sha256": sha256(stock).hexdigest(),
        "target_sha256": sha256(target).hexdigest(),
        "transform": transform,
        "parts": parts,
    }


def package(stock_folder, authoring_package, output, lighting=None):
    stock = (stock_folder / "game.exe").read_bytes()
    if sha256(stock).hexdigest() != STOCK_SHA256:
        raise ValueError("Select the checked Groundwork 0.1.4.8 Steam folder.")
    addon = read_man(authoring_package)
    recipe = json.loads(addon.payloads["patch.json"])
    if "append" in recipe:
        literals = bytearray(addon.payloads["patch-data.bin"])
    else:
        literals = bytearray()
        recipe = executable_patch(recipe, stock, addon.payloads["patch-data.bin"], literals)
        recipe["assets"] = {name: asset_patch(name, (stock_folder / name).read_bytes(),
                                              addon.payloads[name], literals) for name in PATCHED_ASSETS}
    payloads = {
        **{name: addon.payloads[name] for name in PORTABLE_MEMBERS if name not in ("patch.json", "patch-data.bin")},
    }
    if lighting:
        name = "assets/vehicle-lights.ron"
        stock_lamps = (stock_folder / name).read_bytes()
        lamps = (lighting / "vehicle-lights.ron").read_bytes()
        anchor = b'    "hooklift-probe-truck": ['
        start = lamps.index(anchor)
        end = lamps.index(b"    ],\n", start) + len(b"    ],\n")
        if lamps[:start] + lamps[end:] != stock_lamps or lamps.count(anchor) != 1:
            raise ValueError("Keep the stock lamp layouts intact and add one MAN layout.")
        carrier = (lighting / "man-carrier.pak").read_bytes()
        if (len(carrier) < 36 or unpack_from("<8sII", carrier) != (b"VOLVO001", 16, len(carrier) - 16)
                or unpack_from("<4sII", carrier, 16) != (b"glTF", 2, len(carrier) - 16)):
            raise ValueError("The MAN carrier lighting pack has an invalid GLB header.")
        recipe["assets"][name] = asset_patch(name, stock_lamps, lamps, literals)
        recipe["man_lights"] = True
        payloads["assets/man-carrier.pak"] = carrier
    payloads.update({
        "patch.json": json.dumps(recipe, separators=(",", ":")).encode("utf-8"),
        "patch-data.bin": literals,
        "manifest.json": json.dumps(manifest(), indent=2).encode("utf-8") + b"\n",
    })
    with ZipFile(output, "x") as archive:
        for name in sorted(payloads):
            archive.writestr(ZipInfo(name), payloads[name], compress_type=ZIP_DEFLATED, compresslevel=4)
    print(digest(output))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("stock_folder", "authoring_package", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--lighting", type=Path)
    package(**vars(parser.parse_args()))
