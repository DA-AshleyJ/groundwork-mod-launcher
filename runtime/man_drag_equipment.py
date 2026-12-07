"""Expose drawbar and trailer body coupling in the native Equipment dial."""
from runtime.man_drag_hooklift import TARGET
from runtime.man_drag_steering import MAN_SUBMENU
from runtime.man_wagon_drag import MAN_FLATBED, MAN_ID, NATIVE_MAN, NATIVE_PLATFORM, PTO_POWERED


OPEN_SITES = (
    (0x1448F7C90, bytes.fromhex("890a41c6401d01"), "r8",
     "mov dword ptr [rdx],ecx; mov byte ptr [r8+0x1d],1"),
    (0x1448FC73B, bytes.fromhex("41c6461e01"), "r14",
     "mov byte ptr [r14+0x1e],1"),
)
TITLE_SITE = 0x143C4322D
HELP_SITE = 0x143C4324C
DISPATCH_SITE = 0x144909E2A
DISPATCH_ORIGINAL = bytes.fromhex("80791701751c807916007416")
NATIVE_QUEUE = 0x144909DF5
NATIVE_DISMISS = 0x144909DFD
NATIVE_NEXT_ACTION = 0x144909E4C
NATIVE_DRAWBAR_ACTION = 0x36
RIGID_REQUEST_RESET = 0x14FB0EB5A
RIGID_REQUEST_BODY_SCAN = 0x14FB0EC5C
RIGID_REQUEST_QUEUE = 0x14FB0ED3C
NATIVE_HITCH_PENDING = 0x14C8F3A80

CAPTIONS = (
    (b"HITCH DRAWBAR", b"LINE UP THE DRAWBAR AND PARK"),
    (b"UNHITCH DRAWBAR", b"RELEASE THE DRAWBAR FROM THE TRUCK"),
    (b"CONNECT TRAILER FLATBED", b"ALIGN THE LOWERED HOOK WITH THE PICKUP BAR"),
    (b"RELEASE TRAILER FLATBED", b"RELEASE THE GROUNDED FLATBED"),
)
PUSH_VOLATILE = "pushfq; push rax; push rcx; push rdx; push r8; push r9; push r10; push r11"
POP_VOLATILE = "pop r11; pop r10; pop r9; pop r8; pop rdx; pop rcx; pop rax; popfq"


def _submenu(menu, fallback):
    match = "\n".join(f"cmp byte ptr [{menu}+0x1a],{mode}; je man_equipment"
                      for mode in MAN_SUBMENU)
    return f"{match}\njmp {fallback}\nman_equipment:"


