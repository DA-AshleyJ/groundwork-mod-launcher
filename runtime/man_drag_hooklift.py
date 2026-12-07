"""Route an attached MAN drawbar's own hooklift in the private Groundwork test build."""
from math import sin, cos
from struct import pack

from runtime.man_drag_geometry import PARKED_BIND_Y_DELTA_M, multiply_rotation, rotate, sample_bind_pose_assembly
from runtime.man_wagon_drag import MAN_ID, MAN_FLATBED, NATIVE_MAN, NATIVE_PLATFORM, PTO_POWERED

F7 = 0x76
F6 = 0x75
RENDER_STEPS = 256
INPUT_SITE = 0x14FB0EA82
INPUT_ORIGINAL = bytes.fromhex("0f11442460")
RENDER_SITE = 0x143F66F6C
PLATFORM_RENDER_SITE = 0x143F671F7
PLATFORM_RENDER_ORIGINAL = bytes.fromhex("4983f9170f842c040000")
PREPARE_MOVING_PART = 0x143F66D39
COMPOSE_BIND_POSE = 0x143F67934
RENDER_ORIGINAL = bytes.fromhex("e94328bb0b9090")
RENDER_NEXT = 0x14FB197B4
CAB_CAPTURE_SITE = 0x14FB0E5D6
CAB_CAPTURE_ORIGINAL = bytes.fromhex("4c8b90f0290000")
MAN_CAPTURE_POWERED = 0x40
MAN_CAPTURE_VALVE = 0x10
CAB_TIP_SITE = 0x1473FC691
CAB_TIP_ORIGINAL = bytes.fromhex("e97a9d5606909090")
CAB_TIP_NEXT = 0x14D966410
JOURNAL_SITE = 0x143E8B969
JOURNAL_ORIGINAL = bytes.fromhex("4c89a520020000")
STATE_SIZE = 16
TARGET = 0
KEY_DOWN = 1
NEUTRAL = 2
JOURNAL_OPEN = 3
ATTACHED = 4
STICK = 5
TRAVEL = 6
LAST_TICK = 8
MAX_HYDRAULIC_TICKS = 1_500_000  # Interrupt time is in 100 ns units.


def flatbed_restraint(row, deck_offset):
    """Invert the parked flatbed's native mesh bind at the current pitch."""
    half_pitch = .03823378595 / 2
    inverse_bind = (-sin(half_pitch), 0.0, 0.0, cos(half_pitch))
    rotation = multiply_rotation(row["rotation"], inverse_bind)
    bind = rotate((0.0, .515 + PARKED_BIND_Y_DELTA_M, -.83), rotation)
    x, y, z = row["axle"]
    translation = (x - bind[0], y - bind[1], z + deck_offset - bind[2])
    return rotation, translation


def native_track_tables(track):
    """Convert the arm poses and the body restraint from the same calibrated curve."""
    rows = track["samples"]
    if len(rows) != RENDER_STEPS + 1 or len(track["part_names"]) != 8:
        raise ValueError("Unexpected number of trailer hooklift samples or parts.")
    offset = track["deck_offset_m"]
    render = bytearray()
    for index in range(len(track["part_names"])):
        for row in [*rows, rows[-1]]:
            part = row["parts"][index]
            x, y, z = part["translation"]
            render.extend(pack("<8f", *part["rotation"], x, y, z + offset, 0.0))
    cargo = bytearray()
    for row in [*rows, rows[-1]]:
        rotation, translation = flatbed_restraint(row, offset)
        cargo.extend(pack("<8f", *rotation, *translation, 0.0))
    return bytes(render), bytes(cargo)


