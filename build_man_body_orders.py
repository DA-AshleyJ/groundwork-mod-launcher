"""Add distinct, persistent purchase IDs for the two MAN body classes."""

from man_body_identity import BODY_ID_PREFIX as PREFIX, BODY_SUFFIXES as SUFFIXES
from vehicle_dealer_ids import MAN_BODY_DEALER_IDS


TIPPER_KIND = MAN_BODY_DEALER_IDS["man-tipper-body"]
FLATBED_KIND = MAN_BODY_DEALER_IDS["man-flatbed-body"]
TIPPER_TOKEN = 0x90
FLATBED_TOKEN = 0x91
ALLOCATOR = 0x147899900
FORMAT = 0x140078540


def install_man_body_orders(*, append, stub, stub_with_refs, jump, redirect_call,
                            register_frame, get_process_heap, heap_free):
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
    calls = (0x1478999ff, 0x147899c25, 0x147899d0b)
    selector = stub_with_refs(f"""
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
    """, {"ids": id_table})
    for site in calls:
        redirect_call(site, FORMAT, selector)

    # The native allocator owns its caller-provided home area. The
    # formatter call sees this byte and the candidate ordinal one word up.
    setup = 0x147899913
    jump(setup, bytes.fromhex("488b4208 4889442428"), stub(f"""
        mov byte ptr [rsp + 0x110], 0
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

    pending = 0x144b89a00
    jump(pending, bytes.fromhex("4883ec584180f804"), stub_with_refs(f"""
        cmp r8b, 2
        jne stock
        cmp r9b, {TIPPER_KIND}
        je tipper
        cmp r9b, {FLATBED_KIND}
        jne stock
        mov r8d, {FLATBED_TOKEN}
        lea r9, [rdx + 0x2878]
        add rdx, 0x29e8
        jmp {ALLOCATOR}
    tipper:
        lea rdx, [rip + tipper_id]
        xor r8d, r8d
        jmp {FORMAT}
    stock:
        sub rsp, 0x58
        cmp r8b, 4
        jmp {pending + 8}
    """, {"tipper_id": tipper_id}))
    delivery = stub_with_refs(f"""
        cmp r8b, {TIPPER_TOKEN}
        jne native_allocator
        lea rdx, [rip + tipper_id]
        xor r8d, r8d
        jmp {FORMAT}
    native_allocator:
        jmp {ALLOCATOR}
    """, {"tipper_id": tipper_id})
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

    code = stub(f"""
        cmp dl, 2
        jne stock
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
