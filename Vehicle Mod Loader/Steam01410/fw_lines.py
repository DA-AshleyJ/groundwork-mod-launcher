"""Fellward hose render pass."""
import json
from struct import pack, unpack, unpack_from
from crane_panel_runtime_01410 import BASE
DLL="ec530_levelling.dll"
BIND_VISUALS_EXPORT=b"FwBind"
RENDER_VISUALS_EXPORT=b"FwLines"
import fw30x
# Use the following instructions so the drill crane can hook the same
# stages independently, in either installation order.
BIND_SITE = 0x3C07D8E
BIND_STOCK = "83f9147418"
FRAME_SITE = 0x3F71793
FRAME_STOCK = "4d85ed0f84c4320000"
RENDER_SITE = 0x3F749E6
RENDER_STOCK = "41898424c0060000"


def install_render(machine, jump, append, imports, *, cache_bind, cache_render, cache_drive, cache_audio, match_numbered):
    """Register named entities at model setup and apply the pose before propagation."""
    from ec950_rig_01410 import MODELS, marker_check
    # Both markers refer to the same shared controller. FwBind selects the
    # corresponding hose/piston data from each model's own Name tree.
    markers = []
    for i, key in enumerate(fw30x.enabled()):
        markers.append(marker_check(MODELS[key][1], f"next_{i}"))
        markers.append(f"jmp bind_fellward\nnext_{i}:")
    markers.append("jmp resume")
    dll = append(DLL.encode("utf-16le") + b"\0\0", 2)
    bind_export = append(BIND_VISUALS_EXPORT + b"\0", 1)
    render_export = append(RENDER_VISUALS_EXPORT + b"\0", 1)

    # The stock setup has just collected the Name tree for this machine. A
    # stock EX-76's tree never has the package marker. The DLL additionally
    # requires the fittings and all authored hose segments.
    bind = machine(f"""
        sub rsp,0x40
        cmp dword ptr [rbp+0x43c],25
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
        {chr(10).join(markers)}
    bind_fellward:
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
        lea r10,[rip+drive_slot]
        mov [r10],rax
    resume:
        add rsp,0x40
        mov ecx,[rbp+0x43c]
        cmp ecx,25
        jne native
        mov [rbp+0x418],rbx
        mov r9,[rbp+0x3d0]
        mov r15,[rbp+0x3c8]
        jmp {BASE+0x3c099c4:#x}
    native:
        cmp ecx,20
        je {BASE+0x3c07dab:#x}
        jmp {BASE + BIND_SITE + len(bytes.fromhex(BIND_STOCK)):#x}
    """, {
        "drive_slot":cache_drive, "bind_slot": cache_bind, "render_slot": cache_render,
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
        test r13,r13
        jz {BASE+0x3f74a60:#x}
        jmp {BASE + FRAME_SITE + len(bytes.fromhex(FRAME_STOCK)):#x}
    """, {}, FRAME_SITE)
    jump(FRAME_SITE, FRAME_STOCK, frame)

    # The shared return joins after all the stock Transform writes. Its
    # Transform component ID comes from the stock mast QueryState fetch.
    sound_slot = "lea r10,[rip+audio_slot]\nmov [rsp+0x20],r10" if cache_audio else "mov qword ptr [rsp+0x20],0"
    sound_refs = {"audio_slot":cache_audio} if cache_audio else {}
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
        {sound_slot}
        call rax
    resume:
        add rsp,0x30
        mov eax,[rbp+0x18c]
        mov [r12+0x6c0],eax
        jmp {BASE + RENDER_SITE + len(bytes.fromhex(RENDER_STOCK)):#x}
    """, {"render_slot": cache_render, **sound_refs},
        RENDER_SITE, extra_stack=(4, 0x30))
    jump(RENDER_SITE, RENDER_STOCK, render)

def install(base, thunk, patch, rel, embed, imports, stock_unwind, read, flex_cache, match_numbered, *,
            ewr=False, ewr_cache_real=None):
    sites = {}
    # Include the EX-76 in the additional named transform collection.
    patch(0x3c07d1b,bytes.fromhex('83f914'),bytes.fromhex('83f919'))
    mask = 0x121000 | (1 << 25) | int(bool(ewr))
    patch(0x3c07d24, bytes.fromhex("b800101200"), b"\xb8" + pack("<I", mask))
    def machine(code,refs,frame,*,extra_stack=None):
        if not extra_stack:
            return thunk(code,hook_inside=frame,refs=refs)
        parent=next(x for x in stock_unwind if x[0]<=frame<x[1])
        prologue,allocation=extra_stack
        uw=bytes((0x21,prologue,2,read(parent[2]+3,1)[0],prologue,1))
        return thunk(code,unwind=uw+pack("<HIII",allocation//8,*parent),refs=refs)
    def jump(site,expected,dest):
        sites[f"fw-flex-{site:x}"] = dest
        original=bytes.fromhex(expected)
        patch(site,original,rel(b"\xe9",site,dest).ljust(len(original),b"\x90"))
    dll_imports = {k:v-base for k,v in imports.items()}
    # One patch per shared instruction. W14 handles kind 0 then passes
    # other models to the EX-76 branch. Both animate on every frame.
    exits = {}
    def chain(site, expected, dest):
        if ewr and site in (BIND_SITE, RENDER_SITE):
            exits[site] = dest
        else:
            jump(site, expected, dest)
    install_render(machine, chain, embed, dll_imports,
                   cache_bind=flex_cache, cache_render=flex_cache+8,
                   cache_drive=flex_cache+16, cache_audio=flex_cache+24,
                   match_numbered=match_numbered)
    if ewr:
        from ewr_wheels import install_render as install_wheels
        install_wheels(machine, jump, embed, dll_imports,
                       cache_bind=ewr_cache_real, cache_render=ewr_cache_real+8,
                       cache_drive=ewr_cache_real+16, cache_audio=ewr_cache_real+24,
                       bind_next=exits[BIND_SITE], render_next=exits[RENDER_SITE],
                       match_numbered=match_numbered)
    return sites


def install_exhaust(base, thunk, patch, rel, rigs, *, jd50g=False, match_numbered=None):
    from ec950_rig_01410 import float_store, hook, machine_routes
    exhaust = {fw30x.LARGE: (-.848, 3.439, -1.823), fw30x.ID: (-.67, 3.151823, -1.988653)}
    routes={}
    def deere(record, name, offset=None):
        if not jd50g:
            return ""
        from Steam01410.jd50g_fit import EXHAUST
        select = match_numbered(record, 8, 0x10, b"runtime-spawn-", b"-johndeere50g",
                                name + "_digits", "stock_" + name)
        update = "mov r12d,2" if offset is None else "\n".join(
            float_store(offset+4*i, v) for i, v in enumerate(EXHAUST))
        return f"""
            cmp byte ptr [{record}+0x616],13
            jne fellward_{name}
            {select}
            {update}
            jmp stock_{name}
        fellward_{name}:
        """

    # Both particle paths consume a copy of the primary exhaust descriptor.
    # Retain the upper-body pivot transform, direction and heat.
    for site, record, offset, opcode, replay in (
        (0x3F4B32A, "r13", 0x3B0, "488b85c0030000", "mov rax,[rbp+0x3c0]"),
        (0x3F4CA37, "r15", 0x1C0, "0f1085c0010000", "movups xmm0,[rbp+0x1c0]"),
    ):
        def pipe(key, rig):
            return "\n".join(float_store(offset+4*i, v) for i, v in enumerate(exhaust[key]))
        routes[f"fellward-exhaust-{site:x}"] = hook(thunk, patch, rel, site, bytes.fromhex(opcode), f"""
            {deere(record, "pipe", offset)}
            cmp byte ptr [{record}+0x616],25
            jne stock_pipe
            {machine_routes(record, rigs, pipe, fallback="stock_pipe")}
        stock_pipe:
            {replay}
            jmp {base + site + 7:#x}
        """)
    # Native level 2 emits 12 to 55 particles/s versus the EX-20C's 60 to
    # 280 at level 5. Preserve a disabled or already lower smoke setting.
    routes["fellward-smoke"] = hook(thunk, patch, rel, 0x3F4CDB7, bytes.fromhex("440fb6a5ee030000"), f"""
        movzx r12d,byte ptr [rbp+0x3ee]
        cmp r12d,2
        jbe stock_smoke
        {deere("r15", "smoke")}
        cmp byte ptr [r15+0x616],25
        jne stock_smoke
        {machine_routes("r15", rigs, lambda k, r: "mov r12d,2", fallback="stock_smoke")}
    stock_smoke:
        jmp {base + 0x3F4CDBF:#x}
    """)
    return routes
