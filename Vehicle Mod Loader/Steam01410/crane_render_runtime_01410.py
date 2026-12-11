"""Drive the authored Liebherr child transforms in the stock drill render system."""

from struct import unpack

from crane_panel_runtime_01410 import BASE, BIND_VISUALS_EXPORT, DLL, RENDER_VISUALS_EXPORT
from crane_rig_01410 import MARKER
from crane_rigging_runtime_01410 import STOCK_CARRIER_POSE

BIND_SITE = 0x3C07D88
BIND_STOCK = "8b8d3c040000"
FRAME_SITE = 0x3F7178C
FRAME_STOCK = "4c8bab90220000"
RENDER_SITE = 0x3F749E0
RENDER_STOCK = "8b858c010000"


def install_render(machine, jump, append, imports, *, cache_bind, cache_render):
    """Register named entities at model setup and apply the pose before propagation."""
    first, second = unpack("<QQ", MARKER.encode("ascii"))
    dll = append(DLL.encode("utf-16le") + b"\0\0", 2)
    bind_export = append(BIND_VISUALS_EXPORT + b"\0", 1)
    render_export = append(RENDER_VISUALS_EXPORT + b"\0", 1)

    # The stock setup has just collected the Name tree for this machine. A
    # stock drill's tree never has the package marker. The DLL additionally
    # requires the neutral visual root and every authored hydraulic part.
    bind = machine(f"""
        sub rsp,0x40
        cmp dword ptr [rbp+0x43c],20
        jne resume
        mov r10,[rbp+0x3e0]
        mov r11,[rbp+0x3e8]
        cmp r11,8
        ja resume
    marker_leaf:
        test r10,r10
        jz resume
        test r11,r11
        jz marker_check
        mov r10,[r10+0x170]
        dec r11
        jmp marker_leaf
    marker_check:
        cmp word ptr [r10+0x16a],0
        je resume
        cmp qword ptr [r10+0x18],16
        jne resume
        mov r10,[r10+0x10]
        test r10,r10
        jz resume
        mov r11,{first:#x}
        cmp [r10],r11
        jne resume
        mov r11,{second:#x}
        cmp [r10+8],r11
        jne resume

        lea r10,[rip+bind_slot]
        mov [rsp+0x20],r10
        lea r11,[rip+render_slot]
        mov [rsp+0x28],r11
        mov rax,[r10]
        test rax,rax
        jz resolve
        cmp qword ptr [r11],0
        jne register_model
    resolve:
        lea rcx,[rip+library_name]
        xor edx,edx
        mov r8d,0xa00
        lea rax,[rip+load_library]
        call qword ptr [rax]
        test rax,rax
        jz resume
        mov [rsp+0x30],rax
        lea rax,[rip+lookup]
        mov [rsp+0x38],rax
        mov r11,[rsp+0x28]
        cmp qword ptr [r11],0
        jne resolve_bind
        mov rcx,[rsp+0x30]
        lea rdx,[rip+render_name]
        call qword ptr [rax]
        mov r11,[rsp+0x28]
        mov [r11],rax
    resolve_bind:
        mov r10,[rsp+0x20]
        mov rax,[r10]
        test rax,rax
        jnz register_model
        mov rcx,[rsp+0x30]
        lea rdx,[rip+bind_name]
        mov rax,[rsp+0x38]
        call qword ptr [rax]
        mov r10,[rsp+0x20]
        mov [r10],rax
        test rax,rax
        jz resume
    register_model:
        mov rcx,[rbp+0x420]
        mov rdx,[rbp+0x3f8]
        mov rdx,[rdx]
        mov r8,[rbp+0x3e0]
        mov r9,[rbp+0x3e8]
        call rax
    resume:
        add rsp,0x40
        mov ecx,[rbp+0x43c]
        jmp {BASE + BIND_SITE + len(bytes.fromhex(BIND_STOCK)):#x}
    """, {
        "bind_slot": cache_bind, "render_slot": cache_render,
        "library_name": dll, "bind_name": bind_export, "render_name": render_export,
        "load_library": imports[b"LoadLibraryExW"], "lookup": imports[b"GetProcAddress"],
    }, BIND_SITE, extra_stack=(4, 0x40))
    jump(BIND_SITE, BIND_STOCK, bind)

    # Native stores the world pointers only on its nonempty drill path. Save
    # both into its existing locals on the common path so the render return
    # hook can also run safely on a frame with no native drill poses.
    frame = machine(f"""
        mov [rbp+0x168],rdi
        mov [rbp+8],rbx
        mov r13,[rbx+0x2290]
        jmp {BASE + FRAME_SITE + len(bytes.fromhex(FRAME_STOCK)):#x}
    """, {}, FRAME_SITE)
    jump(FRAME_SITE, FRAME_STOCK, frame)

    # The shared return joins after all the stock Transform writes. Its
    # Transform component ID comes from the stock mast QueryState fetch.
    # The existing carrier pose routine also serves the visible lift saddle.
    render = machine(f"""
        sub rsp,0x30
        lea rax,[rip+render_slot]
        mov rax,[rax]
        test rax,rax
        jz resume
        mov rcx,[rbp+0x168]
        mov rdx,[rbp+8]
        mov r8,[r12+0x1f8]
        mov r9d,[rbp+0x18c]
        lea r10,[rip+carrier_pose]
        mov [rsp+0x20],r10
        call rax
    resume:
        add rsp,0x30
        mov eax,[rbp+0x18c]
        jmp {BASE + RENDER_SITE + len(bytes.fromhex(RENDER_STOCK)):#x}
    """, {"render_slot": cache_render, "carrier_pose": STOCK_CARRIER_POSE},
        RENDER_SITE, extra_stack=(4, 0x30))
    jump(RENDER_SITE, RENDER_STOCK, render)