def _action(compare, drawbar_id, menu, *, refresh=False):
    # EAX=1/2 for the drawbar and 3/4 for the flatbed. Zero is stock-only.
    # Refresh the native rope capability only after recognising the exact MAN.
    reset_rope = f"mov r11b,byte ptr [rbp+0x25d8]; mov byte ptr [{menu}+0x16],r11b" if refresh else ""
    return f"""
        cmp byte ptr [{menu}+0x14],1
        jne no_action
        {_submenu(menu, "no_action")}
        mov rax,qword ptr [rbp+0x27f0]
        test rax,rax
        jz no_action
        cmp byte ptr [rax+0x100c],0
        jne no_action
        mov rdx,qword ptr [rax+0x3170]
        cmp rdx,qword ptr [rax+0x2e50]
        jae no_action
        imul r10,rdx,0x620
        add r10,qword ptr [rax+0x2e48]
        cmp byte ptr [r10+0x616],{NATIVE_MAN}
        jne no_action
        bt qword ptr [r10],63
        jc no_action
        cmp byte ptr [r10+0x604],0
        jne no_action
        cmp qword ptr [r10+0x10],{len(MAN_ID)}
        jne no_action
        mov r11,qword ptr [r10+8]
        test r11,r11
        jz no_action
        {compare("r11", MAN_ID, "no_action")}
        {reset_rope}
        cmp byte ptr [r10+0x607],1
        jne no_action
        mov r11d,dword ptr [r10+0x5b4]
        and r11d,0x7fffffff
        cmp r11d,0x3d75c28f
        jae no_action
        mov r8,qword ptr [rax+0x29f8]
        mov r9,qword ptr [rax+0x29f0]
    find_drawbar:
        test r8,r8
        jz no_action
        cmp byte ptr [r9+0x230],{NATIVE_PLATFORM}
        jne next_drawbar
        cmp qword ptr [r9+0x50],{len(drawbar_id)}
        jne next_drawbar
        mov r11,qword ptr [r9+0x48]
        test r11,r11
        jz next_drawbar
        {compare("r11", drawbar_id, "next_drawbar")}
        lea r11,[rip+selection]
        cmp byte ptr [r11+{TARGET}],1
        je trailer_controls
        lea r11,[rip+man_power]
        cmp byte ptr [r11],0
        jne no_action
        test dword ptr [r9+0x1e4],0x7fffffff
        jnz no_action
        cmp qword ptr [r9],0
        je hitch_drawbar
        cmp qword ptr [r9],1
        jne no_action
        cmp qword ptr [r9+8],rdx
        jne no_action
        mov eax,2
        jmp action_ready
    hitch_drawbar:
        mov eax,1
        jmp action_ready
    trailer_controls:
        cmp qword ptr [r9],1
        jne no_action
        cmp qword ptr [r9+8],rdx
        jne no_action
        cmp byte ptr [r9+0x232],2
        jne no_action
        cmp dword ptr [r9+0x1e4],0x3f800000
        jne no_action
        mov r8,qword ptr [r9+0x80]
        mov r10,qword ptr [r9+0x78]
    find_flatbed:
        test r8,r8
        jz connect_flatbed
        cmp byte ptr [r10+0x40],2
        jne next_flatbed
        cmp qword ptr [r10+0x10],{len(MAN_FLATBED)}
        jne next_flatbed
        mov r11,qword ptr [r10+8]
        test r11,r11
        jz next_flatbed
        {compare("r11", MAN_FLATBED, "next_flatbed")}
        mov eax,4
        jmp action_ready
    next_flatbed:
        add r10,0x48
        dec r8
        jmp find_flatbed
    connect_flatbed:
        mov eax,3
        jmp action_ready
    next_drawbar:
        add r9,0x238
        dec r8
        jmp find_drawbar
    no_action:
        xor eax,eax
    action_ready:
    """


def patch_drag_equipment(jump, stub, compare, *, drawbar_id, control_state, body_pending):
    """Reuse the MAN's unused native rope sector without replacing any PTO sector."""
    # The regular publisher consumes this one-frame request and uses the same
    # validation as F6. The adjacent byte only selects the radial caption.
    caption_mode = body_pending + 1
    scope = {"selection": control_state, "man_power": PTO_POWERED}
    for site, original, menu, replay in OPEN_SITES:
        branch = stub(f"""
            {PUSH_VOLATILE}
            {_action(compare, drawbar_id, menu, refresh=True)}
            lea r11,[rip+caption]
            mov byte ptr [r11],al
            test eax,eax
            jz use_stock_capability
            {"mov r8,qword ptr [rsp+0x18]" if menu == "r8" else ""}
            mov byte ptr [{menu}+0x16],1
        use_stock_capability:
            {POP_VOLATILE}
            {replay}
            jmp {site + len(original)}
        """, {**scope, "caption": caption_mode}, site, extra_stack=(12, 64))
        jump(site, original, branch)

    for site, original, menu, register, index, stock_caption, stock_size in (
        (TITLE_SITE, bytes.fromhex("41be0c000000488d0583ea4b06"), "r10",
         "r14d", 0, 0x14A101CBD, 12),
        (HELP_SITE, bytes.fromhex("b90b000000488d0517eb4b06"), "rax",
         "ecx", 1, 0x14A101D6F, 11),
    ):
        cases, literals = [], []
        for mode, captions in enumerate(CAPTIONS, start=1):
            label = captions[index]
            cases.append(f"""
                cmp byte ptr [r11],{mode}
                jne check_{mode + 1}
                mov {register},{len(label)}
                lea rax,[rip+text_{mode}]
                jmp caption_ready
            check_{mode + 1}:
            """)
            literals.append(f"text_{mode}: .byte " + ",".join(map(str, label)))
        branch = stub(f"""
            pushfq
            push r11
            cmp byte ptr [{menu}+0x16],1
            jne stock_caption
            {_submenu(menu, "stock_caption")}
            lea r11,[rip+caption]
            {chr(10).join(cases)}
        stock_caption:
            mov {register},{stock_size}
            lea rax,[rip+native_caption]
        caption_ready:
            pop r11
            popfq
            jmp {site + len(original)}
        {chr(10).join(literals)}
        """, {"caption": caption_mode, "native_caption": stock_caption}, site, extra_stack=(3, 16))
        jump(site, original, branch)

    branch = stub(f"""
        cmp byte ptr [rcx+0x17],1
        jne {NATIVE_NEXT_ACTION}
        cmp byte ptr [rcx+0x16],0
        je {NATIVE_NEXT_ACTION}
        {PUSH_VOLATILE}
        {_action(compare, drawbar_id, "rcx")}
        lea r11,[rip+caption]
        cmp byte ptr [r11],0
        je stock_rope
        cmp al,byte ptr [r11]
        jne dismiss
        cmp eax,2
        jbe queue_drawbar
        lea r11,[rip+pending]
        mov byte ptr [r11],1
    dismiss:
        {POP_VOLATILE}
        mov byte ptr [rcx+0x1a],2
        jmp {NATIVE_DISMISS}
    queue_drawbar:
        {POP_VOLATILE}
        mov byte ptr [rcx+0x1a],2
        mov rdi,rcx
        mov rcx,rsi
        mov edx,{NATIVE_DRAWBAR_ACTION}
        jmp {NATIVE_QUEUE}
    stock_rope:
        {POP_VOLATILE}
        jmp {DISPATCH_SITE + len(DISPATCH_ORIGINAL)}
    """, {**scope, "caption": caption_mode, "pending": body_pending}, DISPATCH_SITE,
       extra_stack=(32, 64))
    jump(DISPATCH_SITE, DISPATCH_ORIGINAL, branch)


