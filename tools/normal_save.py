"""Read-only compatibility checks for the Steam 0.1.4.10 main map."""
import json
from hashlib import sha256
from pathlib import Path

import msgpack

from remove_save_vehicle import CHUNK_SIZE, ChunkReader, committed, directory_of
from stock_rigs import STOCK

MAIN = "map-9a76a3b4-af3c-4f3b-aaa3-0c1105a91093"
CONTENT = "c17a04d89b05a3ac5e1b7748c0411c1543f3c42cc93be9f3a6ac4d4a8cf0b997"
BASELINE = "cb194b4773c20aece152fdb526be7e441d7bf3a2"
CAMPAIGN = "groundwork-simulator-campaign-v1"
NATIVE = {name.removeprefix("stock-") for name in STOCK} | {"wl-98c"}


def verify(path, difficulty):
    image = Path(path).read_bytes()
    directory, sequence = directory_of(image)
    if (not image.startswith(b"\x83\xa5magic\x98GRNDW001\xaeformat_version\x02")
            or directory["version"] != 2 or directory["baseline"] != BASELINE
            or set(directory["extensions"]) != {CAMPAIGN}):
        raise ValueError("Unsupported Groundwork save version.")
    campaign = json.loads(bytes(directory["extensions"][CAMPAIGN]))
    if campaign["map_id"] != MAIN or campaign["version"] != 3:
        raise ValueError("The save is not a MAIN MAP v2 campaign.")
    body = directory["body"]
    stream = ChunkReader(committed(image, item) for item in body)
    reader = msgpack.Unpacker(stream, read_size=CHUNK_SIZE, max_buffer_size=256*1024*1024, strict_map_key=False)
    values = {}
    for _ in range(reader.read_map_header()):
        key = reader.unpack()
        if key == "authored_map":
            # Terrain and scenery can be very large. Read only the identity fields.
            info = {}
            for _ in range(reader.read_map_header()):
                field = reader.unpack()
                if field in ("map_id", "content_hash"):
                    info[field] = reader.unpack()
                else:
                    reader.skip()
            if info != {"map_id": MAIN, "content_hash": CONTENT}:
                raise ValueError("This worksite uses a modified map.")
            values[key] = info
        elif key in ("seed", "baseline", "session_difficulty", "machines", "authored_fleet"):
            values[key] = reader.unpack()
        else:
            reader.skip()
    if (reader.tell() != sum(item["decoded"] for item in body) or "authored_map" not in values
            or values["baseline"] != BASELINE or values["session_difficulty"]["level"] != difficulty):
        raise ValueError("The save does not match the selected game.")
    # Runtime spawn names identify the mod. The unmodified game uses the native
    # machine ID. Preserve those names, indices, finances and attachments verbatim.
    kinds = {machine["id"] for machine in values["machines"]}
    kinds.update(row["prototypeId"] for row in values["authored_fleet"]["records"])
    if not kinds or not kinds <= NATIVE:
        raise ValueError("No standard vehicle for: " + ", ".join(sorted(kinds - NATIVE)))
    for _, _, _, tile in directory["fine"]["tiles"]:
        committed(image, tile, limit=16*1024*1024)
    digest = sha256(image).hexdigest()
    if Path(str(path) + ".tipper-cargo-" + digest + ".dat").exists():
        raise ValueError("Unload the mod trailer before saving. This checkpoint needs separate cargo data.")
    return {"hash": digest, "seed": str(values["seed"]), "sequence": sequence,
            "saved": directory["metadata"]["saved_unix_millis"]}
