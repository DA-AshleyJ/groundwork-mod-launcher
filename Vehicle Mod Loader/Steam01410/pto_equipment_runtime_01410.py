"""Publish and consume real UK PTO commands from the 0.1.4.10 Equipment dial."""
from man_drag_equipment_01410 import (
    OFFER_FRAME, OFFER_IDENTITY, OFFER_PRIMARY, OFFER_STEERING, OFFER_VEHICLE, OFFER_WHEEL, OFFER_WORLD,
    SIMULATION_FRAME, VEHICLE_COUNT, driver_identity, request_scope,
)
from man_drag_equipment_01410 import REQUEST_ACTION, REQUEST_VEHICLE, REQUEST_WHEEL
from uk_tipper_dealer_01410 import UK_PREFIX

BASE = 0x140000000
TICK_SITE = 0x740D804
TICK_ORIGINAL = "80bdc66c000000"
PHASE_DLL = "GroundworkTipperPhaseWithCargoView"
RADIAL_DLL = "GroundworkTipperRadialPto"
WORLDFRAME = 0x6cc8
TRAILER_LAST = 0x40
RPM_DRIVER = 0x48
CRANE_RPM_FLOOR = 0x50
STATE_RUNTIME_SIZE = 0x50
UK_AXIS = 0x194  # Engine block input, followed by the sampled driver pointer.

UI_GATE = (
    (0x4925638,"8b461c488b4e10",1,"mov eax,dword ptr [rsi+0x1c]; mov rcx,qword ptr [rsi+0x10]"),
    (0x4925689,"4c89a5e8280000",0,"mov qword ptr [rbp+0x28e8],r12"),
)
JOURNAL_SITE = 0x3BFF739
JOURNAL_ORIGINAL = "4c89a520020000"
RPM_SITES = (
    (0x4002A20,"66440f6e00","rcx","xmm8","movd xmm8,dword ptr [rax]",4),
    (0x48786E8,"f3410f109c24b0030000","r12","xmm3","movss xmm3,dword ptr [r12+0x3b0]",8),
    (0x487BB39,"f30f1082b0030000","rdx","xmm0","movss xmm0,dword ptr [rdx+0x3b0]",8),
    (0x48A9776,"f3440f10beb0030000","rsi","xmm15","movss xmm15,dword ptr [rsi+0x3b0]",8),
)

def install_pto_ui(machine,jump,*,gameplay_view):
    for site,signature,blocked,replay in UI_GATE:
        route=machine(f"""
            push r11
            lea r11,[rip+view]
            mov byte ptr [r11+16],{blocked}
            pop r11
            {replay}
            jmp {BASE+site+len(bytes.fromhex(signature))}
        """,{"view":gameplay_view},site,extra_stack=(2,8))
        jump(site,signature,route)
    # DL contains the effective Field Journal state for the local player.
    route=machine(f"""
        push r11
        lea r11,[rip+view]
        mov byte ptr [r11+17],dl
        pop r11
        mov qword ptr [rbp+0x220],r12
        jmp {BASE+JOURNAL_SITE+len(bytes.fromhex(JOURNAL_ORIGINAL))}
    """,{"view":gameplay_view},JOURNAL_SITE,extra_stack=(2,8))
    jump(JOURNAL_SITE,JOURNAL_ORIGINAL,route)


def install_pto_rpm(machine, jump, *, state=None, phase_data=None, crane_state=None):
    """Use the native RPM reads for the active PTO-equipped record."""
    for site,signature,driver,xmm,replay,output in RPM_SITES:
        ordinary = crane = ""
        refs = {}
        if state is not None:
            refs.update(equipment=state, engine=phase_data+0x180)
            ordinary = f"""
                lea r11,[rip+equipment]
                cmp qword ptr [r11+{RPM_DRIVER}],{driver}
                jne next_crane
                lea r11,[rip+engine]
                jmp have_engine
            """
        if crane_state is not None:
            refs["crane_equipment"] = crane_state
            crane = f"""
                lea r11,[rip+crane_equipment]
                cmp qword ptr [r11+{RPM_DRIVER}],{driver}
                jne finish
                add r11,{CRANE_RPM_FLOOR}
                jmp have_engine
            """
        route=machine(f"""
            {replay}
            pushfq
            push rax
            push r11
            {ordinary}
        next_crane:
            {crane}
            jmp finish
        have_engine:
            cmp byte ptr [{driver}+0x607],1
            jne record
            mov eax,dword ptr [{driver}+0x5b4]
            and eax,0x7fffffff
            cmp eax,0x3dcccccd
            ja record
            movd eax,{xmm}
            cmp eax,0x43c80000
            jb record
            cmp eax,0x457a0000
            ja record
            cmp dword ptr [r11],0x44e10000
            ja record
            maxss {xmm},dword ptr [r11]
        record:
            movss dword ptr [r11+{output}],{xmm}
        finish:
            pop r11
            pop rax
            popfq
            jmp {BASE+site+len(bytes.fromhex(signature))}
        """,refs,site,extra_stack=(len(bytes.fromhex(signature))+4,24))
        jump(site,signature,route)

