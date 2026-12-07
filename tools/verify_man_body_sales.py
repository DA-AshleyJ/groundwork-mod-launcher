"""Regression cases for the emitted Groundwork dealer fleet routes."""

from struct import pack, pack_into, unpack

from unicorn.x86_const import (
    UC_X86_REG_RAX, UC_X86_REG_RBP, UC_X86_REG_RCX, UC_X86_REG_RDI, UC_X86_REG_RDX,
    UC_X86_REG_RSI, UC_X86_REG_R8, UC_X86_REG_R9, UC_X86_REG_R13, UC_X86_REG_R14,
    UC_X86_REG_R15,
)
from runtime.man_wagon_drag import DRAWBAR_ID
from runtime.vehicle_dealer_ids import MAN_DRAWBAR_DEALER_ID


def verify_trailer_fleet(run, scratch, *, drawbar=False):
    world = scratch + 0x2000
    array = scratch + 0x7000
    frame = scratch + 0x11000
    fleet = (
        (1, b"runtime-aggregate-tipper-9", 2, 0xFE),
        (0, b"runtime-low-loader-0", 2, 0xFD),
        (0, b"runtime-low-loader-A", 2, 0xFC),
        (0, b"runtime-low-loader-b", 2, 0xFD),
        (0, b"runtime-low-loader-2", 1, 0),
        (1, b"runtime-platform-trailer-0", 2, 0),
        (1, b"runtime-aggregate-tipper-X", 2, 0),
    )
    if drawbar:
        fleet += ((1, DRAWBAR_ID, 2, MAN_DRAWBAR_DEALER_ID), (1, DRAWBAR_ID + b"x", 2, 0))
    records = bytearray(0x238 * len(fleet))
    writes = [(world + 0x29F0, pack("<QQ", array, len(fleet)))]
    for index, (physics_kind, identity, _, _) in enumerate(fleet):
        pointer = scratch + 0x6000 + index * 0x40
        offset = index * 0x238
        records[offset + 0x48:offset + 0x58] = pack("<QQ", pointer, len(identity))
        records[offset + 0x230] = physics_kind
        writes.append((pointer, identity))
    writes.append((array, bytes(records)))

    for index, (_, identity, category, kind) in enumerate(fleet):
        cpu, _ = run(
            0x144C992D2, [scratch + 0x1F000],
            {UC_X86_REG_RCX: world, UC_X86_REG_R8: index}, writes,
        )
        assert cpu.reg_read(UC_X86_REG_RAX) == category, f"Wrong product category for {identity!r}"
        assert cpu.reg_read(UC_X86_REG_RDX) == kind, f"Wrong dealer kind for {identity!r}"

        selection = scratch + 0x14000
        returned = scratch + 0x16C00
        cpu, _ = run(
            0x144C99440, [scratch + 0x1F000],
            {UC_X86_REG_RCX: selection, UC_X86_REG_RDX: world,
             UC_X86_REG_R8: returned, UC_X86_REG_R9: 1},
            writes + [(scratch + 0x828, pack("<Q", index))],
        )
        selected = bytes(cpu.mem_read(selection, 0x1A))
        native_kind, selected_index, selected_hash = unpack("<QQQ", selected[:24])
        expected_hash = 0xCBF29CE484222325
        for byte in identity:
            expected_hash = ((expected_hash ^ byte) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
        assert (native_kind, selected_index, selected_hash) == (1, index, expected_hash)
        assert selected[24:] == bytes((category, kind))
        for correct in (True, False):
            confirmed = selected[:24] if correct else pack("<QQQ", 1, index, selected_hash ^ 1)
            _, stop = run(
                0x1473CE300, [0x1473CE35A, 0x1473CE422],
                {UC_X86_REG_RCX: world, UC_X86_REG_RDX: selection},
                writes + [(selection, confirmed)],
            )
            assert (stop == 0x1473CE35A) == correct, f"Sale hash validation changed for {identity!r}"

        candidates = (0, 0xFC, 0xFD, 0xFE, MAN_DRAWBAR_DEALER_ID) if drawbar else (0, 0xFC, 0xFD, 0xFE)
        for candidate in candidates:
            _, stop = run(
                0x144C4C990, [0x144C4C948, 0x144C4C9B8], {UC_X86_REG_RBP: frame},
                [(frame + 0x358, bytes((category, kind))),
                 (frame + 0x758, pack("<I", 2)),
                 (frame + 0x798, bytes((candidate,))),
                 (frame + 0x7D0, b"\x02")],
            )
            matched = stop == 0x144C4C9B8
            assert matched == (category == 2 and candidate == kind), (
                f"Wrong sale row under card {candidate:#x} for {identity!r}"
            )

    counts = ((2, 0xFD, 2), (2, 0xFC, 1), (2, 0xFE, 1),
              (2, 0, 3 if drawbar else 2), (1, 0, 1), (3, 0, 0))
    if drawbar:
        counts += ((2, MAN_DRAWBAR_DEALER_ID, 1),)
    for category, kind, expected in counts:
        cpu, _ = run(
            0x144B87010, [scratch + 0x1F000],
            {UC_X86_REG_RCX: world, UC_X86_REG_RDX: category, UC_X86_REG_R8: kind}, writes,
            instruction_limit=1800,
        )
        assert cpu.reg_read(UC_X86_REG_RAX) == expected, f"Wrong owned count for {category}:{kind:#x}"
    print("Verified distinct owned counts and sale rows for MAN bodies, the UK tipper and stock trailers"
          + (", including the separate drawbar" if drawbar else ""))
    verify_machine_fleet(run, scratch)


def verify_machine_fleet(run, scratch):
    world, fleet, frame = scratch + 0x2000, scratch + 0x7000, scratch + 0x11000
    ready, exhausted = 0x144C4D0CA, 0x144C4CE3C
    for identities in ((b"hooklift-probe-truck", b"runtime-spawn-8-k440"),
                       (b"runtime-spawn-8-k440", b"hooklift-probe-truck"),
                       (b"runtime-spawn-8-k440", b"runtime-spawn-9-k440")):
        records = bytearray(len(identities) * 0x620)
        writes = [
            (world + 0x2E48, pack("<QQ", fleet, len(identities))),
            (frame + 0x7B0, pack("<QQ", world, fleet + len(records))),
        ]
        for index, identity in enumerate(identities):
            pointer = scratch + 0x6000 + index * 0x40
            pack_into("<QQ", records, index * 0x620 + 8, pointer, len(identity))
            records[index * 0x620 + 0x616] = 9
            writes.append((pointer, identity))
        writes.append((fleet, bytes(records)))

        for kind in (2, 9):
            indices = [index for index, identity in enumerate(identities)
                       if (identity == b"hooklift-probe-truck") == (kind == 2)]
            for start in range(len(identities)):
                expected = next((index for index in indices if index >= start), None)
                cpu, stop = run(
                    0x144C4CFF3, [ready, exhausted],
                    {UC_X86_REG_RBP: frame, UC_X86_REG_RDI: start, UC_X86_REG_R14: fleet + start * 0x620},
                    writes + [(frame + 0x798, bytes((kind,)))],
                )
                assert (stop == ready) == (expected is not None), (identities, start, kind)
                if expected is None:
                    continue
                index = cpu.reg_read(UC_X86_REG_RDI)
                assert index == expected
                assert cpu.reg_read(UC_X86_REG_R14) == fleet + (index + 1) * 0x620

                # The existing button stores the real fleet index, even
                # after earlier records were excluded by the card filter.
                row = scratch + 0x16000
                cpu, _ = run(0x144C4D1C0, [0x144C4D1CA],
                             {UC_X86_REG_RAX: row, UC_X86_REG_RDI: index})
                assert bytes(cpu.mem_read(row + 0x18, 1)) == b"\x28"
                selected_index, = unpack("<Q", cpu.mem_read(row + 0x20, 8))
                assert selected_index == expected

                confirmation = scratch + 0x16400
                cpu, _ = run(
                    0x1475078AC, [0x1475078C1],
                    {UC_X86_REG_R13: world, UC_X86_REG_R15: confirmation},
                    [(confirmation + 0x18, pack("<Q", selected_index))],
                )
                assert cpu.reg_read(UC_X86_REG_RCX) == world
                assert cpu.reg_read(UC_X86_REG_RDX) == expected
    print("Verified MAN and K440 owned rows select their exact native machine sale indices")
