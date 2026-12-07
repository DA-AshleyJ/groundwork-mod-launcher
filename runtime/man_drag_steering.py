"""Lock only the named MAN drawbar's native self-steering axles."""

from struct import unpack_from

from runtime.man_drag_hooklift import ATTACHED, TARGET
from runtime.man_wagon_drag import MAN_ID, NATIVE_MAN, NATIVE_PLATFORM


STEERING_STATE_SIZE = 8
AXLE_YAW = (0x1F4, 0x200, 0x20C)
SOLVER_STORES = (
    (0x1473803D6, bytes.fromhex("f30f11870c020000"), "rdi"),
    (0x14789AE1F, bytes.fromhex("f30f11860c020000"), "rsi"),
)
KEYBOARD_OPEN = 0x1448F7C85
CONTROLLER_OPEN = 0x1448FC731
PRIMARY_TITLE = 0x143C42B7B
PRIMARY_HELP = 0x143C42E81
SECONDARY_TITLE = 0x143C431F6
SECONDARY_HELP = 0x143C43215
RELEASE = 0x144909D7E
DISMISS_MENU = 0x144909DFD
WINCH_TITLE = 0x143C4327A
WINCH_HELP = 0x143C432AC

BODY_SCANS = (
    (0x14F5F80D6, bytes.fromhex("80b830020000000f851f020000"), "rax",
     0x14F5F80CB, 0x14F5F8302),
    (0x14F5F8C04, bytes.fromhex("4180b830020000000f85de030000"), "r8",
     0x14F5F8BF8, 0x14F5F8FF0),
)
PANEL_DISPATCH = 0x14F5F8DAB
PANEL_DISPATCH_BYTES = bytes.fromhex("80791b017544")
PANEL_SECONDARY = 0x14F5F8DF5

# Only the open MAN Equipment submenu uses these capabilities.
MAN_SUBMENU = (4, 5, 8, 9, 10, 13, 17, 18, 19, 20, 21)
MAN_BARE = (10, 17)


def previous_jump(read, site, original_size):
    """Chain the seed's checked MAN radial branch on unrelated actions."""
    original = read(site, original_size)
    if original[:1] != b"\xe9" or original[5:] != b"\x90" * (original_size - 5):
        raise ValueError(f"Unexpected MAN radial branch at {site:#x}")
    return original, site + 5 + unpack_from("<i", original, 1)[0]


def check_submenu(operand, fail):
    matches = "\n".join(f"cmp {operand},{mode}; je man_submenu" for mode in MAN_SUBMENU)
    return f"{matches}\njmp {fail}\nman_submenu:"


def selected_trailer(fail):
    return f"""
        lea r11,[rip+control_state]
        cmp byte ptr [r11+{TARGET}],1
        jne {fail}
        cmp byte ptr [r11+{ATTACHED}],1
        jne {fail}
    """


def patch_radial_body_scans(jump, stub, compare, *, drawbar_id):
    # An owned drawbar is a native platform. Let the subsequent MAN body
    # lookup see the rigid's own body, or classify the rigid as empty.
    for site, original, record, advance, reject in BODY_SCANS:
        code = stub(f"""
            push r11
            cmp byte ptr [{record}+0x230],{NATIVE_PLATFORM}
            jne native_test
            cmp qword ptr [{record}+0x50],{len(drawbar_id)}
            jne native_test
            mov r11,qword ptr [{record}+0x48]
            test r11,r11
            jz native_test
            {compare("r11", drawbar_id, "native_test")}
            pop r11
            jmp {advance}
        native_test:
            pop r11
            cmp byte ptr [{record}+0x230],0
            jne {reject}
            jmp {site + len(original)}
        """, {}, site, extra_stack=(2, 8))
        jump(site, original, code)


