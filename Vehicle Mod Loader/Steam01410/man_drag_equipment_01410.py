"""Native Groundwork 0.1.4.10 Equipment dial adapter.

A game-thread publisher owns the current vehicle's offers. The dial snapshots
those offers when opened and enqueues one validated request when the player
releases the selected sector. A game-thread consumer applies the request and
acknowledges it by clearing REQUEST_ACTION.
"""
from dataclasses import dataclass
from struct import pack

BASE = 0x140000000
VERSION = 1
STATE_SIZE = 0x198
MENU_HOOK_BODY_KEY = 0x168
REQUEST_MENU_HOOK_BODY_KEY = 0x170
HOOK_BODY_KEY = 0x138
# The simulation publishes an identity for the separate UI snapshot.
OFFER_IDENTITY = 0xB8
OFFER_FRAME = 0xC0
MENU_IDENTITY = 0xC8
REQUEST_IDENTITY = 0xD0
REQUEST_FRAME = 0xD8
OFFER_WHEEL = 0xF0
MENU_WHEEL = 0xF1
REQUEST_WHEEL = 0xF2
OFFER_WORLD = 0x00
OFFER_VEHICLE = 0x08
OFFER_PRIMARY = 0x10
OFFER_STEERING = 0x11
MENU_POINTER = 0x18
MENU_PRIMARY = 0x20
MENU_STEERING = 0x21
REQUEST_WORLD = 0x28
REQUEST_VEHICLE = 0x30
REQUEST_ACTION = 0x38

SELECT_DRAWBAR_PTO = 11
SELECT_TRUCK_PTO = 12
ENGAGE_TRUCK_HOOKLIFT = 13

WORLD_SLOT = 0x2B30
VEHICLE_INDEX = 0x3178
VEHICLE_COUNT = 0x2E58
VEHICLES = 0x2E50
SIMULATION_FRAME = 0x3168
ON_FOOT = 0x100C

OPEN_SITES = (
    (0x4925ED1, "890141c6401d01", "r8",
     "mov dword ptr [rcx],eax; mov byte ptr [r8+0x1d],1"),
    (0x492AF43, "41c6451e01", "r13", "mov byte ptr [r13+0x1e],1"),
)
DISPATCH_SITE = 0x4938DC8
DISPATCH_ORIGINAL = "80791901752380791800741d"
NATIVE_SECONDARY = 0x4938DD4
NATIVE_ROPE = 0x4938DF1
NATIVE_DISMISS = 0x4938DBD
DISMISS_ORIGINAL = "c6411c004883c428"
WHEEL_DISPATCH = 0x4938D5B
WHEEL_ORIGINAL = "4883c6584889cf"

@dataclass(frozen=True)
class Action:
    value: int
    title: bytes
    hint: bytes

PRIMARY = (
    Action(1, b"HITCH DRAWBAR", b"LINE UP THE DRAWBAR AND PARK"),
    Action(2, b"UNHITCH DRAWBAR", b"RELEASE THE DRAWBAR FROM THE TRUCK"),
    Action(3, b"CONNECT TRAILER FLATBED", b"ALIGN THE LOWERED HOOK WITH THE PICKUP BAR"),
    Action(4, b"RELEASE TRAILER FLATBED", b"RELEASE THE GROUNDED FLATBED"),
    Action(5, b"ENGAGE PTO", b"OPEN THE PTO CONTROLS"),
    Action(6, b"STOP PTO", b"CLOSE PTO AND RETURN TO DRIVING"),
    Action(7, b"ATTACH BODY", b"ENGAGE THE ALIGNED BODY"),
    Action(8, b"RELEASE BODY", b"RELEASE THE GROUNDED BODY"),
)
STEERING = (
    Action(9, b"LOCK TRAILER STEERING", b"HOLD THE TRAILER WHEELS STRAIGHT"),
    Action(10, b"UNLOCK TRAILER STEERING", b"ALLOW THE TRAILER WHEELS TO SELF-STEER"),
)
PTO_TARGETS = (
    Action(SELECT_DRAWBAR_PTO, b"CONTROL DRAWBAR", b"SWITCH THE PTO TO THE HITCHED DRAWBAR"),
    Action(SELECT_TRUCK_PTO, b"TIPPER PTO", b"RIGHT TO TIP, LEFT TO LOWER"),
    Action(ENGAGE_TRUCK_HOOKLIFT, b"HOOKLIFT PTO", b"LEFT TO LOWER, RIGHT TO LOAD"),
)
SECONDARY = PRIMARY[:4] + PRIMARY[-2:] + STEERING + PTO_TARGETS
CRANE_MODES = (
    Action(16, b"DRIVING", b"CARRIER DRIVE AND STEERING"),
    Action(17, b"OUTRIGGERS", b"EXTEND THE BEAMS AND LOWER THE FEET"),
    Action(18, b"BOOM", b"SLEW OR LUFF THE BOOM"),
    Action(19, b"HOIST", b"TELESCOPE THE BOOM OR MOVE THE HOOK"),
)