def render_trailer_hooklift(jump, stub, compare, *, track, drawbar_id, table):
    prefix = track["name_prefix"].encode("ascii")
    if len(prefix) != 22:
        raise ValueError("Expected 22 bytes before the linkage part index.")
    sampler = sample_bind_pose_assembly(steps=RENDER_STEPS, compose_bind_pose=COMPOSE_BIND_POSE)
    # Use the native per-part compose path after identifying this trailer and node.
    assembly = f"""
        cmp r9,5
        jne stock
        cmp byte ptr [rsi+0x230],{NATIVE_PLATFORM}
        jne stock
        cmp qword ptr [rsi+0x50],{len(drawbar_id)}
        jne stock
        mov rax,qword ptr [rsi+0x48]
        test rax,rax
        jz stock
        {compare("rax",drawbar_id,"stock")}
        mov r8,qword ptr [rsp+0x60]
        test r8,r8
        jz stock
        {compare("r8",prefix,"stock")}
        cmp byte ptr [r8+22],0x30
        jne stock
        movzx ecx,byte ptr [r8+23]
        sub ecx,0x30
        cmp ecx,{len(track["part_names"])-1}
        ja stock
        movss xmm3,dword ptr [rsi+0x1e4]
        {sampler}
    stock:
        jmp {RENDER_NEXT}
    phase_end: .float 1.0
    phase_scale: .float {RENDER_STEPS}.0
    """
    jump(RENDER_SITE, RENDER_ORIGINAL, stub(assembly, {"table": table}, RENDER_SITE))

    # Platform trailers normally skip the low-loader's articulated part path.
    # The authored linkage needs that shared pose composer before dispatch.
    platform = stub(f"""
        cmp r9,{len(prefix)+2}
        jne platform_stock
        cmp qword ptr [rsi+0x50],{len(drawbar_id)}
        jne platform_stock
        mov rax,qword ptr [rsi+0x48]
        test rax,rax
        jz platform_stock
        {compare("rax",drawbar_id,"platform_stock")}
        mov rdx,qword ptr [rsp+0x60]
        test rdx,rdx
        jz platform_stock
        {compare("rdx",prefix,"platform_stock")}
        jmp {PREPARE_MOVING_PART}
    platform_stock:
        cmp r9,0x17
        je 0x143f6762d
        jmp {PLATFORM_RENDER_SITE+len(PLATFORM_RENDER_ORIGINAL)}
    """,{},PLATFORM_RENDER_SITE)
    jump(PLATFORM_RENDER_SITE,PLATFORM_RENDER_ORIGINAL,platform)


