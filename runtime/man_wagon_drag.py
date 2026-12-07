"""Keep the MAN's native tow operation separate from its hooklift body.

The drawbar uses Groundwork's ordinary platform-trailer solver. A build
must register its own drawbar instance and its visual/physical calibration
before enabling this route.
"""

MAN_ID = b"hooklift-probe-truck"
DRAWBAR_ID = b"man-hooklift-drag-0"
NATIVE_MAN = 9
NATIVE_PLATFORM = 1
PTO_POWERED = 0x14C8F3B10
MAN_FLATBED = b"runtime-low-loader-1"
SOCKET_HEIGHT_M = 0.69
SOCKET_FORWARD_M = -4.74


def patch_man_drawbar_socket(jump, stub_with_refs, compare):
    """Feed the chassis socket to native coupling, guidance and simulation."""
    site = 0x14789E011
    original = bytes.fromhex(
        "f20f1005e7a79403440f2805efa79403f30f103df7a79403f30f102d3f439403")
    code = stub_with_refs(f"""
        cmp bl, {NATIVE_PLATFORM}
        jne stock
        cmp byte ptr [rdi + 0x616], {NATIVE_MAN}
        jne stock
        cmp qword ptr [rdi + 0x10], {len(MAN_ID)}
        jne stock
        mov r11, qword ptr [rdi + 8]
        test r11, r11
        jz stock
        {compare("r11", MAN_ID, "stock")}
        lea r11, [rip + socket_constants]
        movsd xmm0, qword ptr [r11]
        movups xmm8, xmmword ptr [r11]
        movss xmm7, dword ptr [r11]
        movss xmm5, dword ptr [r11 + 4]
        jmp {site + len(original)}
    stock:
        lea r11, [rip + original_constants]
        movsd xmm0, qword ptr [r11]
        movaps xmm8, xmmword ptr [r11 + 0x10]
        movss xmm7, dword ptr [r11 + 0x20]
        movss xmm5, dword ptr [r11 + 4]
        jmp {site + len(original)}
    socket_constants:
        .float {SOCKET_HEIGHT_M}, {SOCKET_FORWARD_M}, {SOCKET_FORWARD_M}, 0.0
    """, {"original_constants": 0x14B1E8800}, site)
    jump(site, original, code)


def patch_man_wagon_drag(jump, stub_with_refs, compare, *, drawbar_id=DRAWBAR_ID, require_stowed=False,
                         rigid_hitch=None):
    # The seed's MAN gate requires the hooklift arm to be in pickup position.
    # Resolve the drive-mode tow command before it reaches that gate. RCX is
    # the trailer-vector descriptor, RBX the fleet base, R8 the machine offset
    # and R15 its index. Attach/release still takes the native parking and
    # speed checks and mutates only the selected drawbar trailer.
    site = 0x147897E38
    previous_gate = 0x14FB1127C
    original = bytes.fromhex("e93f9427089090909090909090909090")
    references = {"powered": PTO_POWERED}
    if rigid_hitch is not None:
        references["rigid_request"] = rigid_hitch
    rigid_request = """
        lea r11,[rip+rigid_request]
        cmp byte ptr [r11],1
        je native
    """ if rigid_hitch is not None else ""
    transport_check = """
        test dword ptr [r10+0x1e4],0x7fffffff
        jz stowed
        mov edx,9
        mov al,1
        jmp 0x14789875e
    stowed:
    """ if require_stowed else ""
    code = stub_with_refs(f"""
        cmp r12d, {NATIVE_MAN}
        jne native
        bt qword ptr [rbx + r8], 63
        jc native
        cmp qword ptr [rbx + r8 + 0x10], {len(MAN_ID)}
        jne native
        mov r11, qword ptr [rbx + r8 + 8]
        test r11, r11
        jz native
        {compare("r11", MAN_ID, "native")}
        lea r11, [rip + powered]
        cmp byte ptr [r11], 0
        jne native
        {rigid_request}
        mov r9, qword ptr [rcx + 0x10]
        mov r10, qword ptr [rcx + 8]
    search_drag:
        test r9, r9
        jz native
        cmp byte ptr [r10 + 0x230], {NATIVE_PLATFORM}
        jne next_drag
        cmp qword ptr [r10 + 0x50], {len(drawbar_id)}
        jne next_drag
        mov r11, qword ptr [r10 + 0x48]
        test r11, r11
        jz next_drag
        {compare("r11", drawbar_id, "next_drag")}
        {transport_check}
        add rbx, r8
        mov rdi, r10
        mov edx, 1
        jmp 0x147897e53
    next_drag:
        add r10, 0x238
        dec r9
        jmp search_drag
    native:
        jmp {previous_gate}
    """, references, site)
    jump(site, original, code)

    # In PTO mode skip the drag both in the already-owned search and in
    # unowned candidate selection. Restore the original flags and branches
    # on all ordinary native paths.
    match_man = f"""
        cmp byte ptr [rbx + 0x616], {NATIVE_MAN}
        jne native
        cmp qword ptr [rbx + 0x10], {len(MAN_ID)}
        jne native
        mov r11, qword ptr [rbx + 8]
        test r11, r11
        jz native
        {compare("r11", MAN_ID, "native")}
    """
    rigid_hitch_selection = """
        jne skip_drag
        lea r11,[rip+rigid_request]
        cmp byte ptr [r11],1
        jne native
    skip_drag:
    """ if rigid_hitch is not None else "je native"
    match_active_drag = f"""
        cmp qword ptr [r10 + 0x50], {len(drawbar_id)}
        jne native
        mov r11, qword ptr [r10 + 0x48]
        test r11, r11
        jz native
        {compare("r11", drawbar_id, "native")}
        lea r11, [rip + powered]
        cmp byte ptr [r11], 0
        {rigid_hitch_selection}
    """
    site = 0x147897E7C
    original = bytes.fromhex("833c0f0175ee")
    code = stub_with_refs(f"""
        lea r10, [rdi + rcx]
        {match_man}
        {match_active_drag}
        jmp 0x147897e70
    native:
        cmp dword ptr [rdi + rcx], 1
        jne 0x147897e70
        jmp {site + len(original)}
    """, references, site)
    jump(site, original, code)
    site = 0x147898090
    original = bytes.fromhex("80bd32020000000f8553ffffff")
    code = stub_with_refs(f"""
        mov rbx, qword ptr [rsp + 0x80]
        mov r10, rbp
        {match_man}
        {match_active_drag}
        jmp 0x147897ff0
    native:
        cmp byte ptr [rbp + 0x232], 0
        jne 0x147897ff0
        jmp {site + len(original)}
    """, references, site)
    jump(site, original, code)