def patch_steering_solver(jump, stub, compare, *, drawbar_id, steering_state):
    for site, original, trailer in SOLVER_STORES:
        code = stub(f"""
            pushfq
            push rax
            push rcx
            cmp byte ptr [{trailer}+0x230],{NATIVE_PLATFORM}
            jne self_steer
            cmp byte ptr [{trailer}+0x232],2
            jne self_steer
            cmp qword ptr [{trailer}],1
            jne self_steer
            lea rax,[rip+steering_state]
            mov rcx,qword ptr [{trailer}+8]
            inc rcx
            cmp qword ptr [rax],rcx
            jne self_steer
            cmp qword ptr [{trailer}+0x50],{len(drawbar_id)}
            jne self_steer
            mov rcx,qword ptr [{trailer}+0x48]
            test rcx,rcx
            jz self_steer
            {compare("rcx", drawbar_id, "self_steer")}
            {chr(10).join(f"mov dword ptr [{trailer}+{offset}],0" for offset in AXLE_YAW)}
            jmp finish
        self_steer:
            movss dword ptr [{trailer}+0x20c],xmm0
        finish:
            pop rcx
            pop rax
            popfq
            jmp {site + len(original)}
        """, {"steering_state": steering_state}, site, extra_stack=(3, 24))
        jump(site, original, code)


def patch_radial_open(jump, stub, read, *, control_state, winch_state):
    for site, length, menu, capability, byte in (
        (KEYBOARD_OPEN, 11, "r8", "r9d", "r9b"),
        (CONTROLLER_OPEN, 10, "r14", "edx", "dl"),
    ):
        original, previous = previous_jump(read, site, length)
        code = stub(f"""
            push r11
            mov r11b,byte ptr [{menu}+0x15]
            mov byte ptr [rip+winch_state],r11b
            {selected_trailer("stock")}
            mov {capability},dword ptr [rbp+0x25d4]
            {check_submenu(capability, "stock")}
            mov byte ptr [{menu}+0x1a],{byte}
            mov byte ptr [{menu}+0x18],1
            pop r11
            jmp {site + length}
        stock:
            pop r11
            jmp {previous}
        """, {"control_state": control_state, "winch_state": winch_state}, site, extra_stack=(2, 8))
        jump(site, original, code)


def patch_radial_labels(jump, stub, read, *, control_state, steering_state):
    for site, length, menu, size, finish, locking, unlocking in (
        (SECONDARY_TITLE, 25, "r10", "r14d",
         "mov qword ptr [rbp+0x150],rax; jmp 0x143c42bb6",
         b"LOCK TRAILER STEERING", b"UNLOCK TRAILER STEERING"),
        (SECONDARY_HELP, 17, "rax", "ecx", "jmp 0x143c432cf",
         b"HOLD THE TRAILER WHEELS STRAIGHT", b"ALLOW THE TRAILER WHEELS TO SELF-STEER"),
    ):
        original, previous = previous_jump(read, site, length)
        code = stub(f"""
            push r11
            {selected_trailer("stock")}
            {check_submenu(f"byte ptr [{menu}+0x1a]", "stock")}
            lea r11,[rip+steering_state]
            cmp qword ptr [r11],0
            jne locked
            mov {size},{len(locking)}
            lea rax,[rip+lock_caption]
            jmp label_ready
        locked:
            mov {size},{len(unlocking)}
            lea rax,[rip+unlock_caption]
        label_ready:
            pop r11
            {finish}
        stock:
            pop r11
            jmp {previous}
        lock_caption: .byte {",".join(map(str, locking))}
        unlock_caption: .byte {",".join(map(str, unlocking))}
        """, {"control_state": control_state, "steering_state": steering_state}, site, extra_stack=(2, 8))
        jump(site, original, code)