PUSH = "pushfq; push r10; push r11; push rax; push rdx; push r9"
POP = "pop r9; pop rdx; pop rax; pop r11; pop r10; popfq"
SAVED_STATE = (9, 48)

def offer_bytes(world, vehicle_index, primary=0, steering=0):
    """Serialise the publishable prefix. Vehicle indices are zero based."""
    if primary not in (0, *(action.value for action in PRIMARY)):
        raise ValueError("Unknown Equipment action")
    if steering not in (0, *(action.value for action in SECONDARY)):
        raise ValueError("Unknown steering action")
    if not world and (primary or steering):
        raise ValueError("An Equipment offer requires an active world")
    return pack("<QQBB",world,vehicle_index+1 if world else 0,primary,steering)

def driver_identity(label, miss):
    # r10 is the current world, rax its validated zero-based machine slot.
    # Include the type and bounded authored ID without retaining a cross-thread pointer.
    return f"""
        mov rdx,qword ptr [r10+{VEHICLES}]
        test rdx,rdx
        jz {miss}
        imul rax,rax,0x620
        add rdx,rax
        movzx eax,byte ptr [rdx+0x616]
        or eax,0x811c9d00
        mov r9,qword ptr [rdx+0x10]
        cmp r9,128
        ja {miss}
        test r9,r9
        jz {label}_ready
        mov rdx,qword ptr [rdx+8]
        test rdx,rdx
        jz {miss}
    {label}_byte:
        movzx r10d,byte ptr [rdx]
        xor eax,r10d
        imul eax,eax,0x01000193
        inc rdx
        dec r9
        jnz {label}_byte
    {label}_ready:
        bts rax,32
    """


def request_scope(world, scratch, miss, label):
    # The native worker rotates its world buffer. A fresh request remains tied
    # to the selected vehicle, even when the worker reads a different buffer.
    return f"""
        cmp qword ptr [r11+{REQUEST_WORLD}],{world}
        je {label}
        mov {scratch},qword ptr [r11+{REQUEST_IDENTITY}]
        test {scratch},{scratch}
        jz {miss}
        cmp {scratch},qword ptr [r11+{OFFER_IDENTITY}]
        jne {miss}
        mov {scratch},qword ptr [{world}+{SIMULATION_FRAME}]
        sub {scratch},qword ptr [r11+{REQUEST_FRAME}]
        cmp {scratch},4
        ja {miss}
    {label}:
    """


def match_driver(miss, label="dial_driver"):
    return f"""
        mov r10,qword ptr [rbp+{WORLD_SLOT}]
        test r10,r10
        jz {miss}
        cmp qword ptr [r11+{OFFER_WORLD}],0
        je {miss}
        cmp byte ptr [r10+{ON_FOOT}],0
        jne {miss}
        mov rax,qword ptr [r10+{VEHICLE_INDEX}]
        cmp rax,qword ptr [r10+{VEHICLE_COUNT}]
        jae {miss}
        inc rax
        cmp rax,qword ptr [r11+{OFFER_VEHICLE}]
        jne {miss}
        cmp r10,qword ptr [r11+{OFFER_WORLD}]
        je {label}_matches
        mov rdx,qword ptr [r10+{SIMULATION_FRAME}]
        sub rdx,qword ptr [r11+{OFFER_FRAME}]
        add rdx,4
        cmp rdx,8
        ja {miss}
        dec rax
        {driver_identity(label, miss)}
        cmp rax,qword ptr [r11+{OFFER_IDENTITY}]
        jne {miss}
    {label}_matches:
    """