def patch_control_target(jump, stub, compare, *, drawbar_id, state, iat, cargo, gameplay_view,
                         cargo_translation, cargo_rotation, body_toggle=None, body_pending=None):
    # The manual MAN publisher has already saved the integer scratch registers.
    # Preserve its live SIMD registers across Win32 calls in a chained frame.
    symbols = {
        "control_state": state, "cargo_track": cargo, "man_power": PTO_POWERED,
        **{key: iat[name] for key, name in (
            ("foreground", "GetForegroundWindow"), ("window_pid", "GetWindowThreadProcessId"),
            ("process_id", "GetCurrentProcessId"), ("get_key", "GetAsyncKeyState"),
        )},
    }
    coupling_input = coupling_disarm = radial_input = radial_disarm = ""
    if body_pending is not None:
        if body_toggle is None:
            raise ValueError("The radial body command requires the trailer body toggle.")
        symbols.update(body_pending=body_pending, body_pending_reset=body_pending)
        radial_input = """
        xor eax,eax
        lea rdx,[rip+body_pending]
        xchg byte ptr [rdx],al
        or cl,al
        """
        radial_disarm = "lea rdx,[rip+body_pending_reset]; mov byte ptr [rdx],0"
    if body_toggle is not None:
        symbols.update(body_toggle=body_toggle, body_key=gameplay_view+20, body_disarm=gameplay_view+20)
        coupling_input = f"""
        mov ecx,{F6}
        call qword ptr [rsp+0x48]
        mov r11,qword ptr [rsp+0x30]
        lea rdx,[rip+body_key]
        test ax,0x8001
        setne cl
        shr ax,15
        cmp byte ptr [rdx],0
        sete r8b
        mov byte ptr [rdx],al
        and cl,r8b
        {radial_input}
        test cl,cl
        jz hydraulic_target
        cmp byte ptr [r11+{TARGET}],1
        jne cleanup
        mov r8,qword ptr [rsp+0x40]
        cmp byte ptr [r8+0x607],1
        jne cleanup
        mov eax,dword ptr [r8+0x5b4]
        and eax,0x7fffffff
        cmp eax,0x3d75c28f
        jae cleanup
        mov rcx,qword ptr [rbp+0xd20]
        mov rdx,qword ptr [rsp+0x38]
        lea rax,[rip+body_toggle]
        call rax
        jmp cleanup
    hydraulic_target:
        """
        coupling_disarm = "lea rdx,[rip+body_disarm]; mov byte ptr [rdx],1"
    code = stub(f"""
        movups xmmword ptr [rsp+0x60],xmm0
        sub rsp,0xb0
        movups xmmword ptr [rsp+0x60],xmm1
        movups xmmword ptr [rsp+0x70],xmm2
        movups xmmword ptr [rsp+0x80],xmm3
        movups xmmword ptr [rsp+0x90],xmm4
        movups xmmword ptr [rsp+0xa0],xmm5
        lea r11,[rip+control_state]
        mov qword ptr [rsp+0x30],r11
        mov qword ptr [rsp+0x38],0
        mov rax,qword ptr [rbp+0xd20]
        cmp byte ptr [rax+0x100c],0
        jne no_attachment
        mov rdx,qword ptr [rax+0x3170]
        cmp rdx,qword ptr [rax+0x2e50]
        jae no_attachment
        imul r8,rdx,0x620
        add r8,qword ptr [rax+0x2e48]
        cmp byte ptr [r8+0x616],{NATIVE_MAN}
        jne no_attachment
        cmp qword ptr [r8+0x10],{len(MAN_ID)}
        jne no_attachment
        mov rcx,qword ptr [r8+8]
        test rcx,rcx
        jz no_attachment
        {compare("rcx",MAN_ID,"no_attachment")}
        mov qword ptr [rsp+0x40],r8
        mov r9,qword ptr [rax+0x29f8]
        mov r10,qword ptr [rax+0x29f0]
    search_drag:
        test r9,r9
        jz no_attachment
        cmp byte ptr [r10+0x230],{NATIVE_PLATFORM}
        jne next_drag
        cmp qword ptr [r10],1
        jne next_drag
        cmp qword ptr [r10+8],rdx
        jne next_drag
        cmp byte ptr [r10+0x232],2
        jne next_drag
        cmp qword ptr [r10+0x50],{len(drawbar_id)}
        jne next_drag
        mov rcx,qword ptr [r10+0x48]
        test rcx,rcx
        jz next_drag
        {compare("rcx",drawbar_id,"next_drag")}
        mov qword ptr [rsp+0x38],r10
        mov byte ptr [r11+{ATTACHED}],1
        movss xmm0,dword ptr [r10+0x1e4]
        mulss xmm0,dword ptr [rip+permille_scale]
        cvtss2si eax,xmm0
        mov word ptr [r11+{TRAVEL}],ax
        jmp focus
    next_drag:
        add r10,0x238
        dec r9
        jmp search_drag
    no_attachment:
        mov byte ptr [r11+{TARGET}],0
        mov dword ptr [r11+{ATTACHED}],0
        jmp input_ended
    focus:
        lea rax,[rip+foreground]
        call qword ptr [rax]
        test rax,rax
        jz input_ended
        mov qword ptr [rsp+0x20],rax
        mov rcx,rax
        lea rdx,[rsp+0x28]
        lea rax,[rip+window_pid]
        call qword ptr [rax]
        test eax,eax
        jz input_ended
        lea rax,[rip+process_id]
        call qword ptr [rax]
        cmp dword ptr [rsp+0x28],eax
        jne input_ended
        mov r11,qword ptr [rsp+0x30]
        cmp byte ptr [r11+{JOURNAL_OPEN}],0
        jne input_ended
        lea rax,[rip+get_key]
        mov rax,qword ptr [rax]
        mov qword ptr [rsp+0x48],rax
        mov ecx,{F7}
        call rax
        mov r11,qword ptr [rsp+0x30]
        test ax,0x8001
        setne dl
        shr ax,15
        cmp byte ptr [r11+{KEY_DOWN}],0
        mov byte ptr [r11+{KEY_DOWN}],al
        jne check_hydraulics
        test dl,dl
        jz check_hydraulics
        xor byte ptr [r11+{TARGET}],1
        mov byte ptr [r11+{NEUTRAL}],0
        mov qword ptr [r11+{LAST_TICK}],0
    check_hydraulics:
        {coupling_input}
        cmp byte ptr [r11+{TARGET}],1
        jne cleanup
        mov r8,qword ptr [rsp+0x40]
        cmp byte ptr [r8+0x607],1
        jne hold_hydraulics
        mov eax,dword ptr [r8+0x5b4]
        and eax,0x7fffffff
        cmp eax,0x3d75c28f
        jae hold_hydraulics
        mov ecx,0x49
        call qword ptr [rsp+0x48]
        test ax,0x8001
        setne al
        movzx eax,al
        mov dword ptr [rsp+0x50],eax
        mov ecx,0x4b
        call qword ptr [rsp+0x48]
        test ax,0x8001
        setne al
        mov r11,qword ptr [rsp+0x30]
        movzx edx,word ptr [rsp+0x50]
        movzx eax,al
        sub eax,edx
        cvtsi2ss xmm4,eax
        jne direction
        test edx,edx
        jne hold_hydraulics
        movsx eax,byte ptr [r11+{STICK}]
        lea rdx,[rip+man_power]
        cmp byte ptr [rdx],1
        jne neutral_hydraulics
        test eax,eax
        je neutral_hydraulics
        cvtsi2ss xmm4,eax
        mulss xmm4,dword ptr [rip+stick_step]
        jmp direction
    neutral_hydraulics:
        xorps xmm4,xmm4
        mov byte ptr [r11+{NEUTRAL}],1
        mov qword ptr [r11+{LAST_TICK}],0
        jmp clock_sample
    direction:
        cmp byte ptr [r11+{NEUTRAL}],1
        jne cleanup
    clock_sample:
        movabs rdx,0x7ffe0008
        mov rcx,qword ptr [rdx]
        mov rdx,qword ptr [r11+{LAST_TICK}]
        mov qword ptr [r11+{LAST_TICK}],rcx
        test rdx,rdx
        jz cleanup
        sub rcx,rdx
        js cleanup
        mov edx,{MAX_HYDRAULIC_TICKS}
        cmp rcx,rdx
        cmova rcx,rdx
        cvtsi2ss xmm0,ecx
        mulss xmm0,xmm4
        mulss xmm0,dword ptr [rip+phase_per_tick]
        mov r10,qword ptr [rsp+0x38]
        addss xmm0,dword ptr [r10+0x1e4]
        xorps xmm1,xmm1
        maxss xmm0,xmm1
        minss xmm0,dword ptr [rip+one]
        movss dword ptr [r10+0x1e4],xmm0
        mulss xmm0,dword ptr [rip+track_scale]
        cvttss2si ecx,xmm0
        cvtsi2ss xmm3,ecx
        subss xmm0,xmm3
        shufps xmm0,xmm0,0
        shl ecx,5
        mov r8,qword ptr [r10+0x80]
        mov r10,qword ptr [r10+0x78]
    search_cargo:
        test r8,r8
        jz cleanup
        cmp byte ptr [r10+0x40],2
        jne next_cargo
        cmp qword ptr [r10+0x10],{len(MAN_FLATBED)}
        jne next_cargo
        mov rax,qword ptr [r10+8]
        test rax,rax
        jz next_cargo
        {compare("rax",MAN_FLATBED,"next_cargo")}
        lea rax,[rip+cargo_track]
        add rax,rcx
        movups xmm1,xmmword ptr [rax]
        movups xmm2,xmmword ptr [rax+32]
        subps xmm2,xmm1
        mulps xmm2,xmm0
        addps xmm1,xmm2
        movaps xmm2,xmm1
        dpps xmm2,xmm1,0xff
        sqrtps xmm2,xmm2
        divps xmm1,xmm2
        movups xmmword ptr [r10+{cargo_rotation}],xmm1
        movups xmm1,xmmword ptr [rax+16]
        movups xmm2,xmmword ptr [rax+48]
        subps xmm2,xmm1
        mulps xmm2,xmm0
        addps xmm1,xmm2
        movlps qword ptr [r10+{cargo_translation}],xmm1
        movhlps xmm2,xmm1
        movss dword ptr [r10+{cargo_translation+8}],xmm2
        jmp cleanup
    next_cargo:
        add r10,0x48
        dec r8
        jmp search_cargo
    input_ended:
        mov r11,qword ptr [rsp+0x30]
        mov byte ptr [r11+{KEY_DOWN}],1
        {coupling_disarm}
        {radial_disarm}
    hold_hydraulics:
        mov byte ptr [r11+{NEUTRAL}],0
        mov qword ptr [r11+{LAST_TICK}],0
    cleanup:
        movups xmm0,xmmword ptr [rsp+0x110]
        movups xmm1,xmmword ptr [rsp+0x60]
        movups xmm2,xmmword ptr [rsp+0x70]
        movups xmm3,xmmword ptr [rsp+0x80]
        movups xmm4,xmmword ptr [rsp+0x90]
        movups xmm5,xmmword ptr [rsp+0xa0]
        add rsp,0xb0
        jmp {INPUT_SITE+len(INPUT_ORIGINAL)}
    phase_per_tick: .float 0.0000000142857143
    track_scale: .float {RENDER_STEPS}.0
    stick_step: .float 0.007874015748031496
    permille_scale: .float 1000.0
    one: .float 1.0
    """, symbols, INPUT_SITE, extra_stack=(12, 0xb0))
    jump(INPUT_SITE, INPUT_ORIGINAL, code)

    jump(JOURNAL_SITE, JOURNAL_ORIGINAL, stub(f"""
        mov byte ptr [rip+journal_flag],dl
        mov byte ptr [rip+panel_journal_flag],dl
        mov qword ptr [rbp+0x220],r12
        jmp {JOURNAL_SITE+len(JOURNAL_ORIGINAL)}
    """, {"journal_flag": state+JOURNAL_OPEN, "panel_journal_flag": gameplay_view+16}, JOURNAL_SITE))

    # The MAN capture has verified the player and published its power and RPM.
    # Divert the stick here, before it can request motion from the truck's body.
    jump(CAB_CAPTURE_SITE, CAB_CAPTURE_ORIGINAL, stub(f"""
        lea r10,[rip+control_state]
        cmp byte ptr [r10+{TARGET}],1
        jne capture_body
        cmp byte ptr [r10+{ATTACHED}],1
        jne capture_body
        mov byte ptr [r10+{STICK}],0
        mov qword ptr [r11+{MAN_CAPTURE_VALVE}],0
        cmp byte ptr [r11+{MAN_CAPTURE_POWERED}],1
        jne capture_body
        mov esi,1
        mov qword ptr [rbp+0x5e70],0
        mov dword ptr [rbp+0x5e78],0
        mov edx,dword ptr [rbp+0x5e7c]
        and edx,0x7fffffff
        cmp edx,0x7f800000
        jae neutral_steering
        cmp edx,0x3da3d70a
        jbe neutral_steering
        movd edx,xmm0
        insertps xmm0,dword ptr [rbp+0x5e7c],0
        minss xmm0,dword ptr [rip+stick_max]
        maxss xmm0,dword ptr [rip+stick_min]
        mulss xmm0,dword ptr [rip+stick_scale]
        cvttss2si r10d,xmm0
        pinsrd xmm0,edx,0
        lea rdx,[rip+stick_state]
        mov byte ptr [rdx+{STICK}],r10b
    neutral_steering:
        mov dword ptr [rbp+0x5e7c],0
    capture_body:
        mov r10,qword ptr [rax+0x29f0]
        jmp {CAB_CAPTURE_SITE+len(CAB_CAPTURE_ORIGINAL)}
    stick_max: .float 1.0
    stick_min: .float -1.0
    stick_scale: .float -127.0
    """, {"control_state": state, "stick_state": state}, CAB_CAPTURE_SITE))

    jump(CAB_TIP_SITE, CAB_TIP_ORIGINAL, stub(f"""
        lea r11,[rip+control_state]
        cmp byte ptr [r11+{TARGET}],1
        jne stock
        cmp byte ptr [r11+{ATTACHED}],1
        jne stock
        cmp byte ptr [r13+0x616],{NATIVE_MAN}
        jne stock
        cmp qword ptr [r13+0x10],{len(MAN_ID)}
        jne stock
        mov r10,qword ptr [r13+8]
        test r10,r10
        jz stock
        {compare("r10",MAN_ID,"stock")}
        mov dword ptr [rbp+0x5e84],0
        jmp {CAB_TIP_SITE+len(CAB_TIP_ORIGINAL)}
    stock:
        jmp {CAB_TIP_NEXT}
    """, {"control_state": state}, CAB_TIP_SITE))