def patch_man_drag_flatbed_transport(jump, stub_with_refs, compare, *, drawbar_id=DRAWBAR_ID,
                                     qa_drive_test=None):
    """Keep the loading ramp stowed while the drag has secured the flatbed."""
    # This is inside the seed's input publisher after volatile registers have
    # been saved. It normally sends every unowned flatbed to loading mode.
    site = 0x14FB0EA87
    original = bytes.fromhex("488b85200d0000")
    qa_code = f"""
        lea r11,[rip + powered]
        cmp byte ptr [r11],0
        jne ordinary_transport
        lea r11,[rip + qa_trace]
        cmp dword ptr [r11+12],2
        jae ordinary_transport
        cmp byte ptr [rax + 0x100c],0
        jne ordinary_transport
        mov rdx,qword ptr [rax + 0x3170]
        cmp rdx,qword ptr [rax + 0x2e50]
        jae ordinary_transport
        imul r8,rdx,0x620
        add r8,qword ptr [rax + 0x2e48]
        cmp byte ptr [r8+0x616],{NATIVE_MAN}
        jne ordinary_transport
        cmp byte ptr [r8+0x607],1
        jne ordinary_transport
        cmp qword ptr [r8+0x10],{len(MAN_ID)}
        jne ordinary_transport
        mov rcx,qword ptr [r8+8]
        test rcx,rcx
        jz ordinary_transport
        {compare("rcx", MAN_ID, "ordinary_transport")}
        cmp dword ptr [r11+12],0
        jne qa_rehitch
        cmp dword ptr [r10],1
        jne ordinary_transport
        cmp qword ptr [r10+8],rdx
        jne ordinary_transport
        jmp qa_delay
    qa_rehitch:
        cmp dword ptr [r10],0
        jne ordinary_transport
    qa_delay:
        inc dword ptr [r11+8]
        cmp dword ptr [r11+12],0
        jne qa_settled
        cmp dword ptr [r11+8],15
        jb ordinary_transport
        jmp qa_request
    qa_settled:
        cmp dword ptr [r11+8],100
        jb ordinary_transport
    qa_request:
        mov dword ptr [r11+8],0
        inc dword ptr [r11+12]
        lea rcx,[r15+0x1098]
        mov edx,0x36
        call 0x1459cd860
        jmp skip_loading
    ordinary_transport:
    """ if qa_drive_test is not None else ""
    code = stub_with_refs(f"""
        mov rax, qword ptr [rbp + 0xd20]
        mov r10, qword ptr [rax + 0x29f0]
        mov r9, qword ptr [rax + 0x29f8]
    next_trailer:
        test r9, r9
        jz stock
        cmp byte ptr [r10 + 0x230], {NATIVE_PLATFORM}
        jne advance_trailer
        cmp qword ptr [r10 + 0x50], {len(drawbar_id)}
        jne advance_trailer
        mov r8, qword ptr [r10 + 0x48]
        test r8, r8
        jz advance_trailer
        {compare("r8", drawbar_id, "advance_trailer")}
        {qa_code}
        mov rdx, qword ptr [r10 + 0x80]
        mov r11, qword ptr [r10 + 0x78]
    next_equipment:
        test rdx, rdx
        jz stock
        cmp byte ptr [r11 + 0x40], 2
        jne advance_equipment
        cmp qword ptr [r11 + 0x10], {len(MAN_FLATBED)}
        jne advance_equipment
        mov r8, qword ptr [r11 + 8]
        test r8, r8
        jz advance_equipment
        {compare("r8", MAN_FLATBED, "advance_equipment")}
        mov r10, qword ptr [rax + 0x29f0]
        mov r9, qword ptr [rax + 0x29f8]
    next_flatbed:
        test r9, r9
        jz skip_loading
        cmp byte ptr [r10 + 0x230], 0
        jne advance_flatbed
        cmp dword ptr [r10], 0
        jne advance_flatbed
        cmp qword ptr [r10 + 0x50], {len(MAN_FLATBED)}
        jne advance_flatbed
        mov r8, qword ptr [r10 + 0x48]
        test r8, r8
        jz advance_flatbed
        {compare("r8", MAN_FLATBED, "advance_flatbed")}
        mov byte ptr [r10 + 0x232], 0
        mov dword ptr [r10 + 0x1e4], 0
    skip_loading:
        jmp 0x14fb0eb5a
    advance_flatbed:
        add r10, 0x238
        dec r9
        jmp next_flatbed
    advance_equipment:
        add r11, 0x48
        dec rdx
        jmp next_equipment
    advance_trailer:
        add r10, 0x238
        dec r9
        jmp next_trailer
    stock:
        jmp {site + len(original)}
    """, {"qa_trace": qa_drive_test, "powered": PTO_POWERED} if qa_drive_test is not None else {}, site)
    jump(site, original, code)
