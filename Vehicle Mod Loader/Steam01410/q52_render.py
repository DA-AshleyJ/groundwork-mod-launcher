"""Route the Q52 and optional mobile crane through shared stock render passes."""

from crane_panel_runtime_01410 import BASE
from crane_render_runtime_01410 import (
    BIND_SITE, BIND_STOCK, FRAME_SITE, FRAME_STOCK, RENDER_SITE, RENDER_STOCK,
    install_render as install_crane_render,
)

DLL = "ec530_levelling.dll"
BIND_VISUALS_EXPORT = b"Q52BindVisuals"
RENDER_VISUALS_EXPORT = b"Q52RenderVisuals"


def install_render(machine, jump, append, imports, write, *, cache, crane, ewr=False, read=None):
    """Use exactly one native jump at each shared site, regardless of fleet."""
    cache_bind, cache_render, cache_lights = cache, cache + 8, cache + 16
    # Model assembly extends the upper bound to EX-76 (25) for the
    # Fellwards and adds bit zero for the W14. Validate both instructions.
    limit = read(0x3C07D1B, 3) if read else bytes.fromhex("83f914")
    if limit not in (bytes.fromhex("83f914"), bytes.fromhex("83f919")):
        raise ValueError("Unexpected named transform collection limit")
    mask = 0x121000 | int(bool(ewr)) | ((1 << 25) if limit[-1] == 25 else 0)
    write(0x3C07D1B, limit, bytes.fromhex("83f91d"))
    write(0x3C07D24, b"\xb8" + mask.to_bytes(4, "little"),
          b"\xb8" + (mask | (1 << 29)).to_bytes(4, "little"))
    exits = {BIND_SITE: BIND_SITE + len(bytes.fromhex(BIND_STOCK)),
             RENDER_SITE: RENDER_SITE + len(bytes.fromhex(RENDER_STOCK))}
    if crane:
        def chain(site, expected, address):
            if site in exits:
                exits[site] = address
            else:
                jump(site, expected, address)

        install_crane_render(machine, chain, append, imports, cache_bind=cache + 24,
                             cache_render=cache + 32)
    dll = append(DLL.encode("utf-16le") + b"\0\0", 2)
    bind_export = append(BIND_VISUALS_EXPORT + b"\0", 1)
    render_export = append(RENDER_VISUALS_EXPORT + b"\0", 1)

    light_export = append(b"Q52LightSample" + bytes(1), 1)
    bind = machine(f"""
        sub rsp,0x40
        cmp dword ptr [rbp+0x43c],29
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
        mov rcx,[rsp+0x30]
        lea rdx,[rip+sample_name]
        mov rax,[rsp+0x38]
        call qword ptr [rax]
        lea r11,[rip+sample_slot]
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
        cmp ecx,29
        jne native
        mov [rbp+0x418],rbx
        mov r9,[rbp+0x3d0]
        mov r15,[rbp+0x3c8]
        jmp {BASE+0x3c099c4:#x}
    native:
        jmp {BASE + exits[BIND_SITE]:#x}
    """, {
        "sample_name": light_export, "sample_slot": cache_lights, "bind_slot": cache_bind, "render_slot": cache_render,
        "library_name": dll, "bind_name": bind_export, "render_name": render_export,
        "load_library": imports[b"LoadLibraryExW"], "lookup": imports[b"GetProcAddress"],
    }, BIND_SITE, extra_stack=(4, 0x40))
    jump(BIND_SITE, BIND_STOCK, bind)

    if not crane:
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
        mov qword ptr [rsp+0x20],0
        call rax
    resume:
        add rsp,0x30
        mov eax,[rbp+0x18c]
        jmp {BASE + exits[RENDER_SITE]:#x}
    """, {"render_slot": cache_render},
        RENDER_SITE, extra_stack=(4, 0x30))
    jump(RENDER_SITE, RENDER_STOCK, render)

    sample = machine(f"""
        sub rsp,0x20
        lea rax,[rip+sample_slot]
        mov rax,[rax]
        test rax,rax
        jz sample_done
        mov rcx,[rbp+0x730]
        mov rdx,[rcx+0x2e58]
        mov rcx,[rcx+0x2e50]
        mov r8,[rbp+0x320]
        call rax
    sample_done:
        add rsp,0x20
        mov r10,[rbp+0x9a8]
        jmp {BASE+0x47670d4:#x}
    """, {"sample_slot":cache_lights}, 0x47670cd, extra_stack=(4,0x20))
    jump(0x47670cd,"4c8b95a8090000",sample)
