"""Exercise the packaged EC950EL Dig Assist branch without starting the game."""

import ctypes as C
import json
from pathlib import Path
from struct import pack_into
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ec530_rig import ec950_dig_assist
from excavator_rig import read_rig


def address(buffer):
    return C.addressof(buffer)


def machine_context(identity):
    context = C.create_string_buffer(0x4000)
    machine = C.create_string_buffer(0x620)
    name = C.create_string_buffer(identity)
    pack_into("<QQ", context, 0x2e50, address(machine), 1)
    pack_into("<Q", context, 0x3178, 0)
    pack_into("<QQ", machine, 8, address(name), len(identity))
    machine[0x616] = 25
    for offset, value in ((0x598, 0), (0x5c8, -.17), (0x5d4, -1.68), (0x5d8, -1.0)):
        pack_into("<f", machine, offset, value)
    return context, machine, name


def analogue_input(stick=0):
    values = C.create_string_buffer(0x1220)
    leaf = C.create_string_buffer(0x48)
    if stick:
        pack_into("<f", leaf, 8, stick)
        pack_into("<H", leaf, 0x36, 1)
        leaf[0x38] = 4  # native STICK_IN action
        pack_into("<QQQ", values, 0x10c8, address(leaf), 0, 1)
    return values, leaf


def status(state):
    return (int.from_bytes(state.raw[:4], "little") >> 18) & 7


def run(dll_path, rig_path):
    rig = read_rig(Path(rig_path).read_bytes())
    geometry = ec950_dig_assist(rig)
    config = C.create_string_buffer(40 + 64)
    pack_into("<I", config, 0, 0)  # EC950EL-only session
    config[40:104] = geometry.pack()
    dll = C.WinDLL(str(dll_path))
    control = dll.ec530_input_with_cameras
    control.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p,
                        C.c_uint, C.c_float, C.c_void_p, C.c_void_p]
    control.restype = C.c_void_p
    context, machine, name = machine_context(b"runtime-spawn-0-volvo-ec950el")
    state = C.create_string_buffer(0x700)
    scratch = C.create_string_buffer(0x2000)
    empty, unused = analogue_input()
    initial = control(address(context), address(empty), address(state), address(scratch),
                      3, 1/30, 0, address(config))
    assert initial == address(empty) and status(state) == 1, status(state)
    moving, leaf = analogue_input(.6)
    modified = control(address(context), address(moving), address(state), address(scratch),
                       1, 1/30, 0, address(config))
    assert modified in (address(moving), address(scratch))
    assert status(state) in (2, 5), status(state)
    assert C.c_uint32.from_buffer(state, 4).value == 1  # enabled
    print("EC950EL set grade and stick input reached the grade controller")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
