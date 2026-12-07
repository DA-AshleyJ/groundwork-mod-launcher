"""Check that carried machinery uses the deck pose written this physics step."""
import json
from math import cos, sin
from pathlib import Path
import sys

from unicorn import UC_HOOK_CODE
from unicorn.x86_const import UC_X86_REG_R13, UC_X86_REG_RBP, UC_X86_REG_RIP, UC_X86_REG_RSI, UC_X86_REG_RSP, UC_X86_REG_XMM0

from verify_drag_body import FLATBED, ToggleFixture
from verify_drag_hooklift import CARGO, DRAG, FRAME, MACHINE, STACK, WORLD
from runtime.man_drag_cargo import NATIVE_APPLY_NESTED_TRAILERS, NESTED_APPLY_SITES
from runtime.man_drag_geometry import rotate


PAYLOAD = MACHINE + 0x620
OLD_POSITION = (-12.0, -34.0, -56.0)
LOCAL_POSITION = (.2, .3, -1.8)
ROTATION = (sin(.20), 0.0, 0.0, cos(.20))


def main():
    executable, ident, motion_path = sys.argv[1:]
    track = json.loads(Path(motion_path).read_text(encoding="utf-8"))
    case = ToggleFixture(executable, ident.encode("ascii"), track)
    case.write(WORLD + 0x2e50, "<Q", 2)
    case.write(DRAG + 0x80, "<Q", 1)
    case.write(FLATBED + 0x68, "<Q", 0)
    case.write(FLATBED + 0x88, "<QI", 1, 1)
    case.write(FLATBED + 0xa8, "<3f", *LOCAL_POSITION)
    case.write(FLATBED + 0xb8, "<B", 22)
    case.write(FLATBED + 0x232, "<B", 0)
    case.write(PAYLOAD + 0x616, "<B", 22)

    next_pose = [21.0, 2.0, -31.0]
    def native_nested_pose():
        case.write(FLATBED + 0x178, "<7f", *ROTATION, *next_pose)

    for address, action in (
        (NATIVE_APPLY_NESTED_TRAILERS, native_nested_pose),
        (0x1493F7960, lambda: case.return_float(sin(case.xmm_float(UC_X86_REG_XMM0)))),
        (0x1493F798A, lambda: case.return_float(cos(case.xmm_float(UC_X86_REG_XMM0)))),
    ):
        if not any(lo <= address <= hi for lo, hi, _ in case.uc.mem_regions()):
            assert case.load_game_page(case.uc, None, address, 1, 0, None)
        case.uc.mem_write(address, b"\xc3")
        case.uc.hook_add(UC_HOOK_CODE, case.run_stub, action, begin=address, end=address)

    def update(site):
        case.uc.reg_write(UC_X86_REG_RBP, FRAME)
        case.uc.reg_write(UC_X86_REG_RSP, STACK)
        case.uc.emu_start(site, site + 5, count=2600)
        assert case.uc.reg_read(UC_X86_REG_RIP) == site + 5
        return case.read(PAYLOAD + 0x594, "<3f")

    for offset in (0x2710, 0x6CE8, 0x7528):
        case.write(FRAME + offset, "<Q", WORLD)
    case.uc.reg_write(UC_X86_REG_RSI, WORLD)
    case.uc.reg_write(UC_X86_REG_R13, WORLD)
    for site, _ in NESTED_APPLY_SITES:
        case.write(PAYLOAD + 0x594, "<3f", *OLD_POSITION)
        position = update(site)
        local_with_stock_deck_height = (LOCAL_POSITION[0], LOCAL_POSITION[1] + .43, LOCAL_POSITION[2])
        expected = [a + b for a, b in zip(next_pose, rotate(local_with_stock_deck_height, ROTATION), strict=True)]
        assert all(abs(a-b) < 1e-4 for a,b in zip(position, expected, strict=True)), (hex(site), position, expected)
        assert case.read(PAYLOAD + 0x607, "<B") == (1,)
        next_pose[2] += 1.0

    site = NESTED_APPLY_SITES[2][0]
    for failure_address, normal, changed in (
        (PAYLOAD + 0x604, 0, 1),    # A retired vehicle.
        (PAYLOAD + 0x616, 22, 6),   # An index reused by another kind.
        (CARGO + 0x40, 2, 1),      # Cargo that isn't a trailer.
        (DRAG + 0x230, 1, 2),      # A foreign carrier.
        (FLATBED + 0x232, 0, 4),   # A detached loading deck.
    ):
        case.write(PAYLOAD + 0x594, "<3f", *OLD_POSITION)
        case.write(failure_address, "<B", changed)
        assert update(site) == OLD_POSITION
        case.write(failure_address, "<B", normal)

    print("The valid secured vehicle follows the fresh native flatbed pose on every update path.")


if __name__ == "__main__":
    main()
