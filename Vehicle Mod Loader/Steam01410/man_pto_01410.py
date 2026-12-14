"""Route Steam 0.1.4.10 MAN PTO through the native driver input."""
from man_drag_equipment_01410 import (
    OFFER_PRIMARY, OFFER_STEERING, OFFER_VEHICLE, OFFER_WORLD, REQUEST_ACTION,
    ENGAGE_TRUCK_HOOKLIFT, OFFER_FRAME, REQUEST_VEHICLE, SELECT_DRAWBAR_PTO, SELECT_TRUCK_PTO,
    REQUEST_MENU_HOOK_BODY_KEY, REQUEST_WHEEL, request_scope,
)
from man_drawbar_01410 import (
    DRAWBAR_PHASE, DRAWBAR_READY, DRAWBAR_READY_FRAME, DRAWBAR_READY_RECORD,
    DRAWBAR_READY_WORLD, TIPPER_PREFIX, drawbar_ids, matching,
)

BASE = 0x140000000
MAN_ID = b"runtime-spawn-0-man8"
TIPPER_ID = b"runtime-low-loader-0"
MAN_WORLD = 0x58
MAN_ACTOR = 0x60
MAN_BODY = 0x68
MAN_DRAG = 0x70
MAN_OWNER = 0x78
MAN_POWER = 0x80
MAN_TARGET = 0x81
MAN_NEUTRAL = 0x82
MAN_FOCUS = 0x83
MAN_AXIS = 0x84
MAN_PANEL = 0x88
MAN_SWITCH_KEY = 0x89
STATE_SIZE = 0x1C8  # Includes the hooklift's physical tub history.
WORLD_FRAME = 0x7D88
SIMULATION_FRAME = 0x3168
MAN_TIP_INPUT = 0x74698F5
MAN_AUTO_PARK_RELEASE = 0x745D8C4
PROFILE_TIP_ONLY = 0x100
PROFILE_DRAWBAR = 0x200
TARGET_TRUCK = 0
TARGET_DRAWBAR = 1
TARGET_HOOKLIFT = 2
HOOK_PHASE = 0x100
HOOK_OWNER = 0x108
HOOK_LINK = 0x178  # Exact connected tipper or flatbed, independent of the tip valve.
HOOK_BODY_OFFER = 0x130
HOOK_BODY_HINT = 0x133
HOOK_BODY_REQUEST = 0x131
HOOK_BODY_KEY = 0x138
HOOK_BODY_TICK = 0x140
HOOK_BODY_WORLD = 0x148
HOOK_BODY_REQUEST_KEY = 0x150
HOOK_BODY_REQUEST_TICK = 0x158
HOOK_BODY_REQUEST_WORLD = 0x160
HOOK_KEY_MAILBOX = 0x28C
HOOK_OFFER_HINT = 0x290
HOOK_BLOCKER_HINT = 0x294


def transfer_guard(compare, actor, allow_legacy, hold, resume):
    """Keep the exact carrier parked until its attached hooklift seats."""
    return f"""
        cmp byte ptr [{actor}+0x616],9
        jne {resume}
        {matching(compare,actor,8,0x10,'r11',(MAN_ID,),'transfer_world',resume,'transfer_actor_id')}
    transfer_world:
        mov r11,qword ptr [rbp+{WORLD_FRAME}]
        test r11,r11
        jz {resume}
        mov rdx,qword ptr [r11+0x3178]
        cmp rdx,qword ptr [r11+0x2e58]
        jae {resume}
        mov r10,qword ptr [r11+0x29f8]
        test r10,r10
        jz {resume}
        mov r11,qword ptr [r11+0x2a00]
    transfer_record:
        test r11,r11
        jz {resume}
        cmp qword ptr [r10],1
        jne transfer_next
        cmp qword ptr [r10+8],rdx
        jne transfer_next
        cmp byte ptr [r10+0x230],1
        jne transfer_next
        cmp byte ptr [r10+0x232],2
        jne transfer_next
        test dword ptr [r10+0x1e4],0x7fffffff
        jz transfer_next
        {matching(compare,'r10',0x48,0x50,'rax',drawbar_ids(allow_legacy),
                  hold,'transfer_next','transfer_drawbar_id')}
    transfer_next:
        add r10,0x238
        dec r11
        jmp transfer_record
    """



