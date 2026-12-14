"""Remove a supported vehicle mod from a separate Steam 0.1.4.10 checkpoint."""
from bisect import bisect_left
from compression import zstd
from hashlib import sha256
from itertools import accumulate
from pathlib import Path
import re
from struct import pack, unpack_from

import msgpack


VEHICLES = {
    "volvo-l120h": "wl-19",
    "volvo-ec530el": "ex-76",
    "volvo-ec950el": "ex-76",
    "scania-xt-6x4": "tt-64",
}
FIELDS = tuple("""
bucket_volume_units_version session_difficulty baseline tick elapsed_simulation_seconds seed site
geology soil_settings terrain ground_prints water water_v2 parcels rocks trees site_props bore_logs
metal_detector gold_cleanup bucket_attachments truck_cargo silo_loading bridge_components paver_asphalt
authored_map authored_fleet low_loaders mobile_trommels feeders tracked_conveyors authored_mission
demolition machines active_machine loader_slot player operators machine_occupants active_tool
player_tools world_tools rigging vehicle_winch camera_mode operation_mode paused
""".split())
CHUNK_SIZE = 65536
BULK = {"terrain", "ground_prints", "water", "water_v2", "parcels", "authored_map", "trees"}
MACHINE_REFS = {"active_machine", "owner_machine", "machine_index", "hitch_owner", "hitchOwner"}


def directory_of(image):
    footer = image[-96:]
    if len(footer) != 96 or footer[:8] != b"GWCOMMIT" or sha256(footer[:64]).digest() != footer[64:]:
        raise ValueError("The save has no valid committed checkpoint.")
    offset, size, sequence = unpack_from("<QQQ", footer, 8)
    contents = image[offset:offset+size]
    if offset + size != len(image) - 96 or sha256(contents).digest() != footer[32:64]:
        raise ValueError("The saved checkpoint directory failed validation.")
    return msgpack.unpackb(contents, strict_map_key=False), sequence


def decompress(image, entry, limit=CHUNK_SIZE):
    start, size = entry["offset"], entry["length"]
    if start < 0 or size <= 0 or not 0 <= entry["encoded"] <= 4*limit:
        raise ValueError("Invalid checkpoint chunk.")
    body = image[start:start+size]
    if sha256(body).digest() != bytes(entry["compressed_hash"]):
        raise ValueError("A checkpoint chunk failed verification.")
    data = zstd.decompress(body)
    if len(data) != entry["encoded"]:
        raise ValueError("Invalid checkpoint chunk length.")
    return data


def committed(image, entry, limit=CHUNK_SIZE):
    length = entry["decoded"]
    if not 0 < length <= limit:
        raise ValueError("Invalid checkpoint chunk length.")
    data = decompress(image, entry, limit)
    if entry["base"]:
        base = decompress(image, entry["base"], limit)
        rebuilt = bytearray(length)
        rebuilt[:min(length, len(base))] = base[:length]
        at = last = 0
        while at < len(data):
            if at+8 > len(data):
                raise ValueError("A checkpoint delta is truncated.")
            offset, count = unpack_from("<II", data, at)
            at += 8
            end = offset + count
            if not count or offset < last or end > length or at+count > len(data):
                raise ValueError("A checkpoint delta has an invalid range.")
            rebuilt[offset:end] = data[at:at+count]
            at += count
            last = end
        data = bytes(rebuilt)
    if len(data) != length or sha256(data).digest() != bytes(entry["raw_hash"]):
        raise ValueError("A committed checkpoint chunk failed verification.")
    return data


class ChunkReader:
    def __init__(self, chunks):
        self.chunks = iter(chunks)
        self.buffer = bytearray()

    def read(self, size):
        while len(self.buffer) < size:
            chunk = next(self.chunks, None)
            if chunk is None:
                break
            self.buffer.extend(chunk)
        data = bytes(self.buffer[:size])
        del self.buffer[:size]
        return data


def inspect(image, directory):
    boundaries = [0, *accumulate(entry["decoded"] for entry in directory)]
    parser = msgpack.Unpacker(ChunkReader(committed(image, item) for item in directory),
                              read_size=CHUNK_SIZE, max_buffer_size=256*1024*1024, strict_map_key=False)
    if parser.read_map_header() != len(FIELDS):
        raise ValueError("This save uses an unsupported Groundwork checkpoint format.")
    values = {}
    chunks = {}
    for name in FIELDS:
        start = parser.tell()
        if parser.unpack() != name:
            raise ValueError("This save uses an unsupported Groundwork checkpoint layout.")
        if name in BULK:
            parser.skip()
        else:
            values[name] = parser.unpack()
        end = parser.tell()
        left, right = bisect_left(boundaries,start), bisect_left(boundaries,end)
        if boundaries[left] != start or boundaries[right] != end:
            raise ValueError("Saved fields do not align with their checkpoint chunks.")
        chunks[name] = (left,right)
    if parser.tell() != boundaries[-1]:
        raise ValueError("Unexpected data after the final checkpoint field.")
    return values,chunks


