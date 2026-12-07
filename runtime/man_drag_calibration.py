"""Native platform calibration selectors with a live trailer record."""

from hashlib import sha256
from math import isfinite
from struct import pack, pack_into

from runtime.man_wagon_drag import DRAWBAR_ID, NATIVE_PLATFORM


STOCK_ROW = 0x14B1F3618
STOCK_ROW_SIZE = 0x94
STOCK_ROW_SHA256 = "baa347a1d10f9f67ef54d9805db4048fcc04239233b5f668cf7d682c95aa54ea"
VISUAL_ROWS = 0x14A1B1E20
PHYSICS_ROWS = 0x14B353078
CALIBRATION_FIELDS = frozenset({
    0x08, 0x0C, 0x10, 0x24, 0x28, 0x34, 0x38, 0x3C, 0x44, 0x48, 0x4C, 0x50,
    0x60, 0x64, 0x68, 0x6C, 0x70, 0x74,
})

# Every entry has a record address live at the selection instruction. The
# instruction length and RIP displacement are checked before adding a stub.
# Some solvers have separate entry points for fixed and articulated support.
DIRECT_ROWS = (
    # Address, original LEA, result register, live record expression.
    (0x147380859, "488d05", "rax", "qword ptr [rbp+0x6be0]"),
    (0x147382796, "488d05", "rax", "rdi"),
    (0x1474D5650, "488d05", "rax", "rcx+rax"),
    (0x1474D57F0, "488d05", "rax", "rcx+rax"),
    (0x1474D5E7A, "488d05", "rax", "rcx+rax"),
    (0x147890110, "488d0d", "rcx", "r10"),
    (0x147892164, "488d05", "rax", "rcx"),
    (0x14789B27D, "488d05", "rax", "r13"),
    (0x14789CA30, "488d05", "rax", "r13"),
    (0x1478A0305, "488d05", "rax", "rbx"),
    (0x1478A16B1, "488d15", "rdx", "rbx"),
)

INDEXED_ROWS = (
    # Address, original LEA, table register, original indexed read, result, live record.
    (0x143C66D28, "488d05", "rax", "4a8b34f0", "rsi", "r15"),
    (0x143C66E04, "488d05", "rax", "4a8b04f0", "rax", "r15"),
    (0x143F6875F, "488d15", "rdx", "488b0cca", "rcx", "r8"),
    (0x14446260D, "4c8d15", "r10", "498b04c2", "rax", "qword ptr [rdx]"),
    (0x14737FD8C, "488d05", "rax", "4a8b14c0", "rdx", "rsi"),
    (0x14737FF96, "488d0d", "rcx", "4a8b0cc1", "rcx", "rsi"),
    (0x14737FFFC, "488d15", "rdx", "488b04c2", "rax", "rsi"),
    (0x1473820FA, "488d0d", "rcx", "488b04c1", "rax", "rdx"),
    (0x147392E44, "488d0d", "rcx", "488b04c1", "rax", "rsi"),
    (0x1473B9AC8, "488d0d", "rcx", "488b04c1", "rax", "r14"),
    (0x1474608ED, "488d0d", "rcx", "4c8b34c1", "r14", "r12"),
    (0x14788C2C8, "488d15", "rdx", "488b0cca", "rcx", "rsi"),
    (0x14788C458, "488d0d", "rcx", "488b3cc1", "rdi", "r12"),
    (0x14788E618, "488d0d", "rcx", "488b04c1", "rax", "rbx"),
    (0x147891B64, "488d15", "rdx", "4c8b04ca", "r8", "r14"),
    (0x1478959D7, "488d15", "rdx", "488b04ca", "rax", "rdi"),
    (0x14789811D, "488d0d", "rcx", "488b04c1", "rax", "rbp"),
    (0x14789852B, "488d0d", "rcx", "488b04c1", "rax", "rdi+rsi"),
    (0x147898C65, "488d0d", "rcx", "488b04c1", "rax", "rbp"),
    (0x147899E37, "488d0d", "rcx", "488b1cc1", "rbx", "rsi+rdi"),
    (0x14789A847, "488d05", "rax", "4a8b3cc0", "rdi", "rsi"),
    (0x14789AA29, "488d0d", "rcx", "4a8b0cc1", "rcx", "rsi"),
    (0x14789AA7B, "488d15", "rdx", "488b04c2", "rax", "rsi"),
    (0x14789C438, "488d0d", "rcx", "488b04c1", "rax", "r15"),
    (0x14789E46E, "488d0d", "rcx", "4c8b3408", "r14", "rdi"),
    (0x1478A051C, "488d0d", "rcx", "488b04c1", "rax", "rbx"),
    (0x1478A181C, "488d0d", "rcx", "4a8b0cf1", "rcx", "rbx"),
    (0x1478A2725, "488d0d", "rcx", "488b04c1", "rax", "rsi"),
    # Entry stores record + 0x1a0 at native RSP + 0x30.
    (0x1478A2E6C, "488d15", "rdx", "488b04c2", "rax", ("qword ptr [rsp+0x40]", -0x1A0)),
)

# Here the table base or kind is already live. Where an indexed read is
# shorter than a branch, the following instruction is replayed after selection.
DEFERRED_ROWS = (
    # Address, native read, following bytes, result, live record, scratch.
    (0x144B47358, "0fb606498b04c7", "", "rax", "rsi-0x230", "r11"),
    (0x147308AA3, "440fb68c10300200004f8b0cc8", "", "r9", "rax+rdx", "r11"),
    (0x1473296B6, "4f8b14d3", "0f57f6", "r10", "r8+r9", "rdx"),
    (0x1473F9956, "488b04c1", "0f57c9", "rax", "rsi", "r11"),
    (0x1474F0784, "488b04c1", "4c8b8380000000", "rax", "rbx", "r11"),
    (0x14789FD15, "4c8b04c2", "0f57d2", "r8", "rcx", "r11"),
)