def patch_rigid_hitch_request(jump, stub, compare, *, drawbar_id, rigid_hitch):
    """Retain the rigid Equipment action's origin through the native action set."""
    reset = bytes.fromhex("4c8d1d1f4fdefc")
    branch = stub(f"""
        lea r11,[rip+request]
        mov byte ptr [r11],0
        lea r11,[rip+pending]
        jmp {RIGID_REQUEST_RESET + len(reset)}
    """, {"request": rigid_hitch, "pending": NATIVE_HITCH_PENDING}, RIGID_REQUEST_RESET)
    jump(RIGID_REQUEST_RESET, reset, branch)

    # The stock private input publisher treats the first owned trailer as the
    # rigid body. Let it keep scanning if that row is our towed drawbar.
    scan = bytes.fromhex("41833a017516")
    branch = stub(f"""
        cmp byte ptr [r10+0x230],{NATIVE_PLATFORM}
        jne standard_body
        cmp qword ptr [r10+0x50],{len(drawbar_id)}
        jne standard_body
        mov r9,qword ptr [r10+0x48]
        test r9,r9
        jz standard_body
        {compare("r9", drawbar_id, "standard_body")}
        jmp 0x14fb0ed26
    standard_body:
        cmp dword ptr [r10],1
        jne 0x14fb0ec78
        jmp {RIGID_REQUEST_BODY_SCAN + len(scan)}
    """, {}, RIGID_REQUEST_BODY_SCAN)
    jump(RIGID_REQUEST_BODY_SCAN, scan, branch)

    # This call site is entered only after the private publisher has verified
    # its active MAN and decoded the body-specific radial pending action.
    queue = bytes.fromhex("498d8f981000008b54245c")
    branch = stub(f"""
        lea rcx,[r15+0x1098]
        mov edx,dword ptr [rsp+0x5c]
        cmp edx,{NATIVE_DRAWBAR_ACTION}
        jne queue_stock
        lea r11,[rip+request]
        mov byte ptr [r11],1
    queue_stock:
        jmp {RIGID_REQUEST_QUEUE + len(queue)}
    """, {"request": rigid_hitch}, RIGID_REQUEST_QUEUE)
    jump(RIGID_REQUEST_QUEUE, queue, branch)