def patch_truck_radial_labels(jump, stub, read, *, control_state, steering_state, winch_state):
    # The two winch sectors normally select or deselect the winch. Selecting
    # its current state is a no-op, so the hitched truck can use that sector
    # while retaining the opposite winch action and every body action.
    for site, original, menu, size, finish, locking, unlocking in (
        (WINCH_TITLE, bytes.fromhex("410fb64215"), "r10", "r14d",
         "mov qword ptr [rbp+0x150],rax; jmp 0x143c42bb6",
         b"LOCK TRAILER STEERING", b"UNLOCK TRAILER STEERING"),
        (WINCH_HELP, bytes.fromhex("0fb64815488d15acea4b06"), "rax", "ecx",
         "jmp 0x143c432cf", b"HOLD THE TRAILER WHEELS STRAIGHT", b"ALLOW THE TRAILER WHEELS TO SELF-STEER"),
    ):
        fallback = (
            f"movzx eax,byte ptr [r10+0x15]; jmp {site+len(original)}" if site == WINCH_TITLE else
            f"movzx ecx,byte ptr [rax+0x15]; lea rdx,[rip+stock_help]; jmp {site+len(original)}"
        )
        if read(site, len(original)) != original:
            raise ValueError(f"Unexpected winch label at {site:#x}")
        help_address = WINCH_HELP + 11 + unpack_from("<i", original, 7)[0] if site == WINCH_HELP else 0
        code = stub(f"""
            push r11
            cmp byte ptr [{menu}+0x14],1
            jne stock
            lea r11,[rip+winch_state]
            mov r11b,byte ptr [r11]
            cmp byte ptr [{menu}+0x15],r11b
            jne stock
            lea r11,[rip+control_state]
            cmp byte ptr [r11+{ATTACHED}],1
            jne stock
            cmp byte ptr [r11+{TARGET}],0
            jne stock
            {check_submenu(f"byte ptr [{menu}+0x1a]", "stock")}
            lea r11,[rip+steering_state]
            cmp qword ptr [r11],0
            jne locked
            mov {size},{len(locking)}
            lea rax,[rip+lock_caption]
            jmp done
        locked:
            mov {size},{len(unlocking)}
            lea rax,[rip+unlock_caption]
        done:
            pop r11
            {finish}
        stock:
            pop r11
            {fallback}
        lock_caption: .byte {",".join(map(str, locking))}
        unlock_caption: .byte {",".join(map(str, unlocking))}
        """, {"control_state": control_state, "steering_state": steering_state,
                "winch_state": winch_state, **({"stock_help": help_address} if help_address else {})},
            site, extra_stack=(2, 8))
        jump(site, original, code)


def patch_bare_trailer_pto(jump, stub, read, *, control_state):
    # The seed puts PTO on the second sector when no rigid body is fitted.
    # With Trailer selected the second sector is steering, so keep PTO first.
    for primary, primary_length, secondary, secondary_length, menu in (
        (PRIMARY_TITLE, 22, SECONDARY_TITLE, 25, "r10"),
        (PRIMARY_HELP, 17, SECONDARY_HELP, 17, "rax"),
    ):
        original, previous = previous_jump(read, primary, primary_length)
        _, power = previous_jump(read, secondary, secondary_length)
        code = stub(f"""
            push r11
            {selected_trailer("stock")}
            cmp byte ptr [{menu}+0x1a],{MAN_BARE[0]}
            je power
            cmp byte ptr [{menu}+0x1a],{MAN_BARE[1]}
            jne stock
        power:
            pop r11
            jmp {power}
        stock:
            pop r11
            jmp {previous}
        """, {"control_state": control_state}, primary, extra_stack=(2, 8))
        jump(primary, original, code)

    code = stub(f"""
        push r11
        {selected_trailer("stock")}
        cmp edx,{MAN_BARE[0]}
        je power
        cmp edx,{MAN_BARE[1]}
        jne stock
    power:
        pop r11
        jmp {PANEL_SECONDARY}
    stock:
        pop r11
        cmp byte ptr [rcx+0x1b],1
        jne {PANEL_SECONDARY}
        jmp {PANEL_DISPATCH + len(PANEL_DISPATCH_BYTES)}
    """, {"control_state": control_state}, PANEL_DISPATCH, extra_stack=(2, 8))
    jump(PANEL_DISPATCH, PANEL_DISPATCH_BYTES, code)