def raw_array_without(wire, start, remove_indices):
    reader = msgpack.Unpacker(strict_map_key=False)
    reader.feed(wire[start:])
    count = reader.read_array_header()
    values = []
    for index in range(count):
        begin = start + reader.tell()
        reader.skip()
        if index not in remove_indices:
            values.append(wire[begin:start + reader.tell()])
    return (wire[:start] + msgpack.Packer().pack_array_header(len(values)) +
            b"".join(values) + wire[start+reader.tell():])


def linked(value, ids, slots):
    if isinstance(value,dict):
        return any((key in MACHINE_REFS and isinstance(item,int) and item in slots) or
                   linked(item, ids, slots) for key,item in value.items())
    if isinstance(value,list):
        return any(linked(item,ids,slots) for item in value)
    return isinstance(value,str) and value in ids


def without_vehicle(image, mod_id):
    kind = VEHICLES.get(mod_id)
    if kind is None:
        raise ValueError("This vehicle mod does not support removal from a save copy.")
    catalogue, sequence = directory_of(image)
    directory = catalogue["body"]
    world, locations = inspect(image,directory)
    marker = re.compile(r"runtime-spawn-[0-9]+-" + re.escape(mod_id))
    machines = world["machines"]
    records = world["authored_fleet"]["records"]
    if any(marker.fullmatch(row.get("id", "")) for row in records):
        raise ValueError("This worksite spawns the mod through its map. A save copy alone cannot remove that spawn.")
    targets = [i for i,machine in enumerate(machines) if marker.fullmatch(machine.get("authored_spawn_id",""))]
    if not targets:
        return image
    ids = {machines[i]["authored_spawn_id"] for i in targets}
    slots = set(targets)
    if targets != list(range(targets[0],len(machines))):
        raise ValueError("This mod is followed by other vehicles in the save. Removing it would change their saved slot indices.")
    if world["active_machine"] in slots or slots.intersection(world["machine_occupants"]):
        raise ValueError("A vehicle from this mod is occupied. Switch to another vehicle and save first.")
    if any(machines[i]["id"] != kind or machines[i].get("payload_m3",0) > 0 for i in targets):
        raise ValueError("Empty the mod vehicles before copying this save.")
    if slots.intersection(world["truck_cargo"]["beds"]):
        raise ValueError("This checkpoint associates stored truck cargo with a vehicle being removed.")
    for name,value in world.items():
        if name != "machines" and linked(value,ids,slots):
            raise ValueError("The save still links equipment or an operator to this mod. Detach it and save first.")

    begin,end = locations["machines"]
    original = b"".join(committed(image,entry) for entry in directory[begin:end])
    offset = len(msgpack.packb("machines"))
    amended = raw_array_without(original,offset,slots)
    if msgpack.unpackb(amended[offset:],strict_map_key=False) != machines[:targets[0]]:
        raise ValueError("The new machine list failed verification.")
    return replace_field(image, catalogue, sequence, begin, end, amended)


def replace_field(image, catalogue, sequence, begin, end, amended):
    directory = catalogue["body"]
    result = bytearray(image)
    updated = []
    for start in range(0,len(amended),CHUNK_SIZE):
        chunk = amended[start:start+CHUNK_SIZE]
        compressed = zstd.compress(chunk)
        updated.append({
            "offset": len(result), "length": len(compressed), "decoded": len(chunk), "encoded": len(chunk),
            "raw_hash": list(sha256(chunk).digest()), "compressed_hash": list(sha256(compressed).digest()), "base": None,
        })
        result.extend(compressed)
    catalogue["body"] = directory[:begin] + updated + directory[end:]
    packed = msgpack.packb(catalogue)
    footer = b"GWCOMMIT" + pack("<QQQ",len(result),len(packed),sequence+1) + sha256(packed).digest()
    result.extend(packed+footer+sha256(footer).digest())
    verified, _ = directory_of(result)
    if verified["body"][:begin] != directory[:begin] or verified["body"][begin+len(updated):] != directory[end:]:
        raise ValueError("The copy changed unrelated checkpoint data.")
    return result


def copy_without_vehicle(source, output, mod_id):
    image = Path(source).read_bytes()
    result = without_vehicle(image,mod_id)
    with Path(output).open("xb") as file:
        file.write(result)