def hold_truck_on_transfer(jump,stub,compare,*,drawbar_id):
    """Leave native driving active for other vehicles and a stowed drag."""
    site = 0x1473F0624
    original = bytes.fromhex("e91f1772089090")
    code = stub(f"""
        cmp byte ptr [rax+0x616],{NATIVE_MAN}
        jne stock
        cmp qword ptr [rax+0x10],{len(MAN_ID)}
        jne stock
        mov r8,qword ptr [rax+8]
        test r8,r8
        jz stock
        {compare("r8",MAN_ID,"stock")}
        mov r8,qword ptr [rbp+0x7d58]
        mov rcx,qword ptr [r8+0x3170]
        cmp rcx,qword ptr [r8+0x2e50]
        jae stock
        imul r10,rcx,0x620
        add r10,qword ptr [r8+0x2e48]
        cmp r10,rax
        jne stock
        mov r11,qword ptr [r8+0x29f8]
        mov r8,qword ptr [r8+0x29f0]
    search_drag:
        test r11,r11
        jz stock
        cmp dword ptr [r8],1
        jne next_drag
        cmp qword ptr [r8+8],rcx
        jne next_drag
        cmp byte ptr [r8+0x230],1
        jne next_drag
        cmp qword ptr [r8+0x50],{len(drawbar_id)}
        jne next_drag
        mov r10,qword ptr [r8+0x48]
        test r10,r10
        jz next_drag
        {compare("r10", drawbar_id, "next_drag")}
        test dword ptr [r8+0x1e4],0x7fffffff
        jz stock
        mov byte ptr [rax+0x607],1
        xor r8d,r8d
        jmp 0x1473f062e
    next_drag:
        add r8,0x238
        dec r11
        jmp search_drag
    stock:
        jmp 0x14fb11d48
    """,{},site)
    jump(site,original,code)
