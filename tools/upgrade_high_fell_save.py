"""Bring the released freight-yard station into a copy of an original v7 checkpoint."""

from hashlib import file_digest
from itertools import accumulate
from math import pi
from pathlib import Path

import msgpack

from remove_save_vehicle import ChunkReader, committed, directory_of, replace_field


PACKAGE_SHA = "06fb9bd8baeb524b775e8726b644c3561883b3fc85f4221c7b44cff6d77cc017"
OLD_CONTENT = "b35b1278c5436702884172d655cbfc59803a75b89042d081e820353221897281"
NEW_CONTENT = "76afe0432060bff1e3f851ba3cf709092e2f1baf1ecaf1197076e18b096da0b9"
MAP_ID = "map-b28e9b47-2c04-5224-b208-c4448f006cbc"
STATION_ID = "high-fell-quarries-v7-freight-yard-fuel-station"


def authored_map_chunks(image, rows):
    boundaries = [0, *accumulate(row["decoded"] for row in rows)]
    reader = msgpack.Unpacker(ChunkReader(committed(image, row) for row in rows),
                              strict_map_key=False, max_buffer_size=256*1024*1024)
    for _ in range(reader.read_map_header()):
        start = reader.tell()
        field = reader.unpack()
        reader.skip()
        if field == "authored_map":
            return boundaries.index(start), boundaries.index(reader.tell())
    raise ValueError("This checkpoint has no authored map.")


def upgrade(source, output, map_package):
    with Path(map_package).open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != PACKAGE_SHA:
            raise ValueError("Select the Preview 17 High Fell Quarries v7 package.")
    image = Path(source).read_bytes()
    catalogue, sequence = directory_of(image)
    begin, end = authored_map_chunks(image, catalogue["body"])
    wire = b"".join(committed(image, row) for row in catalogue["body"][begin:end])
    reader = msgpack.Unpacker(strict_map_key=False, max_buffer_size=256*1024*1024)
    reader.feed(wire)
    if reader.unpack() != "authored_map":
        raise ValueError("The save has an unexpected worksite record.")
    map_id = content = station = None
    already_added = False
    changes = []
    for _ in range(reader.read_map_header()):
        key = reader.unpack()
        start = reader.tell()
        if key == "map_id":
            map_id = reader.unpack()
        elif key == "content_hash":
            content = reader.unpack()
            changes.append((start, reader.tell(), msgpack.packb(NEW_CONTENT)))
        elif key == "entities":
            count = reader.read_array_header()
            first = reader.tell()
            for _ in range(count):
                record = reader.unpack()
                already_added |= record.get("id") == STATION_ID
                if record.get("id") == "fell-entity-00032" and record.get("asset_id") == "village-gas-station":
                    station = record
            append_at = reader.tell()
            changes.append((start, first, msgpack.Packer().pack_array_header(count+1)))
        else:
            reader.skip()
    if map_id != MAP_ID or not (content == OLD_CONTENT or (content == NEW_CONTENT and already_added)):
        raise ValueError("This checkpoint is not from the original High Fell Quarries v7 package.")
    if already_added:
        result = image
    else:
        if station is None or content != OLD_CONTENT:
            raise ValueError("The save is missing the original station template.")
        scale = station["scale"]
        station.update(id=STATION_ID, translation=[-130., 53.25, 299.5], heading=pi,
                       rotation=[0., pi, 0.], scale=1.,
                       collider={**station["collider"], "dimensions": [v/scale for v in station["collider"]["dimensions"]]},
                       collider_offset=[v/scale for v in station["collider_offset"]],
                       visual_dimensions=[v/scale for v in station["visual_dimensions"]])
        changes.append((append_at, append_at, msgpack.packb(station, use_single_float=True)))
        for start, finish, replacement in sorted(changes, reverse=True):
            wire = wire[:start] + replacement + wire[finish:]
        result = replace_field(image, catalogue, sequence, begin, end, wire)
    with Path(output).open("xb") as stream:
        stream.write(result)