def install_equipment(machine, jump, state, *, crane_state=None):
    refs = {"state": state}
    open_refs = {}
    crane_choices = CRANE_MODES if crane_state is not None else ()
    crane_open = ""
    crane_actions = ""
    crane_primary = ""
    if crane_state is not None:
        refs["crane_state"] = crane_state
        open_refs["ordinary_menu_state"] = state
        crane_open = f"""
            mov qword ptr [r11+{MENU_POINTER}],0
            lea r11,[rip+crane_state]
            mov qword ptr [r11+{MENU_POINTER}],0
            {match_driver('ordinary_menu', 'crane_open')}
            jmp menu_found
        ordinary_menu:
            lea r11,[rip+ordinary_menu_state]
        menu_found:
        """
        crane_primary = f"""
            cmp al,{CRANE_MODES[0].value}
            jb steering
            cmp al,{CRANE_MODES[-1].value}
            jbe show_primary
            jmp steering
        """
        crane_actions = f"""
            cmp al,{CRANE_MODES[0].value}
            jb finish
            cmp al,{CRANE_MODES[-1].value}
            jbe show_secondary
        """
        dismiss = machine(f"""
            pushfq
            push r11
            lea r11,[rip+crane_state]
            cmp qword ptr [r11+{MENU_POINTER}],rcx
            jne restore_dismiss
            mov qword ptr [r11+{MENU_POINTER}],0
        restore_dismiss:
            pop r11
            popfq
            mov byte ptr [rcx+0x1c],0
            add rsp,0x28
            jmp {BASE+NATIVE_DISMISS+len(bytes.fromhex(DISMISS_ORIGINAL))}
        """, {"crane_state": crane_state}, NATIVE_DISMISS, extra_stack=(3,16))
        jump(NATIVE_DISMISS, DISMISS_ORIGINAL, dismiss)

    def equipment_for_menu(menu):
        if crane_state is None:
            return "lea r11,[rip+state]"
        return f"""
            lea r11,[rip+crane_state]
            cmp qword ptr [r11+{MENU_POINTER}],{menu}
            je menu_state_found
            lea r11,[rip+state]
        menu_state_found:
        """

    for site, original, menu, replay in OPEN_SITES:
        branch = machine(f"""
            {PUSH}
            lea r11,[rip+state]
            {crane_open}
            mov qword ptr [r11+{MENU_POINTER}],{menu}
            mov word ptr [r11+{MENU_PRIMARY}],0
            mov byte ptr [r11+{MENU_WHEEL}],0
            mov qword ptr [r11+{MENU_HOOK_BODY_KEY}],0
            cmp byte ptr [{menu}+0x14],1
            jne finish
            {match_driver('finish')}
            mov rax,qword ptr [r11+{OFFER_IDENTITY}]
            mov qword ptr [r11+{MENU_IDENTITY}],rax
            mov rax,qword ptr [r11+{HOOK_BODY_KEY}]
            mov qword ptr [r11+{MENU_HOOK_BODY_KEY}],rax
            mov al,byte ptr [r11+{OFFER_WHEEL}]
            test al,al
            jz regular_offers
            mov byte ptr [r11+{MENU_WHEEL}],al
            mov byte ptr [{menu}+0x1a],1
        regular_offers:
            mov al,byte ptr [r11+{OFFER_PRIMARY}]
            test al,al
            jz steering
            cmp al,{PRIMARY[-1].value}
            jbe show_primary
            {crane_primary}
            jmp steering
        show_primary:
            mov byte ptr [r11+{MENU_PRIMARY}],al
            mov byte ptr [{menu}+0x16],1
        steering:
            mov al,byte ptr [r11+{OFFER_STEERING}]
            test al,al
            jz finish
            cmp al,4
            jbe show_secondary
            cmp al,7
            je show_secondary
            cmp al,8
            je show_secondary
            cmp al,{STEERING[0].value}
            jb finish
            cmp al,{SECONDARY[-1].value}
            jbe show_secondary
            {crane_actions}
            jmp finish
        show_secondary:
            mov byte ptr [r11+{MENU_STEERING}],al
            mov byte ptr [{menu}+0x18],1
        finish:
            {POP}
            {replay}
            jmp {BASE+site+len(bytes.fromhex(original))}
        """, refs | open_refs, site, extra_stack=SAVED_STATE)
        jump(site, original, branch)

    for site, original, menu, size, offset, actions, text_field, stock_count, stock_text in (
        (0x3E5A40B,"41be12000000488d05b89f3206","r10","r14d",MENU_WHEEL,STEERING,"title",18,0xA1843D0),
        (0x3E5A711,"b923000000488d05629d3206","rax","ecx",MENU_WHEEL,STEERING,"hint",35,0xA18447F),
        (0x3E5A90A,"41be0f000000488d05aa9a3206","r10","r14d",MENU_STEERING,SECONDARY,"title",15,0xA1843C1),
        (0x3E5A929,"b90d000000488d053d9b3206","rax","ecx",MENU_STEERING,SECONDARY,"hint",13,0xA184472),
        (0x3E5A941,"41be0c000000488d05679a3206","r10","r14d",MENU_PRIMARY,PRIMARY,"title",12,0xA1843B5),
        (0x3E5A960,"b90b000000488d05fb9a3206","rax","ecx",MENU_PRIMARY,PRIMARY,"hint",11,0xA184467),
    ):
        cases = []
        literal_text = []
        for item in actions + crane_choices:
            label = f"action_{item.value}"
            content = getattr(item, text_field)
            cases.append(f"""
                cmp byte ptr [r11+{offset}],{item.value}
                jne next_{item.value}
                mov {size},{len(content)}
                lea rax,[rip+{label}]
                jmp draw
            next_{item.value}:
            """)
            literal_text.append(f"{label}: .byte {','.join(map(str,content))}")
        branch = machine(f"""
            pushfq
            push r11
            {equipment_for_menu(menu)}
            cmp qword ptr [r11+{MENU_POINTER}],{menu}
            jne stock
            {''.join(cases)}
        stock:
            mov {size},{stock_count}
            lea rax,[rip+stock_text]
        draw:
            pop r11
            popfq
            jmp {BASE+site+len(bytes.fromhex(original))}
            {chr(10).join(literal_text)}
        """, refs | {"stock_text": stock_text}, site, extra_stack=(3,16))
        jump(site, original, branch)

    branch = machine(f"""
        {PUSH}
        {equipment_for_menu("rcx")}
        cmp qword ptr [r11+{MENU_POINTER}],rcx
        jne stock
        cmp byte ptr [rcx+0x19],1
        jne primary
        cmp byte ptr [rcx+0x18],0
        je primary
        cmp byte ptr [r11+{MENU_STEERING}],0
        je stock
        jmp match_selection
    primary:
        cmp byte ptr [rcx+0x17],1
        jne stock
        cmp byte ptr [rcx+0x16],0
        je stock
        cmp byte ptr [r11+{MENU_PRIMARY}],0
        je stock
    match_selection:
        {match_driver('dismiss')}
        mov rax,qword ptr [r11+{OFFER_IDENTITY}]
        cmp rax,qword ptr [r11+{MENU_IDENTITY}]
        jne dismiss
        cmp byte ptr [rcx+0x19],1
        jne check_primary
        cmp byte ptr [rcx+0x18],0
        je check_primary
        mov al,byte ptr [r11+{MENU_STEERING}]
        cmp al,byte ptr [r11+{OFFER_STEERING}]
        jne dismiss
        jmp request
    check_primary:
        mov al,byte ptr [r11+{MENU_PRIMARY}]
        cmp al,byte ptr [r11+{OFFER_PRIMARY}]
        jne dismiss
    request:
        cmp byte ptr [r11+{REQUEST_ACTION}],0
        jne dismiss
        cmp byte ptr [r11+{REQUEST_WHEEL}],0
        jne dismiss
        mov rax,qword ptr [r11+{OFFER_WORLD}]
        mov qword ptr [r11+{REQUEST_WORLD}],rax
        mov rax,qword ptr [r11+{OFFER_IDENTITY}]
        mov qword ptr [r11+{REQUEST_IDENTITY}],rax
        mov rax,qword ptr [r11+{OFFER_FRAME}]
        mov qword ptr [r11+{REQUEST_FRAME}],rax
        mov rax,qword ptr [r11+{OFFER_VEHICLE}]
        mov qword ptr [r11+{REQUEST_VEHICLE}],rax
        cmp byte ptr [rcx+0x19],1
        jne publish_primary
        cmp byte ptr [rcx+0x18],0
        je publish_primary
        mov al,byte ptr [r11+{MENU_STEERING}]
        jmp publish
    publish_primary:
        mov al,byte ptr [r11+{MENU_PRIMARY}]
    publish:
        cmp al,3
        je check_hook_body
        cmp al,4
        je check_hook_body
        cmp al,7
        je check_hook_body
        cmp al,8
        jne enqueue_action
    check_hook_body:
        mov rdx,qword ptr [r11+{MENU_HOOK_BODY_KEY}]
        test rdx,rdx
        jz dismiss
        cmp rdx,qword ptr [r11+{HOOK_BODY_KEY}]
        jne dismiss
        mov qword ptr [r11+{REQUEST_MENU_HOOK_BODY_KEY}],rdx
    enqueue_action:
        mov byte ptr [r11+{REQUEST_ACTION}],al
    dismiss:
        mov qword ptr [r11+{MENU_POINTER}],0
        {POP}
        jmp {BASE+NATIVE_DISMISS}
    stock:
        {POP}
        cmp byte ptr [rcx+0x19],1
        jne {BASE+NATIVE_ROPE}
        cmp byte ptr [rcx+0x18],0
        je {BASE+NATIVE_ROPE}
        jmp {BASE+NATIVE_SECONDARY}
    """, refs, DISPATCH_SITE, extra_stack=SAVED_STATE)
    jump(DISPATCH_SITE, DISPATCH_ORIGINAL, branch)

    wheel = machine(f"""
        {PUSH}
        {equipment_for_menu("rcx")}
        cmp qword ptr [r11+{MENU_POINTER}],rcx
        jne stock
        cmp byte ptr [r11+{MENU_WHEEL}],0
        je stock
        {match_driver('dismiss')}
        mov rax,qword ptr [r11+{OFFER_IDENTITY}]
        cmp rax,qword ptr [r11+{MENU_IDENTITY}]
        jne dismiss
        mov al,byte ptr [r11+{MENU_WHEEL}]
        cmp al,byte ptr [r11+{OFFER_WHEEL}]
        jne dismiss
        cmp byte ptr [r11+{REQUEST_ACTION}],0
        jne dismiss
        cmp byte ptr [r11+{REQUEST_WHEEL}],0
        jne dismiss
        mov rax,qword ptr [r11+{OFFER_WORLD}]
        mov qword ptr [r11+{REQUEST_WORLD}],rax
        mov rax,qword ptr [r11+{OFFER_IDENTITY}]
        mov qword ptr [r11+{REQUEST_IDENTITY}],rax
        mov rax,qword ptr [r11+{OFFER_FRAME}]
        mov qword ptr [r11+{REQUEST_FRAME}],rax
        mov rax,qword ptr [r11+{OFFER_VEHICLE}]
        mov qword ptr [r11+{REQUEST_VEHICLE}],rax
        mov al,byte ptr [r11+{MENU_WHEEL}]
        mov byte ptr [r11+{REQUEST_WHEEL}],al
    dismiss:
        mov qword ptr [r11+{MENU_POINTER}],0
        {POP}
        jmp {BASE+NATIVE_DISMISS}
    stock:
        {POP}
        add rsi,0x58
        mov rdi,rcx
        jmp {BASE+WHEEL_DISPATCH+7}
    """, refs, WHEEL_DISPATCH, extra_stack=SAVED_STATE)
    jump(WHEEL_DISPATCH, WHEEL_ORIGINAL, wheel)