def patch_radial_action(jump, stub, compare, read, *, drawbar_id, control_state, steering_state):
    original, previous = previous_jump(read, RELEASE, 9)
    code = stub(f"""
        cmp byte ptr [rcx+0x14],1
        jne stock
        cmp byte ptr [rcx+0x12],0
        jne stock
        cmp byte ptr [rcx+0x1b],1
        je stock
        lea r11,[rip+control_state]
        cmp byte ptr [r11+{ATTACHED}],1
        jne stock
        cmp byte ptr [r11+{TARGET}],1
        je trailer_steering
        cmp byte ptr [rcx+0x19],0
        jne stock
        cmp byte ptr [rcx+0x17],0
        jne stock
        cmp byte ptr [rcx+0x15],r9b
        jne stock
        jmp steering
    trailer_steering:
        cmp byte ptr [rcx+0x19],1
        jne stock
        cmp byte ptr [rcx+0x18],1
        jne stock
    steering:
        {check_submenu("byte ptr [rcx+0x1a]", "stock")}
        mov rax,qword ptr [rbp+0x27f0]
        test rax,rax
        jz dismiss
        cmp byte ptr [rax+0x100c],0
        jne dismiss
        mov rdx,qword ptr [rax+0x3170]
        cmp rdx,qword ptr [rax+0x2e50]
        jae dismiss
        imul r10,rdx,0x620
        add r10,qword ptr [rax+0x2e48]
        cmp byte ptr [r10+0x616],{NATIVE_MAN}
        jne dismiss
        cmp qword ptr [r10+0x10],{len(MAN_ID)}
        jne dismiss
        mov r11,qword ptr [r10+8]
        test r11,r11
        jz dismiss
        {compare("r11", MAN_ID, "dismiss")}
        mov r8,qword ptr [rax+0x29f8]
        mov r9,qword ptr [rax+0x29f0]
    find_trailer:
        test r8,r8
        jz dismiss
        cmp byte ptr [r9+0x230],{NATIVE_PLATFORM}
        jne next_trailer
        cmp byte ptr [r9+0x232],2
        jne next_trailer
        cmp qword ptr [r9],1
        jne next_trailer
        cmp qword ptr [r9+8],rdx
        jne next_trailer
        cmp qword ptr [r9+0x50],{len(drawbar_id)}
        jne next_trailer
        mov r11,qword ptr [r9+0x48]
        test r11,r11
        jz next_trailer
        {compare("r11", drawbar_id, "next_trailer")}
        lea r11,[rip+steering_state]
        inc rdx
        cmp qword ptr [r11],rdx
        je unlock
        mov qword ptr [r11],rdx
        {chr(10).join(f"mov dword ptr [r9+{offset}],0" for offset in AXLE_YAW)}
        jmp dismiss
    unlock:
        mov qword ptr [r11],0
        jmp dismiss
    next_trailer:
        add r9,0x238
        dec r8
        jmp find_trailer
    dismiss:
        mov byte ptr [rcx+0x1a],2
        jmp {DISMISS_MENU}
    stock:
        jmp {previous}
    """, {"control_state": control_state, "steering_state": steering_state}, RELEASE)
    jump(RELEASE, original, code)


def patch_drag_steering(jump, stub, compare, *, drawbar_id, control_state, steering_state, winch_state, read):
    """Toggle wheel yaw in Equipment from either target when the drawbar is hitched."""
    patch_radial_body_scans(jump, stub, compare, drawbar_id=drawbar_id)
    patch_steering_solver(jump, stub, compare, drawbar_id=drawbar_id, steering_state=steering_state)
    patch_radial_open(jump, stub, read, control_state=control_state, winch_state=winch_state)
    # Resolve the seed PTO labels before the secondary sector becomes steering.
    patch_bare_trailer_pto(jump, stub, read, control_state=control_state)
    patch_radial_labels(jump, stub, read, control_state=control_state, steering_state=steering_state)
    patch_truck_radial_labels(jump, stub, read, control_state=control_state, steering_state=steering_state,
                              winch_state=winch_state)
    patch_radial_action(jump, stub, compare, read, drawbar_id=drawbar_id, control_state=control_state,
                        steering_state=steering_state)
