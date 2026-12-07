"""Add distinct, persistent purchase IDs for the two MAN body classes."""

from runtime.man_body_identity import BODY_ID_PREFIX as PREFIX, BODY_SUFFIXES as SUFFIXES
from runtime.man_wagon_drag import DRAWBAR_ID
from runtime.vehicle_dealer_ids import MAN_BODY_DEALER_IDS, MAN_DRAWBAR_DEALER_ID, TIPPER_DEALER_ID


TIPPER_KIND = MAN_BODY_DEALER_IDS["man-tipper-body"]
FLATBED_KIND = MAN_BODY_DEALER_IDS["man-flatbed-body"]
TIPPER_TOKEN = 0x90
FLATBED_TOKEN = 0x91
DRAWBAR_TOKEN = 0x92
UK_TIPPER_TOKEN = 0x81
ALLOCATOR = 0x147899900
FORMAT = 0x140078540


def patch_pending_trailer_ids(jump, stub_with_refs, *, man_tipper_id=None, drawbar_id=None, uk_tipper=False):
    site = 0x144b89a00
    choices = ""
    refs = {}
    if man_tipper_id is not None:
        refs["tipper_id"] = man_tipper_id
        choices += f"""
            cmp r9b, {TIPPER_KIND}
            jne check_flatbed
            lea rdx, [rip + tipper_id]
            xor r8d, r8d
            jmp {FORMAT}
        check_flatbed:
            cmp r9b, {FLATBED_KIND}
            jne check_drawbar
            mov r8d, {FLATBED_TOKEN}
            jmp allocate
        check_drawbar:
        """
    if drawbar_id is not None:
        refs["drawbar_id"] = drawbar_id
        choices += f"""
            cmp r9b, {MAN_DRAWBAR_DEALER_ID}
            jne check_uk
            lea rdx, [rip + drawbar_id]
            xor r8d, r8d
            jmp {FORMAT}
        check_uk:
        """
    if uk_tipper:
        choices += f"""
            cmp r9b, {TIPPER_DEALER_ID}
            jne stock
            mov r8d, {UK_TIPPER_TOKEN}
            jmp allocate
        """
    jump(site, bytes.fromhex("4883ec584180f804"), stub_with_refs(f"""
        cmp r8b, 2
        jne stock
        {choices}
    stock:
        sub rsp, 0x58
        cmp r8b, 4
        jmp {site + 8}
    allocate:
        lea r9, [rdx + 0x2878]
        add rdx, 0x29e8
        jmp {ALLOCATOR}
    """, refs))


def drawbar_admission(stub_with_refs, register_frame, compare, *, get_process_heap, heap_free):
    """Check both delivered and reserved native IDs before charging for a drawbar."""
    check = stub_with_refs(f"""
        sub rsp, 0x58
        lea rdx, [rcx + 0x29e8]
        lea r9, [rcx + 0x2878]
        lea rcx, [rsp + 0x30]
        mov r8d, {DRAWBAR_TOKEN}
        call {ALLOCATOR}
        mov byte ptr [rsp + 0x48], 0
        cmp qword ptr [rsp + 0x40], {len(DRAWBAR_ID)}
        jne free_candidate
        mov r10, qword ptr [rsp + 0x38]
        test r10, r10
        jz free_candidate
        {compare("r10", DRAWBAR_ID, "free_candidate")}
        mov byte ptr [rsp + 0x48], 1
    free_candidate:
        cmp qword ptr [rsp + 0x30], 0
        je result
        lea rax, [rip + get_heap]
        call qword ptr [rax]
        mov rcx, rax
        xor edx, edx
        mov r8, qword ptr [rsp + 0x38]
        lea rax, [rip + free_heap]
        call qword ptr [rax]
    result:
        movzx eax, byte ptr [rsp + 0x48]
        add rsp, 0x58
        ret
    """, {"get_heap": get_process_heap, "free_heap": heap_free})
    register_frame(check, 0x58)
    return check