def empty_hook_approach(compare):
    """Preserve normal transport input with the empty hook raised and PTO off.

    The early guards own vehicle, arm and attachment safety; the stock game
    still owns speed, steering, brake, gear and parking brake handling.
    """
    return f"""
        cmp qword ptr [r11+{HOOK_OWNER}],0
        je check_drawbar
        cmp byte ptr [r13+0x616],9
        jne check_drawbar
        cmp qword ptr [r11+{MAN_ACTOR}],r13
        jne check_drawbar
        test dword ptr [r11+{HOOK_PHASE}],0x7fffffff
        jz check_drawbar
        {matching(compare,'r13',8,0x10,'rdx',(MAN_ID,),
                  'hook_approach_identity','check_drawbar','hook_approach_id')}
    hook_approach_identity:
        cmp dword ptr [r11+{HOOK_PHASE}],0x3f800000
        ja hold_drive
        cmp byte ptr [r11+{MAN_POWER}],0
        jne hold_drive
        cmp byte ptr [r11+{MAN_FOCUS}],1
        jne hold_drive
        test dword ptr [r11+{MAN_AXIS}],0x7fffffff
        jnz hold_drive
        cmp byte ptr [r13+0x604],0
        jne hold_drive
        mov eax,dword ptr [r13+0x5e4]
        and eax,0x7fffffff
        cmp eax,0x3a83126f
        ja hold_drive
        cmp qword ptr [r11+{MAN_BODY}],0
        jne hold_drive
        cmp qword ptr [r11+{MAN_DRAG}],0
        jne hold_drive
        mov r10,qword ptr [rbp+{WORLD_FRAME}]
        test r10,r10
        jz hold_drive
        # Input and equipment may operate on separate world copies. Validate
        # the current driver, owner and live trailer list in the input world.
        # OFFER_FRAME only advances when the stopped truck has a menu offer.
        cmp byte ptr [r10+0x100c],0
        jne hold_drive
        mov rdx,qword ptr [r10+0x3178]
        cmp rdx,qword ptr [r10+0x2e58]
        jae hold_drive
        lea rax,[rdx+1]
        cmp qword ptr [r11+{HOOK_OWNER}],rax
        jne hold_drive
        cmp qword ptr [r11+{MAN_OWNER}],rax
        jne hold_drive
        imul rax,rdx,0x620
        add rax,qword ptr [r10+0x2e50]
        cmp rax,r13
        jne hold_drive
        mov rax,qword ptr [r10+0x29f8]
        mov r10,qword ptr [r10+0x2a00]
        cmp r10,4096
        ja hold_drive
        test r10,r10
        jz hook_approach_input
        test rax,rax
        jz hold_drive
    hook_approach_attachments:
        cmp qword ptr [rax],1
        jne hook_approach_next
        cmp qword ptr [rax+8],rdx
        je hold_drive
    hook_approach_next:
        add rax,0x238
        dec r10
        jnz hook_approach_attachments

    hook_approach_input:
        mov dword ptr [rbp+0x5e84],0
        jmp resume
    check_drawbar:
    """

