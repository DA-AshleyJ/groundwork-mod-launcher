"""EWR130E steering, travel and wheel poses for the EWR dealer vehicle."""
import json
from struct import pack, unpack, unpack_from
from crane_panel_runtime_01410 import BASE
DLL="RailDriver.dll"
BIND_VISUALS_EXPORT=b"RailBind"
RENDER_VISUALS_EXPORT=b"RailRender"
MARKER="!GWS_BD_CLASS66_"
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
    first, second = unpack("<QQ", MARKER.encode("ascii"))
    dll = append(DLL.encode("utf-16le") + b"\0\0", 2)
    bind_export = append(BIND_VISUALS_EXPORT + b"\0", 1)
    render_export = append(RENDER_VISUALS_EXPORT + b"\0", 1)

    # The stock setup has just collected the Name tree for this machine. A
    # stock EX-25's tree never has the package marker. The DLL additionally
    # requires the neutral visual root and all six wheel parts.
    bind = machine(f"""
        sub rsp,0x40
        cmp dword ptr [rbp+0x43c],0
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
        lea r10,[rip+drive_slot]
        mov [r10],rax
    resume:
        add rsp,0x40
        mov ecx,[rbp+0x43c]
        test ecx,ecx
        jnz native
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

    # The EWR uses the normal game travel inputs and world bounds. Replace
    # the differential turn with rear-axle kinematics before wheel integration.
    site=0x74685b6
    guard = match_numbered("r13", 8, 0x10, b"runtime-spawn-", b"-class66",
                           "ewr_digits", "stock_travel")
    drive=machine(f"""
        sub rsp,0x30
        test al,al
        jnz original
        mov [rsp+0x18],rax
        mov [rsp+0x20],r10
        mov [rsp+0x28],r11
        {guard}
        lea r10,[rip+drive_slot]
        mov r10,[r10]
        test r10,r10
        jz stock_travel
        movaps xmm2,xmm0
        movaps xmm1,xmm9
        movaps xmm3,xmm15
        movss xmm0,[rbp+0x7c20]
        movss [rsp+0x20],xmm0
        mov rcx,r13
        call r10
        add rsp,0x30
        mov eax,0x3f02b021
        movd xmm0,eax
        jmp {BASE+0x746d908:#x}
    stock_travel:
        mov rax,[rsp+0x18]
        mov r10,[rsp+0x20]
        mov r11,[rsp+0x28]
    original:
        add rsp,0x30
        cmp al,5
        jne {BASE+0x746d1ff:#x}
        jmp {BASE+0x74685be:#x}
    """,{"drive_slot":cache_drive},site,extra_stack=(4,0x30))
    jump(site,"3c050f85414c0000",drive)


def validate(vehicle):
    """Reject an unrelated model before enabling the EWR dealer offer."""
    size, = unpack_from("<I", vehicle.model, 12)
    names = {node.get("name") for node in json.loads(vehicle.model[20:20 + size])["nodes"]}
    required = {MARKER, "EWR_FL", "EWR_FR", "EWR_RL", "EWR_RR", "EWR_SteerL", "EWR_SteerR"}
    if vehicle.runtime != "stock-ex-25" or not vehicle.thumbnail or not required <= names:
        raise ValueError("The EWR130E requires its fitted EX-25 wheel model")
    if not vehicle.audio.get("Bucket_empty_travel.wav"):
        raise ValueError("The EWR130E requires its tyre recording")


def fixture_records():
    """Authored offsets from each native lamp mount, in metres."""
    from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD
    from volvo_lights_01410 import STOCK_MOUNTS

    lamps = (
        (1, "Headlight", b"Upper", (.406, 1.81, 1.255), 18., -15., 25000., 64., 90.),
        (2, "Headlight", b"Upper", (1.117, 1.81, 1.255), 18., 15., 25000., 60., 90.),
        (3, "Headlight", b"Boom", (-.337, .425, 3.649), 37., -13., 8000., 67., 50.),
        (4, "Headlight", b"Upper", (1.22, 1.844, -.535), 30., -180., 15000., 60., 100.),
        (8, "WorkLight", b"Upper", (-1.273, 1.16, -.111), 35., -90., 10000., 25., 110.),
        (9, "WorkLight", b"Upper", (1.234, 1.826, 1.248), 35., 90., 10000., 25., 110.),
        (7, "Headlight", b"Boom", (.333, .425, 3.649), 36., 13., 8000., 67., 50.),
        (10, "Headlight", b"Upper", (-.91, 1.016, -1.68), 30., -180., 15000., 60., 100.),
    )
    return b"".join(
        LAMP_RECORD.pack(identity, *point, pitch, yaw, 0., intensity, reach, beam,
                         STOCK_MOUNTS.index(mount), LAMP_KINDS[kind], 0, True)
        for identity, kind, mount, point, pitch, yaw, intensity, reach, beam in lamps
    )


def install(base, thunk, patch, rel, embed, imports, stock_unwind, read, ewr_cache, match_numbered):
    sites = {}
    # Include the EX-25 in the additional named transform collection.
    patch(0x3c07d24,bytes.fromhex("b800101200"),bytes.fromhex("b801101200"))
    def machine(code,refs,frame,*,extra_stack=None):
        if not extra_stack:
            return thunk(code,hook_inside=frame,refs=refs)
        parent=next(x for x in stock_unwind if x[0]<=frame<x[1])
        prologue,allocation=extra_stack
        uw=bytes((0x21,prologue,2,read(parent[2]+3,1)[0],prologue,1))
        return thunk(code,unwind=uw+pack("<HIII",allocation//8,*parent),refs=refs)
    def jump(site,expected,dest):
        sites[f"ewr-{site:x}"] = dest
        original=bytes.fromhex(expected)
        patch(site,original,rel(b"\xe9",site,dest).ljust(len(original),b"\x90"))
    install_render(machine,jump,embed,{k:v-base for k,v in imports.items()},
                   cache_bind=ewr_cache,cache_render=ewr_cache+8,cache_drive=ewr_cache+16,cache_audio=ewr_cache+24,
                   match_numbered=match_numbered)
    from Steam01410.interaction_names_01410 import install as install_names
    title = b"Beckdale Rail BDR 64018"
    identity = "cmp byte ptr [r8+0x616],0\njne stock\n"
    identity += match_numbered("r8", 8, 0x10, b"runtime-spawn-", b"-class66", "rail_digit", "stock")
    identity += "\nxor eax,eax\njmp matched\n"
    from Steam01410.transport_names_01410 import install as install_transport
    titles = {0: (embed(title, 1), len(title))}
    install_names(machine, jump, identity, titles)
    install_transport(machine, jump, identity, titles, "jmp stock", {})
    from dual_cab import install_operator_cab
    install_operator_cab(machine,jump,cache_cycle=ewr_cache+24,cache_view=ewr_cache+32)
    return sites