# This helper evaluates one trailer against a list of tow vehicles. Keep the
# record in the otherwise unused R12 until the loop's row can be selected.
TOW_RANGE_CAPTURE = (0x1478A1A0C, bytes.fromhex("f30f10b1e0010000"))
TOW_RANGE_SELECT = (0x1478A1A67, bytes.fromhex("4c8d250a16ab03"))
TOW_RANGE_USE = (0x1478A1B15, bytes.fromhex("4b8b04fcf30f105838"))


def build_drag_calibration(pe, values):
    """Make an instance-specific calibration from the checked native row."""
    original = pe.get_data(STOCK_ROW - pe.OPTIONAL_HEADER.ImageBase, STOCK_ROW_SIZE)
    if sha256(original).hexdigest() != STOCK_ROW_SHA256:
        raise ValueError("Unrecognised native platform calibration")
    if not values or not values.keys() <= CALIBRATION_FIELDS:
        raise ValueError("Unexpected drawbar calibration field")
    row = bytearray(original)
    for offset, value in values.items():
        if not isfinite(value):
            raise ValueError(f"Invalid drawbar calibration at {offset:#x}")
        pack_into("<f", row, offset, value)
    return bytes(row)


def patch_man_drag_calibration(pe, jump, stub, compare, embed, *,
                               values, drawbar_id=DRAWBAR_ID):
    """Install the record-aware selectors for the checked native sites."""
    if not drawbar_id or len(drawbar_id) > 64 or b"\0" in drawbar_id:
        raise ValueError("Invalid drawbar trailer identity")

    direct = [(site, lea, result, "", result, record, STOCK_ROW)
              for site, lea, result, record in DIRECT_ROWS]
    indexed = [(site, lea, table, load, result, record,
                VISUAL_ROWS if site < 0x147000000 else PHYSICS_ROWS)
               for site, lea, table, load, result, record in INDEXED_ROWS]

    sites = []
    base = pe.OPTIONAL_HEADER.ImageBase
    for site, lea, table, load, result, record, target in direct + indexed:
        load_bytes = bytes.fromhex(load)
        expected = bytes.fromhex(lea) + pack("<i", target - site - 7) + load_bytes
        sites.append((site, table, load_bytes, b"", result, record, "r11", target, expected))
    for site, load, following, result, record, scratch in DEFERRED_ROWS:
        load_bytes = bytes.fromhex(load)
        following_bytes = bytes.fromhex(following)
        sites.append((site, None, load_bytes, following_bytes, result, record, scratch,
                      None, load_bytes + following_bytes))
    # The stock table lookup is moved from the loop to the point where R12
    # becomes the row pointer. Its native index in R15 is already materialised.
    select, select_original = TOW_RANGE_SELECT
    sites.append((select, "r12", bytes.fromhex("4f8b24fc"), b"", "r12", "r12", "r10",
                  PHYSICS_ROWS, select_original))
    signatures = [(site, expected) for site, _, _, _, _, _, _, _, expected in sites]
    signatures.extend((TOW_RANGE_CAPTURE, TOW_RANGE_USE))
    for site, expected in signatures:
        if pe.get_data(site - base, len(expected)) != expected:
            raise ValueError(f"Unexpected trailer calibration selector at {site:#x}")

    custom_row = embed(build_drag_calibration(pe, values))
    capture_site, capture_original = TOW_RANGE_CAPTURE
    capture = stub(f"""
        mov r12, rcx
        movss xmm6, dword ptr [rcx+0x1e0]
        jmp {capture_site + len(capture_original)}
    """, {}, capture_site)
    jump(capture_site, capture_original, capture)
    use_site, use_original = TOW_RANGE_USE
    use_row = stub(f"""
        mov rax, r12
        movss xmm3, dword ptr [rax+0x38]
        jmp {use_site + len(use_original)}
    """, {}, use_site)
    jump(use_site, use_original, use_row)

    for site, table, load_bytes, following, result, record, scratch, target, expected in sites:
        offset = 0
        if isinstance(record, tuple):
            record, offset = record
        capture = (f"mov {scratch}, {record}" if record.startswith("qword ") else
                   f"lea {scratch}, [{record}]")
        if offset:
            capture += f"\nlea {scratch}, [{scratch}{offset:+#x}]"
        table_lea = f"lea {table}, [rip + native_rows]" if table else ""
        native_load = ".byte " + ",".join(map(str, load_bytes)) if load_bytes else ""
        native_following = ".byte " + ",".join(map(str, following)) if following else ""
        refs = {"drag_row": custom_row}
        if target is not None:
            refs["native_rows"] = target
        selected = stub(f"""
            pushfq
            push {scratch}
            {capture}
            {table_lea}
            {native_load}
            cmp byte ptr [{scratch}+0x230], {NATIVE_PLATFORM}
            jne done
            cmp qword ptr [{scratch}+0x50], {len(drawbar_id)}
            jne done
            mov {scratch}, qword ptr [{scratch}+0x48]
            test {scratch}, {scratch}
            jz done
            {compare(scratch, drawbar_id, "done")}
            lea {result}, [rip + drag_row]
        done:
            pop {scratch}
            popfq
            {native_following}
            jmp {site+len(expected)}
        """, refs, site, extra_stack=(2 if scratch == "rdx" else 3, 16))
        jump(site, expected, selected)

    return custom_row