def install_man_inputs(machine,jump,compare,*,state,drawbar_pto=False,allow_legacy_drawbar=False,
                       truck_hooklift=False,uk_sample=None):
    # While PTO owns the controls, use native analogue steering first.
    # The stock signed tip axis remains the keyboard fallback.
    drawbar_source = ""
    drawbar_guard = ""
    drawbar_command = ""
    drawbar_validated = ""
    drawbar_hold = ""
    inactive = "resume"
    if drawbar_pto:
        inactive = "transport"
        # Driver input can run one simulation frame ahead of the last solver
        # validation. Both the live attachment and that validation must match.
        drawbar_source = f"""
            {f'cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}; je capture' if truck_hooklift else ''}
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_DRAWBAR}
            je drawbar_check
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_TRUCK}
            jne disarm
        """
        drawbar_guard = f"""
            jmp capture
        drawbar_check:
            cmp byte ptr [r11+{DRAWBAR_READY}],1
            jne disarm
            mov rdx,qword ptr [r10+{SIMULATION_FRAME}]
            sub rdx,qword ptr [r11+{DRAWBAR_READY_FRAME}]
            cmp rdx,1
            ja disarm
            mov rax,qword ptr [r11+{MAN_DRAG}]
            test rax,rax
            jz disarm
            cmp rax,qword ptr [r11+{DRAWBAR_READY_RECORD}]
            jne disarm
            mov rdx,qword ptr [r10+0x29f8]
            test rdx,rdx
            jz disarm
            sub rax,rdx
            jb disarm
            imul rdx,qword ptr [r10+0x2a00],0x238
            cmp rax,rdx
            jae disarm
            mov rax,qword ptr [r11+{MAN_DRAG}]
            cmp qword ptr [rax],1
            jne disarm
            mov rdx,qword ptr [r11+{MAN_OWNER}]
            dec rdx
            cmp qword ptr [rax+8],rdx
            jne disarm
            cmp byte ptr [rax+0x230],1
            jne disarm
            cmp byte ptr [rax+0x232],2
            jne disarm
            {matching(compare,'rax',0x48,0x50,'rdx',drawbar_ids(allow_legacy_drawbar),
                      'capture','disarm','drawbar_input_id')}
        capture:
        """
        drawbar_command = f"""
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_TRUCK}
            jne resume
        """
        drawbar_validated = """
            test rax,rax
            jz disarm
            test rdx,rdx
            jz disarm
        """
        drawbar_hold = f"""
        transport:
            {empty_hook_approach(compare) if truck_hooklift else ''}
            {transfer_guard(compare,'r13',allow_legacy_drawbar,'hold_drive','resume')}
        hold_drive:
            mov qword ptr [rbp+0x5e70],0
            mov qword ptr [rbp+0x5e78],0
        """
    settle_input = f"""
        jbe input_still
        cmp eax,0x40400000
        ja disarm
        cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}
        jne disarm
        cmp qword ptr [r11+{HOOK_LINK}],0
        je disarm
        mov dword ptr [r11+{MAN_AXIS}],0
        mov dword ptr [rbp+0x5e84],0
        jmp hold_drive
    input_still:
    """ if truck_hooklift and drawbar_pto else ""
    sample = """
        lea r10,[rip+uk_sample]
        movss dword ptr [r10],xmm9
        mov qword ptr [r10+4],r13
    """ if uk_sample is not None else ""
    sample_refs = {"uk_sample": uk_sample} if uk_sample is not None else {}
    route=machine(f"""
        movss dword ptr [rbp+0x5e84],xmm9
        pushfq
        push rax
        push rdx
        push r10
        push r11
        {sample}
        lea r11,[rip+state]
        cmp byte ptr [r11+{MAN_POWER}],1
        jne {inactive}
        cmp qword ptr [r11+{MAN_ACTOR}],r13
        jne {inactive}
        mov r10,qword ptr [rbp+{WORLD_FRAME}]
        test r10,r10
        jz {inactive}
        mov rdx,qword ptr [r10+0x3178]
        cmp rdx,qword ptr [r10+0x2e58]
        jae {inactive}
        inc rdx
        cmp rdx,qword ptr [r11+{MAN_OWNER}]
        jne {inactive}
        mov rdx,qword ptr [r10+{SIMULATION_FRAME}]
        sub rdx,qword ptr [r11+{OFFER_FRAME}]
        cmp rdx,1
        ja {inactive}
        cmp byte ptr [r11+{MAN_FOCUS}],1
        jne disarm
        cmp byte ptr [r13+0x607],1
        jne disarm
        mov eax,dword ptr [r13+0x5b4]
        and eax,0x7fffffff
        cmp eax,0x3d75c28f
        {settle_input or 'ja disarm'}

        {drawbar_source}
        mov rdx,qword ptr [r10+0x29f8]
        mov rax,qword ptr [r11+{MAN_BODY}]
        {drawbar_validated}
        cmp rax,rdx
        jb disarm
        sub rax,rdx
        imul rdx,qword ptr [r10+0x2a00],0x238
        cmp rax,rdx
        jae disarm
        mov rax,qword ptr [r11+{MAN_BODY}]
        cmp qword ptr [rax],1
        jne disarm
        mov rdx,qword ptr [r11+{MAN_OWNER}]
        dec rdx
        cmp qword ptr [rax+8],rdx
        jne disarm
        cmp byte ptr [rax+0x230],0
        jne disarm
        cmp byte ptr [rax+0x232],2
        jne disarm
        {matching(compare,'rax',0x48,0x50,'rdx',(TIPPER_ID,TIPPER_PREFIX),'input_tipper','disarm','input_tipper_id')}
    input_tipper:
        {drawbar_guard}

        mov eax,dword ptr [rbp+0x5e7c]
        mov r10d,dword ptr [rbp+0x5e84]
        mov qword ptr [rbp+0x5e70],0
        mov qword ptr [rbp+0x5e78],0
        mov dword ptr [rbp+0x5e84],0
        mov dword ptr [r11+{MAN_AXIS}],0
        mov edx,eax
        and edx,0x7fffffff
        cmp edx,0x3f800000
        ja reset
        cmp edx,0x3da3d70a
        ja steering_valve
        mov eax,r10d
        and r10d,0x7fffffff
        cmp r10d,0x3f800000
        ja reset
        cmp r10d,0x3da3d70a
        ja send
        mov byte ptr [r11+{MAN_NEUTRAL}],1
        jmp resume
    steering_valve:
        # Groundwork steering is positive to the left. Positive PTO raises.
        xor eax,0x80000000
    send:
        cmp byte ptr [r11+{MAN_NEUTRAL}],1
        jne resume
        mov dword ptr [r11+{MAN_AXIS}],eax
        {drawbar_command}
        mov dword ptr [rbp+0x5e84],eax
        jmp resume
    reset:
        mov byte ptr [r11+{MAN_NEUTRAL}],0
        jmp resume
    disarm:
        mov byte ptr [r11+{MAN_NEUTRAL}],0
        mov dword ptr [r11+{MAN_AXIS}],0
        {drawbar_hold}
    resume:
        pop r11
        pop r10
        pop rdx
        pop rax
        popfq
        jmp {BASE+MAN_TIP_INPUT+9}
    """,{"state":state,**sample_refs},MAN_TIP_INPUT,extra_stack=(16,40))
    jump(MAN_TIP_INPUT,"f3440f118d845e0000",route)

    guard=""
    save=""
    restore=""
    stack=(3,16)
    inactive="stock"
    if drawbar_pto:
        inactive="transport"
        save="push rax; push rdx; push r10"
        restore="pop r10; pop rdx; pop rax"
        stack=(7,40)
        guard=f"""
        transport:
            {transfer_guard(compare,'rax',allow_legacy_drawbar,'hold_brake','stock')}
        """
    route=machine(f"""
        pushfq
        push r11
        {save}
        lea r11,[rip+state]
        cmp byte ptr [r11+{MAN_POWER}],1
        jne {inactive}
        cmp byte ptr [r11+{MAN_FOCUS}],1
        jne {inactive}
        cmp qword ptr [r11+{MAN_ACTOR}],rax
        je hold_brake
        {guard}
    stock:
        {restore}
        pop r11
        popfq
        mov byte ptr [rax+0x607],0
        jmp {BASE+MAN_AUTO_PARK_RELEASE+7}
    hold_brake:
        {restore}
        pop r11
        popfq
        jmp {BASE+0x745D8CE}
    """,{"state":state},MAN_AUTO_PARK_RELEASE,extra_stack=stack)
    jump(MAN_AUTO_PARK_RELEASE,"c6800706000000",route)