def install_pto_equipment_tick(machine,jump,compare,*,state,phase_data,gameplay_view,imports,
                               drawbar=False,allow_legacy_drawbar=False,man_pto=False,
                               man_drawbar_pto=False,truck_hook_track=None,read=None,append=None,
                               uk_tipper=True,install_rpm=True,dada=0):
    # This comparison runs immediately after the verified solver and cargo
    # wrappers. Its own flags are recreated when native execution resumes.
    required = (PHASE_DLL,RADIAL_DLL)
    if uk_tipper and not all(imports.get(symbol) for symbol in required):
        raise ValueError("Missing the UK PTO phase and radial imports")
    integer_regs=("rax","rcx","rdx","r8","r9","r10","r11")
    vector_regs=tuple(f"xmm{i}" for i in range(6))
    save="\n".join(
        [f"mov qword ptr [rsp+{48+i*8}],{reg}" for i,reg in enumerate(integer_regs)]
        +[f"movups xmmword ptr [rsp+{112+i*16}],{reg}" for i,reg in enumerate(vector_regs)]
    )
    restore="\n".join(
        [f"mov {reg},qword ptr [rsp+{48+i*8}]" for i,reg in enumerate(integer_regs)]
        +[f"movups {reg},xmmword ptr [rsp+{112+i*16}]" for i,reg in enumerate(vector_regs)]
    )
    drawbar_code = ""
    clear_hitch_offer = ""
    missing_trailer = "no_driver"
    drawbar_refs = {}
    steering_code = ""
    uk_steering = ""
    man_code = ""
    man_refs = {}
    request_reset = f"mov byte ptr [r11+{REQUEST_ACTION}],0"
    if man_drawbar_pto and not (man_pto and drawbar):
        raise ValueError("Drawbar PTO requires Tarwick PTO and native drawbar support")
    if truck_hook_track and not man_drawbar_pto:
        raise ValueError("The truck hooklift uses the shared Tarwick hydraulic update")
    if man_pto or uk_tipper:
        from man_pto_01410 import install_man_inputs

        install_man_inputs(machine,jump,compare,state=state,drawbar_pto=man_drawbar_pto,
                           allow_legacy_drawbar=allow_legacy_drawbar,truck_hooklift=bool(truck_hook_track),
                           uk_sample=phase_data+UK_AXIS if uk_tipper else None)
    if man_pto:
        from man_pto_01410 import man_tick
        from man_hook_body_motion_01410 import supported_body_exchange
        from man_tipper_visual_01410 import omit_man_stock_hoist

        omit_man_stock_hoist(append,machine,jump)
        if truck_hook_track:
            from man_truck_hooklift_01410 import install_truck_hooklift
            install_truck_hooklift(read,append,machine,jump,state=state,track=truck_hook_track)
        man_code,man_refs=man_tick(compare,state=state,phase=phase_data,
                                   gameplay=gameplay_view,imports=imports,
                                   drawbar_pto=man_drawbar_pto,
                                   allow_legacy_drawbar=allow_legacy_drawbar,truck_hooklift=bool(truck_hook_track),
                                   body_exchange=supported_body_exchange(truck_hook_track))
        request_reset=""
    stack_size = 0xd0
    if drawbar or uk_tipper or dada:
        from drawbar_steering_01410 import install_steering_solver, tipper_steering_tick

        install_steering_solver(machine, jump, compare, state=state, drawbar=drawbar,
                                allow_legacy=allow_legacy_drawbar, uk_tipper=uk_tipper,dada=dada)
        if uk_tipper:
            uk_steering = tipper_steering_tick(WORLDFRAME)
    if drawbar:
        from man_drawbar_01410 import (
            OFFER_HITCH_RECORD, drawbar_tick, install_drawbar_classifier, install_native_hitch_action,
        )
        from drawbar_steering_01410 import steering_tick

        steering_code = steering_tick(compare,allow_legacy=allow_legacy_drawbar,world_slot=WORLDFRAME)
        install_drawbar_classifier(machine,jump,compare,state=state)
        install_native_hitch_action(machine,jump,state,compare,allow_legacy=allow_legacy_drawbar)
        drawbar_code = drawbar_tick(compare,allow_legacy=allow_legacy_drawbar,man_pto=man_pto)
        clear_hitch_offer = f"mov qword ptr [r11+{OFFER_HITCH_RECORD}],0"
        missing_trailer = "no_uk_trailer"
        stack_size = 0x340
        drawbar_refs = {name:state for name in (
            "drawbar_state","drawbar_scope_0","drawbar_clear_0","drawbar_scope_1","drawbar_clear_1","steering_state",
        )}
    if drawbar or uk_tipper or dada:
        from drawbar_calibration_01410 import install_drawbar_calibration

        install_drawbar_calibration(read,append,machine,jump,compare,
                                    allow_legacy=allow_legacy_drawbar,
                                    drawbar=drawbar,uk_tipper=uk_tipper,dada=dada)
    from dada_tick import tick as dada_tick
    if dada:
        drawbar_refs["dada_control"]=dada+0x350
    uk_scan = f"""
        mov r8,qword ptr [rcx+0x2a00]
        mov r9,qword ptr [rcx+0x29f8]
        test r9,r9
        jz {missing_trailer}
    scan:
        test r8,r8
        jz {missing_trailer}
        cmp qword ptr [r9],1
        jne next_trailer
        cmp qword ptr [r9+8],rdx
        jne next_trailer
        cmp byte ptr [r9+0x230],1
        jne next_trailer
        mov r10,qword ptr [r9+0x50]
        cmp r10,{len(UK_PREFIX)+1}
        jb next_trailer
        cmp r10,{len(UK_PREFIX)+20}
        ja next_trailer
        mov rax,qword ptr [r9+0x48]
        test rax,rax
        jz next_trailer
        {compare('rax',UK_PREFIX,'next_trailer')}
        add r10,rax
        add rax,{len(UK_PREFIX)}
    digit:
        cmp byte ptr [rax],48
        jb next_trailer
        cmp byte ptr [rax],57
        ja next_trailer
        inc rax
        cmp rax,r10
        jb digit
        mov rax,qword ptr [rcx+0x2e50]
        test rax,rax
        jz no_driver
        imul r8,rdx,0x620
        add r8,rax
        mov qword ptr [r11+{RPM_DRIVER}],r8
        inc rdx
        mov qword ptr [rsp+0x28],r9
        cmp qword ptr [r11+{TRAILER_LAST}],r9
        je same_trailer
        mov byte ptr [r11+{REQUEST_ACTION}],0
    same_trailer:
        mov qword ptr [r11+{OFFER_WORLD}],rcx
        mov qword ptr [r11+{OFFER_VEHICLE}],rdx
        lea r10,[rip+phase]
        cmp qword ptr [r10+{UK_AXIS+4}],r8
        je uk_axis_ready
        mov dword ptr [r10+{UK_AXIS}],0
    uk_axis_ready:
        mov rax,qword ptr [r9+0x48]
        mov r8,rax
        shr r8,32
        xor eax,r8d
        xor eax,edx
        or eax,1
        mov dword ptr [r10+0x18c],eax
        mov dword ptr [r10+0x190],eax
        mov eax,dword ptr [r9+0x1e4]
        cmp eax,0x3f800000
        jbe load_phase
        mov eax,0x3f800000
    load_phase:
        movd xmm0,eax
        mov eax,0x7fc00000
        cmp qword ptr [r10+0x80],rcx
        jne load_volume
        cmp qword ptr [r10+0x178],r9
        jne load_volume
        mov eax,dword ptr [r10+0xa8]
    load_volume:
        movd xmm2,eax
        lea rdx,[r10+0x180]
        xor r9d,r9d
        jmp tipper_update
    next_trailer:
        add r9,0x238
        dec r8
        jmp scan
    """ if uk_tipper else f"jmp {missing_trailer}"
    uk_update = f"""
        cmp qword ptr [r11+{TRAILER_LAST}],0
        je finish
        mov qword ptr [rsp+0x28],0
        lea r10,[rip+lost_phase]
        mov qword ptr [r10+0x18c],0
        mov qword ptr [r10+8],0
        mov eax,0x3f800000
        movd xmm0,eax
        mov eax,0x7fc00000
        movd xmm2,eax
        lea rdx,[r10+0x180]
        xor r9d,r9d
    tipper_update:
        lea r10,[rip+phase_import]
        call qword ptr [r10]
        lea r11,[rip+equipment_after]
        mov rax,qword ptr [rsp+0x28]
        mov qword ptr [r11+{TRAILER_LAST}],rax
        test rax,rax
        jz finish
        movss dword ptr [rax+0x1e4],xmm0
        lea r10,[rip+phase_after]
        movss dword ptr [r10],xmm0
        mov qword ptr [r10+8],rax
        xor ecx,ecx
        movzx eax,byte ptr [r11+{REQUEST_ACTION}]
        mov byte ptr [r11+{REQUEST_ACTION}],0
        cmp eax,5
        je check_request
        cmp eax,6
        jne query_power
    check_request:
        mov r10,qword ptr [r11+{OFFER_WORLD}]
        {request_scope('r10','rdx','query_power','uk_matching_request')}
        mov r10,qword ptr [r11+{OFFER_VEHICLE}]
        cmp qword ptr [r11+{REQUEST_VEHICLE}],r10
        jne query_power
        lea ecx,[rax-4]
    query_power:
        lea r10,[rip+radial_import]
        call qword ptr [r10]
        lea r11,[rip+equipment_power]
        mov byte ptr [r11+{OFFER_PRIMARY}],5
        test eax,eax
        jz uk_steering
        mov byte ptr [r11+{OFFER_PRIMARY}],6
    uk_steering:
        {uk_steering}
    """ if uk_tipper else ""
    uk_refs = {
        "phase":phase_data,"lost_phase":phase_data,"phase_import":imports[PHASE_DLL],
        "equipment_after":state,"phase_after":phase_data,"equipment_power":state,
        "radial_import":imports[RADIAL_DLL],
        "uk_sample_done":phase_data+UK_AXIS+4,
    } if uk_tipper else {}
    route = machine(f"""
        sub rsp,{stack_size}
        {save}
        lea r11,[rip+equipment]
        mov word ptr [r11+{OFFER_PRIMARY}],0
        mov byte ptr [r11+{OFFER_WHEEL}],0
        {clear_hitch_offer}
        lea r10,[rip+gameplay]
        mov rcx,qword ptr [rbp+{WORLDFRAME}]
        xor eax,eax
        test rcx,rcx
        setne al
        mov dword ptr [r10+8],eax
        inc dword ptr [r10+12]
        test eax,eax
        jz no_driver
        cmp word ptr [r10+16],0
        jne no_driver
        cmp byte ptr [rcx+0x100c],0
        jne no_driver
        mov rdx,qword ptr [rcx+0x3178]
        cmp rdx,qword ptr [rcx+0x2e58]
        jae no_driver
        cmp rdx,0x7ffffffe
        ja no_driver
        {uk_scan}
        {drawbar_code}
    no_driver:
        mov qword ptr [r11+{OFFER_WORLD}],0
        mov qword ptr [r11+{OFFER_VEHICLE}],0
        mov qword ptr [r11+{RPM_DRIVER}],0
        {request_reset}
        {uk_update}
    finish:
        {"lea r11,[rip+uk_sample_done]; mov qword ptr [r11],0" if uk_tipper else ""}
        {man_code}
    man_finish:
        lea r11,[rip+wheel_state]
        cmp byte ptr [r11+{OFFER_WHEEL}],0
        jne wheel_ready
        {dada_tick(compare,WORLDFRAME) if dada else ""}
        {steering_code}
        lea r11,[rip+identity_state]
    wheel_ready:
        mov byte ptr [r11+{REQUEST_WHEEL}],0
        cmp word ptr [r11+{OFFER_PRIMARY}],0
        jne publish_identity
        cmp byte ptr [r11+{OFFER_WHEEL}],0
        je clear_identity
    publish_identity:
        mov r10,qword ptr [r11+{OFFER_WORLD}]
        test r10,r10
        jz restore_game
        mov rax,qword ptr [r11+{OFFER_VEHICLE}]
        dec rax
        cmp rax,qword ptr [r10+{VEHICLE_COUNT}]
        jae restore_game
        mov rdx,qword ptr [r10+{SIMULATION_FRAME}]
        mov qword ptr [r11+{OFFER_FRAME}],rdx
        {driver_identity('published_driver','clear_identity')}
        mov qword ptr [r11+{OFFER_IDENTITY}],rax
        jmp restore_game
    clear_identity:
        mov qword ptr [r11+{OFFER_IDENTITY}],0
    restore_game:
        {restore}
        add rsp,{stack_size}
        cmp byte ptr [rbp+0x6cc6],0
        jmp {BASE+TICK_SITE+len(bytes.fromhex(TICK_ORIGINAL))}
    """,{
        "equipment":state,"identity_state":state,"wheel_state":state,"gameplay":gameplay_view,
    }|uk_refs|drawbar_refs|man_refs,TICK_SITE,extra_stack=(7,stack_size))
    jump(TICK_SITE,TICK_ORIGINAL,route)
    install_pto_ui(machine,jump,gameplay_view=gameplay_view)
    if install_rpm and (man_pto or uk_tipper):
        install_pto_rpm(machine,jump,state=state,phase_data=phase_data)