def guarded_drawbar_order(stub, register_frame, *, check, native_action):
    guarded = stub(f"""
        sub rsp, 0x58
        mov qword ptr [rsp + 0x30], rcx
        mov qword ptr [rsp + 0x38], rdx
        mov qword ptr [rsp + 0x40], r8
        mov qword ptr [rsp + 0x48], r9
        mov rcx, qword ptr [rbp + 0x19d8]
        test rcx, rcx
        jz unavailable
        mov rcx, qword ptr [rcx]
        test rcx, rcx
        jz unavailable
        call {check}
        test al, al
        jz unavailable
        mov rcx, qword ptr [rsp + 0x30]
        mov rdx, qword ptr [rsp + 0x38]
        mov r8, qword ptr [rsp + 0x40]
        mov r9, qword ptr [rsp + 0x48]
        add rsp, 0x58
        jmp {native_action}
    unavailable:
        xor eax, eax
        add rsp, 0x58
        ret
    """)
    register_frame(guarded, 0x58)
    return guarded


def install_man_body_orders(*, append, stub, stub_with_refs, compare, jump, redirect_call,
                            register_frame, get_process_heap, heap_free, uk_tipper, drawbar=False):
    # Keep the native collision search, which checks live trailers and
    # the saved string index. Only the ID generator changes for MAN bodies.
    flatbed_ids = tuple(
        bytes([len(PREFIX) + 1]) + PREFIX + bytes([suffix]) + b"\0"
        for suffix in SUFFIXES[1]
    )
    record_size = len(flatbed_ids[0])
    class_size = len(flatbed_ids)
    id_table = append(b"".join(flatbed_ids), 8)
    # The legacy bulk-fill receiver binds a single world-level tipper.
    # Multiple flatbeds use the game's per-body secured vehicle records.
    tipper_id = append(bytes([len(PREFIX) + 1]) + PREFIX + b"0\0")
    drawbar_id = append(bytes([len(DRAWBAR_ID)]) + DRAWBAR_ID + b"\0") if drawbar else None
    drawbar_selector = """
        cmp byte ptr [rsp + 0x118], 2
        jne flatbed_id
        cmp qword ptr [rsp + 0x28], 0
        jne stock
        lea rdx, [rip + drawbar_id]
        xor r8d, r8d
        jmp stock
    flatbed_id:
    """ if drawbar else ""
    calls = (0x1478999ff, 0x147899c25, 0x147899d0b)
    selector = stub_with_refs(f"""
        {drawbar_selector}
        cmp byte ptr [rsp + 0x118], 0
        jz stock
        mov rax, qword ptr [rsp + 0x28]
        cmp rax, {class_size}
        jae stock
        imul eax, {record_size}
        lea rdx, [rip + ids]
        add rdx, rax
        xor r8d, r8d
    stock:
        jmp {FORMAT}
    """, {"ids": id_table} | ({"drawbar_id": drawbar_id} if drawbar else {}))
    for site in calls:
        redirect_call(site, FORMAT, selector)

    # The native allocator owns its caller-provided home area. The
    # formatter call sees this byte and the candidate ordinal one word up.
    setup = 0x147899913
    drawbar_setup = f"""
        cmp r8b, {DRAWBAR_TOKEN}
        jne check_flatbed
        mov byte ptr [rsp + 0x110], 2
        mov r8d, 1
        jmp stock
    check_flatbed:
    """ if drawbar else ""
    jump(setup, bytes.fromhex("488b4208 4889442428"), stub(f"""
        mov byte ptr [rsp + 0x110], 0
        {drawbar_setup}
        cmp r8b, {FLATBED_TOKEN}
        jne stock
        mov byte ptr [rsp + 0x110], 1
        xor r8d, r8d
    stock:
        mov rax, qword ptr [rdx + 8]
        mov qword ptr [rsp + 0x28], rax
        jmp {setup + 9}
    """, setup))

    # Start the MAN class at its legacy alias and retain 0 and 1 as
    # reserved numeric suffixes for the stock low-loader's own search.
    for site, expected, initialise, minimum, first, continuation in (
        (0x147899981, "48899c2498000000", "mov qword ptr [rsp + 0x98], rbx",
         "cmp rbx, 2; jae done; mov ebx, 2", "xor ebx, ebx", 0x147899989),
        (0x147899bc3, "4c8d642458", "lea r12, [rsp + 0x58]",
         "cmp rbx, 2; jae done; mov ebx, 2", "xor ebx, ebx", 0x147899bc8),
        (0x147899ca4, "4531e44c8d6c2420", "xor r12d, r12d; lea r13, [rsp + 0x20]",
         "mov r12d, 2", "", 0x147899cac),
    ):
        jump(site, bytes.fromhex(expected), stub(f"""
            {initialise}
            cmp byte ptr [rsp + 0x110], 0
            jne man_body
            test r8b, r8b
            jne done
            {minimum}
            jmp done
        man_body:
            {first}
        done:
            jmp {continuation}
        """, site))

    patch_pending_trailer_ids(jump, stub_with_refs, man_tipper_id=tipper_id,
                              drawbar_id=drawbar_id, uk_tipper=uk_tipper)
    drawbar_delivery = f"""
        cmp r8b, {DRAWBAR_TOKEN}
        jne check_tipper
        lea rdx, [rip + drawbar_id]
        xor r8d, r8d
        jmp {FORMAT}
    check_tipper:
    """ if drawbar else ""
    delivery = stub_with_refs(f"""
        {drawbar_delivery}
        cmp r8b, {TIPPER_TOKEN}
        jne native_allocator
        lea rdx, [rip + tipper_id]
        xor r8d, r8d
        jmp {FORMAT}
    native_allocator:
        jmp {ALLOCATOR}
    """, {"tipper_id": tipper_id} | ({"drawbar_id": drawbar_id} if drawbar else {}))
    redirect_call(0x147503a92, ALLOCATOR, delivery)

    # Apply the capacity check before the native checkout can debit the player.
    # The native allocator checks a second reservation tree. When it exists,
    # preflight through that same allocator and release the temporary String.
    gate = 0x144b1b7e0
    prefix = "\n".join(
        f"cmp dword ptr [r10 + {offset}], {int.from_bytes(PREFIX[offset:offset+4], 'little')}; jne cleanup"
        for offset in (0, 4, 8, 12)
    )
    reservation_check = stub_with_refs(f"""
        sub rsp, 0x78
        mov qword ptr [rsp + 0x48], rcx
        mov qword ptr [rsp + 0x50], rdx
        mov qword ptr [rsp + 0x58], r8
        mov qword ptr [rsp + 0x60], r9
        lea rcx, [rsp + 0x30]
        lea rdx, [r10 + 0x29e8]
        mov r8d, {FLATBED_TOKEN}
        lea r9, [r10 + 0x2878]
        call {ALLOCATOR}
        mov byte ptr [rsp + 0x68], 0
        cmp qword ptr [rsp + 0x40], {len(PREFIX) + 1}
        jne cleanup
        mov r10, qword ptr [rsp + 0x38]
        {prefix}
        mov eax, dword ptr [r10 + 16]
        cmp eax, {int.from_bytes(PREFIX[16:] + b"1", "little")}
        je accepted
        sub eax, {int.from_bytes(PREFIX[16:] + b"A", "little")}
        test eax, 0x00ffffff
        jne cleanup
        shr eax, 24
        cmp eax, {class_size - 2}
        ja cleanup
    accepted:
        mov byte ptr [rsp + 0x68], 1
    cleanup:
        cmp qword ptr [rsp + 0x30], 0
        je result
        lea rax, [rip + get_heap]
        call qword ptr [rax]
        mov rcx, rax
        xor edx, edx
        mov r8, qword ptr [rsp + 0x38]
        lea rax, [rip + free_heap]
        call qword ptr [rax]
    result:
        xor eax, eax
        cmp byte ptr [rsp + 0x68], 0
        je finish
        mov rcx, qword ptr [rsp + 0x48]
        mov rdx, qword ptr [rsp + 0x50]
        mov r8, qword ptr [rsp + 0x58]
        mov r9, qword ptr [rsp + 0x60]
        mov rax, qword ptr [rsp + 0xa0]
        mov qword ptr [rsp + 0x20], rax
        mov rax, qword ptr [rsp + 0xa8]
        mov qword ptr [rsp + 0x28], rax
        call {gate}
    finish:
        add rsp, 0x78
        ret
    """, {"get_heap": get_process_heap, "free_heap": heap_free})
    register_frame(reservation_check, 0x78)

    buy_drawbar = ""
    if drawbar:
        check = drawbar_admission(stub_with_refs, register_frame, compare,
                                  get_process_heap=get_process_heap, heap_free=heap_free)
        buy = guarded_drawbar_order(stub, register_frame, check=check, native_action=gate)
        buy_drawbar = f"cmp r8b, {MAN_DRAWBAR_DEALER_ID}; je {buy}"
        hire = 0x144B161F0
        hire_drawbar = guarded_drawbar_order(stub, register_frame, check=check, native_action=hire)
        hire_gate = stub(f"""
            cmp r9b, 2
            jne stock
            cmp byte ptr [rsp + 0x28], {MAN_DRAWBAR_DEALER_ID}
            je {hire_drawbar}
        stock:
            jmp {hire}
        """)
        redirect_call(0x144C3707B, hire, hire_gate)

    code = stub(f"""
        cmp dl, 2
        jne stock
        {buy_drawbar}
        cmp r8b, {TIPPER_KIND}
        je start
        cmp r8b, {FLATBED_KIND}
        jne stock
    start:
        mov qword ptr [rsp + 8], r9
        mov r9, qword ptr [rbp + 0x19d8]
        test r9, r9
        jz reject
        mov r9, qword ptr [r9]
        test r9, r9
        jz reject
        mov r10, qword ptr [r9 + 0x29f0]
        imul r11, qword ptr [r9 + 0x29f8], 0x238
        add r11, r10
        xor r9d, r9d
    scan:
        cmp r10, r11
        jae checkout
        cmp qword ptr [r10 + 0x50], {len(PREFIX) + 1}
        jne next
        mov rax, qword ptr [r10 + 0x48]
        test rax, rax
        jz next
        cmp dword ptr [rax], {int.from_bytes(PREFIX[:4], "little")}
        jne next
        cmp dword ptr [rax + 4], {int.from_bytes(PREFIX[4:8], "little")}
        jne next
        cmp dword ptr [rax + 8], {int.from_bytes(PREFIX[8:12], "little")}
        jne next
        cmp dword ptr [rax + 12], {int.from_bytes(PREFIX[12:16], "little")}
        jne next
        mov eax, dword ptr [rax + 16]
        cmp r8b, {TIPPER_KIND}
        je tipper
        cmp eax, {int.from_bytes(PREFIX[16:] + b"1", "little")}
        je count
        sub eax, {int.from_bytes(PREFIX[16:] + b"A", "little")}
        jmp check_letter
    tipper:
        cmp eax, {int.from_bytes(PREFIX[16:] + b"0", "little")}
        je reject
        jmp next
    check_letter:
        test eax, 0x00ffffff
        jne next
        shr eax, 24
        cmp eax, {class_size - 2}
        ja next
    count:
        inc r9d
        cmp r9d, {class_size}
        jae reject
    next:
        add r10, 0x238
        jmp scan
    reject:
        xor eax, eax
        ret
    checkout:
        mov r9, qword ptr [rsp + 8]
        cmp r8b, {FLATBED_KIND}
        jne stock
        mov r10, qword ptr [rbp + 0x19d8]
        mov r10, qword ptr [r10]
        cmp qword ptr [r10 + 0x2878], 0
        je stock
        jmp {reservation_check}
    stock:
        jmp {gate}
    """)
    redirect_call(0x144c373ce, gate, code)