def man_tick(compare,*,state,phase,gameplay,imports,drawbar_pto=False,allow_legacy_drawbar=False,
             truck_hooklift=False,body_exchange=False):
    refs = {
        "man_state":state,
        "man_notify_state":state,
        "man_state_restore":state,
        "man_view":gameplay,
        "man_engine":phase+0x180,
        "man_status_import":imports["GroundworkHookliftPtoView"],
        "man_foreground":imports["GetForegroundWindow"],
        "man_window_pid":imports["GetWindowThreadProcessId"],
        "man_process":imports["GetCurrentProcessId"],
    }
    drawbar_candidate = ""
    drawbar_present = ""
    drawbar_assign = ""
    drawbar_clear = ""
    drawbar_keyboard = ""
    drawbar_request = ""
    drawbar_offer = ""
    drawbar_selection = ""
    drawbar_phase = ""
    drawbar_close = ""
    if drawbar_pto:
        # The Equipment publisher runs after the solver. Only its current-frame
        # drawbar validation can advertise a hydraulic control surface.
        refs["man_get_key"] = imports["GetAsyncKeyState"]
        refs["man_key_state"] = state
        drawbar_candidate = f"""
            xor r8d,r8d
            cmp byte ptr [r11+{DRAWBAR_READY}],1
            jne man_check_targets
            cmp qword ptr [r11+{DRAWBAR_READY_WORLD}],rcx
            jne man_check_targets
            mov r9,qword ptr [rcx+{SIMULATION_FRAME}]
            cmp qword ptr [r11+{DRAWBAR_READY_FRAME}],r9
            jne man_check_targets
            mov r8,qword ptr [r11+{DRAWBAR_READY_RECORD}]
            test r8,r8
            jz man_check_targets
            mov r9,qword ptr [rcx+0x29f8]
            sub r8,r9
            jb man_drawbar_missing
            imul r9,qword ptr [rcx+0x2a00],0x238
            cmp r8,r9
            jae man_drawbar_missing
            mov r8,qword ptr [r11+{DRAWBAR_READY_RECORD}]
            cmp qword ptr [r8],1
            jne man_drawbar_missing
            cmp qword ptr [r8+8],rdx
            jne man_drawbar_missing
            cmp byte ptr [r8+0x230],1
            jne man_drawbar_missing
            cmp byte ptr [r8+0x232],2
            jne man_drawbar_missing
            {matching(compare,'r8',0x48,0x50,'r9',drawbar_ids(allow_legacy_drawbar),
                      'man_check_targets','man_drawbar_missing','drawbar_tick_id')}
        man_drawbar_missing:
            xor r8d,r8d
        man_check_targets:
            mov r9,r8
            or r9,r10
            {'jz man_displaced' if not truck_hooklift else ''}
        """
        drawbar_present = f"""
            cmp qword ptr [r11+{MAN_DRAG}],r8
            jne man_changed
        """
        drawbar_assign = f"""
            mov qword ptr [r11+{MAN_DRAG}],r8
            xor r9d,r9d
            test r10,r10
            setz r9b
            mov byte ptr [r11+{MAN_TARGET}],r9b
            mov byte ptr [r11+{MAN_SWITCH_KEY}],0
        """
        drawbar_clear = f"""
            mov qword ptr [r11+{MAN_DRAG}],0
            mov byte ptr [r11+{MAN_SWITCH_KEY}],0
        """
        drawbar_keyboard = f"""
            cmp qword ptr [r11+{MAN_BODY}],0
            je man_clear_switch_key
            cmp qword ptr [r11+{MAN_DRAG}],0
            je man_clear_switch_key
            mov ecx,0x76
            lea rax,[rip+man_get_key]
            call qword ptr [rax]
            lea r11,[rip+man_key_state]
            shr ax,15
            mov dl,byte ptr [r11+{MAN_SWITCH_KEY}]
            mov byte ptr [r11+{MAN_SWITCH_KEY}],al
            test al,al
            jz man_process_request
            test dl,dl
            jnz man_process_request
            cmp byte ptr [r11+{MAN_POWER}],1
            jne man_process_request
            {f'cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}; je man_process_request' if truck_hooklift else ''}
            xor byte ptr [r11+{MAN_TARGET}],1
            mov byte ptr [r11+{MAN_NEUTRAL}],0
            mov dword ptr [r11+{MAN_AXIS}],0
            jmp man_process_request
        man_clear_switch_key:
            mov byte ptr [r11+{MAN_SWITCH_KEY}],0
        man_process_request:
        """
        drawbar_request = f"""
            cmp byte ptr [r11+{REQUEST_ACTION}],{SELECT_DRAWBAR_PTO}
            je man_select_drawbar
            cmp byte ptr [r11+{REQUEST_ACTION}],{SELECT_TRUCK_PTO}
            je man_select_truck
        """
        drawbar_selection = f"""
        man_select_drawbar:
            cmp qword ptr [r11+{MAN_DRAG}],0
            je man_offer
            mov al,{TARGET_DRAWBAR}
            jmp man_switch_target
        man_select_truck:
            cmp qword ptr [r11+{MAN_BODY}],0
            je man_offer
            cmp dword ptr [r11+{HOOK_PHASE}],0
            jne man_offer
            mov al,{TARGET_TRUCK}
        man_switch_target:
            cmp byte ptr [r11+{MAN_POWER}],1
            jne man_offer
            cmp byte ptr [r11+{MAN_TARGET}],al
            je man_offer
            mov byte ptr [r11+{MAN_TARGET}],al
            mov byte ptr [r11+{MAN_NEUTRAL}],0
            mov dword ptr [r11+{MAN_AXIS}],0
            jmp man_offer
        """
        drawbar_offer = f"""
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_DRAWBAR}
            je man_offer_truck
            cmp qword ptr [r11+{MAN_DRAG}],0
            je man_chosen
            mov byte ptr [r11+{OFFER_STEERING}],{SELECT_DRAWBAR_PTO}
            jmp man_chosen
        man_offer_truck:
            cmp qword ptr [r11+{MAN_BODY}],0
            je man_chosen
            mov byte ptr [r11+{OFFER_STEERING}],{SELECT_TRUCK_PTO}
        man_chosen:
            cmp qword ptr [r11+{MAN_DRAG}],0
            jne man_keep_circuit
            cmp qword ptr [r11+{MAN_BODY}],0
            je man_keep_circuit
            cmp dword ptr [r11+{HOOK_PHASE}],0
            jne man_keep_circuit
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}
            jne man_tip_circuit
            mov byte ptr [r11+{OFFER_STEERING}],{SELECT_TRUCK_PTO}
            jmp man_keep_circuit
        man_tip_circuit:
            mov rax,[r11+{MAN_ACTOR}]
            cmp dword ptr [rax+0x5e4],0x3a83126f
            ja man_keep_circuit
            mov byte ptr [r11+{OFFER_STEERING}],{ENGAGE_TRUCK_HOOKLIFT}
        man_keep_circuit:
        """
        # Drawbar travel is stored from stowed to grounded. The panel reads
        # travel in the same raising direction as the truck tipper.
        drawbar_phase = f"""
            jmp man_travel
        man_drag_phase:
            mov ecx,{PROFILE_DRAWBAR|2}
            mov byte ptr [r11+{MAN_PANEL}],2
            mov edx,dword ptr [r11+{DRAWBAR_PHASE}]
            cmp edx,0x3f800000
            ja man_drag_idle
            movd xmm1,edx
            mov eax,0x3f800000
            movd xmm0,eax
            subss xmm0,xmm1
            movd edx,xmm0
            jmp man_travel
        man_drag_idle:
            xor edx,edx
        """
        drawbar_close = f"""
            cmp byte ptr [r11+{MAN_PANEL}],2
            jne man_clear_panel
            mov ecx,{PROFILE_DRAWBAR}
        man_clear_panel:
        """
    else:
        drawbar_candidate = """
            test r10,r10
            jz man_displaced
        """
    hook_request = ""
    hook_offer = ""
    hook_panel = ""
    hook_reset = hook_key = hook_body_request = hook_body_offer = ""
    primary_gate = hook_settle = hook_change = ""
    primary_offer = "mov byte ptr [r11+{0}],5".format(OFFER_PRIMARY)
    if body_exchange:
        refs["man_body_engine"] = refs["man_body_hint"] = refs["man_body_blocker"] = phase+0x180
        hook_reset = f"""
            lea r10,[rip+man_body_engine]
            xor eax,eax
            xchg dword ptr [r10+{HOOK_KEY_MAILBOX}],eax
            mov dword ptr [rsp+0x6c],eax
            mov dword ptr [r10+{HOOK_OFFER_HINT}],0
            mov dword ptr [r10+{HOOK_BLOCKER_HINT}],0
        """
        body_fresh = f"""
            cmp byte ptr [r11+{MAN_POWER}],1
            jne man_offer
            cmp al,4
            ja require_truck_target
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_DRAWBAR}
            jne man_offer
            jmp check_body_world
        require_truck_target:
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}
            jne man_offer
        check_body_world:
            cmp rcx,qword ptr [r11+{HOOK_BODY_WORLD}]
            jne man_offer
            mov r10,qword ptr [rcx+{SIMULATION_FRAME}]
            sub r10,qword ptr [r11+{HOOK_BODY_TICK}]
            cmp r10,1
            ja man_offer
            cmp al,byte ptr [r11+{HOOK_BODY_OFFER}]
            jne man_offer
            cmp qword ptr [r11+{HOOK_BODY_KEY}],0
            je man_offer
        """
        hook_key = f"""
            cmp byte ptr [r11+{REQUEST_ACTION}],0
            jne check_equipment_request
            cmp byte ptr [r11+{REQUEST_WHEEL}],0
            jne man_offer
            mov eax,dword ptr [rsp+0x6c]
            cmp eax,7
            je fresh_hook_body
            cmp eax,8
            je fresh_hook_body
            jmp man_offer
        check_equipment_request:
        """
        hook_body_request = f"""
            mov al,byte ptr [r11+{REQUEST_ACTION}]
            cmp al,3
            je menu_hook_body
            cmp al,4
            je menu_hook_body
            cmp al,7
            je menu_hook_body
            cmp al,8
            jne check_non_hook_body_request
        menu_hook_body:
            mov r10,qword ptr [r11+{REQUEST_MENU_HOOK_BODY_KEY}]
            cmp r10,qword ptr [r11+{HOOK_BODY_KEY}]
            jne man_offer
        fresh_hook_body:
            {body_fresh}
            mov qword ptr [r11+{HOOK_BODY_REQUEST_WORLD}],rcx
            mov r10,qword ptr [r11+{HOOK_BODY_KEY}]
            mov qword ptr [r11+{HOOK_BODY_REQUEST_KEY}],r10
            mov r10,qword ptr [rcx+{SIMULATION_FRAME}]
            mov qword ptr [r11+{HOOK_BODY_REQUEST_TICK}],r10
            mov byte ptr [r11+{HOOK_BODY_REQUEST}],al
            jmp man_offer
        check_non_hook_body_request:
        """
        hook_body_offer = f"""
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_DRAWBAR}
            je check_body_offer
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}
            jne keep_regular_hook_offer
            mov rcx,qword ptr [r11+{MAN_WORLD}]
            test rcx,rcx
            jz skip_hook_blocker
            cmp rcx,qword ptr [r11+{HOOK_BODY_WORLD}]
            jne skip_hook_blocker
            mov rax,qword ptr [rcx+{SIMULATION_FRAME}]
            sub rax,qword ptr [r11+{HOOK_BODY_TICK}]
            cmp rax,1
            ja skip_hook_blocker
            movzx eax,byte ptr [r11+{HOOK_BODY_HINT}]
            lea r10,[rip+man_body_blocker]
            mov dword ptr [r10+{HOOK_BLOCKER_HINT}],eax
        skip_hook_blocker:
        check_body_offer:
            mov rcx,qword ptr [r11+{MAN_WORLD}]
            cmp rcx,qword ptr [r11+{HOOK_BODY_WORLD}]
            jne keep_regular_hook_offer
            mov r10,qword ptr [rcx+{SIMULATION_FRAME}]
            sub r10,qword ptr [r11+{HOOK_BODY_TICK}]
            cmp r10,1
            ja keep_regular_hook_offer
            cmp qword ptr [r11+{HOOK_BODY_KEY}],0
            je keep_regular_hook_offer
            movzx eax,byte ptr [r11+{HOOK_BODY_OFFER}]
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_DRAWBAR}
            jne truck_body_offer
            cmp al,3
            je publish_drawbar_offer
            cmp al,4
            jne keep_regular_hook_offer
        publish_drawbar_offer:
            mov byte ptr [r11+{OFFER_STEERING}],al
            jmp keep_regular_hook_offer
        truck_body_offer:
            cmp al,7
            je publish_hook_offer
            cmp al,8
            jne keep_regular_hook_offer
        publish_hook_offer:
            mov byte ptr [r11+{OFFER_STEERING}],al
            lea r10,[rip+man_body_hint]
            mov dword ptr [r10+{HOOK_OFFER_HINT}],eax
        keep_regular_hook_offer:
        """
    empty_bed = ""
    if truck_hooklift:
        # An owned hook body can briefly tug the parked chassis. Stop the
        # actuator during the impulse but keep the selected valve engaged.
        hook_settle = f"""
            jbe man_still
            cmp eax,0x40400000
            ja man_unparked
            cmp word ptr [r11+{MAN_POWER}],0x0201
            jne man_unparked
            cmp qword ptr [r11+{HOOK_LINK}],0
            je man_unparked
            mov dword ptr [r11+{MAN_AXIS}],0
            jmp man_offer
        man_still:
        """
        # A lock or grounded release can change the tipper valve's witness
        # without changing the driver or active hydraulic circuit.
        hook_change = f"""
            je man_check_drag
            cmp word ptr [r11+{MAN_POWER}],0x0201
            jne man_changed
            cmp qword ptr [r11+{MAN_OWNER}],rdx
            jne man_changed
            cmp qword ptr [r11+{HOOK_OWNER}],rdx
            jne man_changed
            cmp dword ptr [r11+{HOOK_PHASE}],0x3f800000
            jne man_changed
            mov qword ptr [r11+{MAN_BODY}],r10
        man_check_drag:
        """
        # The stock tip axis can leave the empty K440 bed raised (observed
        # 0.0625). The MAN has no bed until attached. Only clear that residual
        # on a stationary, positively identified empty carrier. The live list
        # includes flatbeds and incoming connections absent from MAN_BODY.
        empty_bed = f"""
            mov rax,qword ptr [r11+{MAN_ACTOR}]
            cmp dword ptr [rax+0x5e4],0
            je bed_checked
            cmp dword ptr [rax+0x5e4],0x3f800000
            ja bed_checked
            mov r8,qword ptr [r11+{MAN_BODY}]
            or r8,qword ptr [r11+{MAN_DRAG}]
            jnz bed_checked
            mov rcx,qword ptr [r11+{MAN_WORLD}]
            mov r8,qword ptr [rcx+0x2a00]
            cmp r8,4096
            ja bed_checked
            mov r9,qword ptr [rcx+0x29f8]
            mov rdx,qword ptr [rcx+0x3178]
        bed_scan:
            test r8,r8
            jz bed_empty
            cmp qword ptr [r9],1
            jne bed_next
            cmp qword ptr [r9+8],rdx
            je bed_checked
        bed_next:
            add r9,0x238
            dec r8
            jmp bed_scan
        bed_empty:
            mov dword ptr [rax+0x5e4],0
        bed_checked:
        """
        # An empty truck only has the hook. Give it the primary PTO sector,
        # leaving the secondary sector available for a nearby drawbar.
        primary_gate = f"""
            mov rax,qword ptr [r11+{MAN_BODY}]
            or rax,qword ptr [r11+{MAN_DRAG}]
            jz start_hook_pto
            mov rax,qword ptr [r11+{HOOK_OWNER}]
            cmp rax,qword ptr [r11+{MAN_OWNER}]
            jne start_normal_pto
            cmp dword ptr [r11+{HOOK_PHASE}],0
            jne start_hook_pto
        start_normal_pto:
        """
        hook_request = f"""
            cmp byte ptr [r11+{REQUEST_ACTION}],{ENGAGE_TRUCK_HOOKLIFT}
            jne check_tip_request
            cmp byte ptr [r11+{MAN_POWER}],1
            jne start_hook_pto
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_TRUCK}
            jne man_offer
        start_hook_pto:
            mov rax,qword ptr [r11+{MAN_ACTOR}]
            cmp dword ptr [rax+0x5e4],0x3c23d70a
            ja man_offer
            mov byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}
            jmp man_start
        check_tip_request:
        """
        # Keep the hitch sector when a tipper or the drawbar is fitted.
        # Hooklift PTO is still available after engaging PTO.
        hook_offer = f"""
            cmp byte ptr [r11+{OFFER_STEERING}],1
            je man_panel_stop
            cmp byte ptr [r11+{OFFER_STEERING}],2
            je man_panel_stop
            mov rax,qword ptr [r11+{MAN_BODY}]
            or rax,qword ptr [r11+{MAN_DRAG}]
            jz man_panel_stop
            mov rax,qword ptr [r11+{MAN_ACTOR}]
            cmp dword ptr [rax+0x5e4],0x3c23d70a
            ja man_panel_stop
            mov byte ptr [r11+{OFFER_STEERING}],{ENGAGE_TRUCK_HOOKLIFT}
        """
        hook_panel = f"""
            cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}
            jne normal_travel
            mov ecx,{0x402 if body_exchange else 2}
            mov byte ptr [r11+{MAN_PANEL}],1
            mov edx,dword ptr [r11+{HOOK_PHASE}]
            jmp man_travel
        normal_travel:
        """
    return f"""
        {hook_reset}
        lea r11,[rip+man_state]
        cmp qword ptr [r11+0x40],0
        jne man_displaced
        lea r10,[rip+man_view]
        cmp word ptr [r10+16],0
        jne man_displaced
        mov rcx,qword ptr [rbp+0x6cc8]
        test rcx,rcx
        jz man_displaced
        cmp byte ptr [rcx+0x100c],0
        jne man_displaced
        mov rdx,qword ptr [rcx+0x3178]
        cmp rdx,qword ptr [rcx+0x2e58]
        jae man_displaced
        mov rax,qword ptr [rcx+0x2e50]
        test rax,rax
        jz man_displaced
        imul r8,rdx,0x620
        add rax,r8
        cmp byte ptr [rax+0x616],9
        jne man_displaced
        cmp byte ptr [rax+0x604],0
        jne man_displaced
        bt qword ptr [rax],63
        jc man_displaced
        cmp qword ptr [rax+0x10],{len(MAN_ID)}
        jne man_displaced
        mov r10,qword ptr [rax+8]
        test r10,r10
        jz man_displaced
        {compare('r10',MAN_ID,'man_displaced')}
        mov r8,qword ptr [rcx+0x2a00]
        mov r9,qword ptr [rcx+0x29f8]
        test r9,r9
        jz man_displaced
        xor r10d,r10d
    man_find_body:
        test r8,r8
        jz man_found_body
        cmp qword ptr [r9],1
        jne man_next_body
        cmp qword ptr [r9+8],rdx
        jne man_next_body
        cmp byte ptr [r9+0x230],0
        jne man_next_body
        {'cmp byte ptr [r9+0x232],2; jne man_next_body' if not truck_hooklift else 'movzx ecx, byte ptr [r9+0x232]; sub ecx,2; cmp ecx,3; ja man_next_body'}
        {matching(compare,'r9',0x48,0x50,'rcx',(TIPPER_ID,TIPPER_PREFIX),'tick_tipper','man_next_body','tick_tipper_id')}
    tick_tipper:
        test r10,r10
        jnz man_displaced
        mov r10,r9
    man_next_body:
        add r9,0x238
        dec r8
        jmp man_find_body
    man_found_body:
        mov rcx,qword ptr [rbp+0x6cc8]
        {drawbar_candidate}
        inc rdx
        mov qword ptr [r11+{MAN_WORLD}],rcx
        cmp qword ptr [r11+{MAN_ACTOR}],rax
        jne man_changed
        cmp qword ptr [r11+{MAN_BODY}],r10
        {hook_change or 'jne man_changed'}
        {drawbar_present}
        cmp qword ptr [r11+{MAN_OWNER}],rdx
        je man_eligible
    man_changed:
        mov dword ptr [r11+{MAN_POWER}],0
        mov dword ptr [r11+{MAN_AXIS}],0
        mov qword ptr [r11+{MAN_WORLD}],rcx
        mov qword ptr [r11+{MAN_ACTOR}],rax
        mov qword ptr [r11+{MAN_BODY}],r10
        mov qword ptr [r11+{MAN_OWNER}],rdx
        {drawbar_assign}
    man_eligible:
        mov al,byte ptr [r11+{OFFER_PRIMARY}]
        cmp al,1
        je man_keep_hitch
        cmp al,2
        jne man_focus_check
    man_keep_hitch:
        mov byte ptr [r11+{OFFER_STEERING}],al
    man_focus_check:
        lea rax,[rip+man_foreground]
        call qword ptr [rax]
        test rax,rax
        jz man_unfocused
        mov rcx,rax
        lea rdx,[rsp+0x68]
        mov dword ptr [rdx],0
        lea rax,[rip+man_window_pid]
        call qword ptr [rax]
        test eax,eax
        jz man_unfocused
        lea rax,[rip+man_process]
        call qword ptr [rax]
        cmp eax,dword ptr [rsp+0x68]
        jne man_unfocused
        lea r11,[rip+man_notify_state]
        mov byte ptr [r11+{MAN_FOCUS}],1
        mov rax,qword ptr [r11+{MAN_ACTOR}]
        cmp byte ptr [r11+{MAN_POWER}],0
        je man_stationary_check
        cmp byte ptr [rax+0x607],1
        jne man_unparked
    man_stationary_check:
        mov eax,dword ptr [rax+0x5b4]
        and eax,0x7fffffff
        cmp eax,0x3d75c28f
        {hook_settle or 'ja man_unparked'}
        {empty_bed}
        {drawbar_keyboard}
        mov rcx,qword ptr [r11+{MAN_WORLD}]
        mov rdx,qword ptr [r11+{MAN_OWNER}]
        mov qword ptr [r11+{OFFER_WORLD}],rcx
        mov qword ptr [r11+{OFFER_VEHICLE}],rdx
        {hook_key}
        {request_scope('rcx','rax','man_offer','man_matching_request')}
        cmp qword ptr [r11+{REQUEST_VEHICLE}],rdx
        jne man_offer
        {hook_body_request}
        cmp byte ptr [r11+{REQUEST_ACTION}],6
        je man_stop
        {drawbar_request}
        {hook_request}
        cmp byte ptr [r11+{REQUEST_ACTION}],5
        jne man_offer
        cmp byte ptr [r11+{MAN_POWER}],0
        jne man_offer
        {primary_gate}
        {f'cmp byte ptr [r11+{MAN_TARGET}],{TARGET_HOOKLIFT}; jne man_start; mov byte ptr [r11+{MAN_TARGET}],{TARGET_TRUCK}' if truck_hooklift else ''}
    man_start:
        mov rax,qword ptr [r11+{MAN_ACTOR}]
        mov byte ptr [rax+0x607],1
        mov byte ptr [r11+{MAN_POWER}],1
        mov byte ptr [r11+{MAN_NEUTRAL}],0
        mov dword ptr [r11+{MAN_AXIS}],0
        jmp man_offer
    man_stop:
        mov byte ptr [r11+{MAN_POWER}],0
        mov byte ptr [r11+{MAN_NEUTRAL}],0
        mov dword ptr [r11+{MAN_AXIS}],0
        jmp man_offer
        {drawbar_selection}
    man_offer:
        mov byte ptr [r11+{REQUEST_ACTION}],0
        {primary_offer}
        cmp byte ptr [r11+{MAN_POWER}],1
        je man_powered
        {hook_offer}
        jmp man_panel_stop
    man_powered:
        mov byte ptr [r11+{OFFER_PRIMARY}],6
        {drawbar_offer}
        {hook_body_offer}
        mov rax,qword ptr [r11+{MAN_ACTOR}]
        mov qword ptr [r11+0x48],rax
        {hook_panel}
        {f'cmp byte ptr [r11+{MAN_TARGET}],{TARGET_DRAWBAR}; je man_drag_phase' if drawbar_pto else ''}
        mov ecx,{PROFILE_TIP_ONLY|2}
        mov byte ptr [r11+{MAN_PANEL}],1
        mov edx,dword ptr [rax+0x5e4]
        cmp edx,0x3f800000
        jbe man_travel
        xor edx,edx
        {drawbar_phase}
    man_travel:
        movd xmm0,edx
        mulss xmm0,dword ptr [rip+man_permille]
        cvtss2si edx,xmm0
        xor r8d,r8d
        mov eax,dword ptr [r11+{MAN_AXIS}]
        test eax,eax
        je man_post
        mov r8d,-1
        jg man_post
        mov r8d,1
        jmp man_post
    man_unfocused:
        lea r11,[rip+man_state_restore]
        mov byte ptr [r11+{MAN_FOCUS}],0
    man_unparked:
        mov byte ptr [r11+{MAN_POWER}],0
        mov byte ptr [r11+{MAN_NEUTRAL}],0
        mov dword ptr [r11+{MAN_AXIS}],0
        mov byte ptr [r11+{REQUEST_ACTION}],0
        jmp man_panel_stop
    man_displaced:
        mov qword ptr [r11+{MAN_WORLD}],0
        mov qword ptr [r11+{MAN_ACTOR}],0
        mov qword ptr [r11+{MAN_BODY}],0
        mov qword ptr [r11+{MAN_OWNER}],0
        {drawbar_clear}
        mov dword ptr [r11+{MAN_POWER}],0
        mov dword ptr [r11+{MAN_AXIS}],0
        mov byte ptr [r11+{REQUEST_ACTION}],0
    man_panel_stop:
        cmp byte ptr [r11+{MAN_PANEL}],0
        je man_finish
        mov ecx,{PROFILE_TIP_ONLY}
        {drawbar_close}
        mov byte ptr [r11+{MAN_PANEL}],0
        xor edx,edx
        xor r8d,r8d
    man_post:
        mov r9,qword ptr [rbp+0x6cc8]
        lea rax,[rip+man_engine]
        mov qword ptr [rsp+0x20],rax
        lea rax,[rip+man_status_import]
        call qword ptr [rax]
        jmp man_finish
    man_permille: .float 1000.0
    """,refs
