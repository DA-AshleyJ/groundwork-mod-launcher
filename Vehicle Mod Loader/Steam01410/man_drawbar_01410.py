"""Checked, instance-scoped MAN drawbar hitch adapter for Steam 0.1.4.10."""
from uk_tipper_dealer_01410 import CARGO_BODIES
from man_drag_equipment_01410 import OFFER_FRAME, OFFER_PRIMARY, OFFER_VEHICLE, OFFER_WORLD
from man_drag_equipment_01410 import REQUEST_ACTION, REQUEST_VEHICLE, request_scope

BASE = 0x140000000
MAN_ID = b"runtime-spawn-0-man8"
DRAWBAR_ID = b"man-hooklift-drag-0"
LEGACY_ID = b"runtime-platform-trailer-3"
MOUNTED_BODIES = (b"runtime-low-loader-0",b"runtime-low-loader-1")
TIPPER_PREFIX = b"runtime-man-hooklift-tipper-"
FLATBED_PREFIX = b"runtime-man-hooklift-flatbed-"
DRAWBAR_PREFIX = b"runtime-man-hooklift-drawbar-"
CARGO_PREFIXES = (FLATBED_PREFIX, *(offer.prefix for offer in CARGO_BODIES))
MOUNTED_BODIES += (TIPPER_PREFIX, *CARGO_PREFIXES)
SELECTED_VEC = 0x50
OFFER_HITCH_RECORD = 0x180  # 0x110 belongs to the per-tick hook actuator.
RUNTIME_STATE_SIZE = 0x58

# Verified by the solver wrapper immediately before the Equipment tick.
DRAWBAR_PHASE = 0x8C
DRAWBAR_FLATBED = 0x90
DRAWBAR_READY = 0x98
DRAWBAR_READY_RECORD = 0xA0
DRAWBAR_READY_WORLD = 0xA8
DRAWBAR_READY_FRAME = 0xB0
HITCH_FUNCTION = 0x79120B0
NATIVE_HITCH_ACTION = 0x7598B40
CLASSIFIER = 0x7912148
# Final native drawbar recheck, after candidate ranking and before height/yaw.
# Both stock comparisons read a 1.50 m float; keep it for non-MAN calls.
HITCH_STOCK_RANGE = 0x992E85C
HITCH_RANGE_GATES = (
    (0x7912951, "0f2e1d04bf0102", "xmm3"),
    (0x791297C, "0f2e15d9be0102", "xmm2"),
)
SOCKET_SITE = 0x7918321
SOCKET_STOCK = "f20f100597549503440f28059f549503f30f103da7549503f30f102dcfef9403"


def compare_bytes(register, value, miss):
    return "\n".join(f"cmp byte ptr [{register}+{i}],{byte}\njne {miss}"
                     for i, byte in enumerate(value))


def numbered(compare, pointer, length, scratch, prefix, miss, label):
    """Check a native decimal ID using only the caller's scratch register."""
    return f"""
        cmp {length},{len(prefix)+1}
        jb {miss}
        cmp {length},{len(prefix)+20}
        ja {miss}
        mov {scratch},{pointer}
        test {scratch},{scratch}
        jz {miss}
        {compare(scratch,prefix,miss)}
        add {scratch},{len(prefix)}
    {label}:
        cmp byte ptr [{scratch}],48
        jb {miss}
        cmp byte ptr [{scratch}],57
        ja {miss}
        inc {scratch}
        sub {scratch},{pointer}
        cmp {scratch},{length}
        je {label}_done
        add {scratch},{pointer}
        jmp {label}
    {label}_done:
    """


def matching(compare, record, pointer, length, scratch, names, valid, invalid, namespace):
    check = []
    for index,name in enumerate(names):
        next_name=f"{namespace}_{index}"
        if name in (TIPPER_PREFIX, *CARGO_PREFIXES, DRAWBAR_PREFIX):
            body = numbered(compare, f"qword ptr [{record}+{pointer}]", f"qword ptr [{record}+{length}]", scratch, name, next_name, next_name+"_digit")
            check.append(f"{body}\njmp {valid}\n{next_name}:")
            continue
        check.append(f"""
            cmp qword ptr [{record}+{length}],{len(name)}
            jne {next_name}
            mov {scratch},qword ptr [{record}+{pointer}]
            test {scratch},{scratch}
            jz {invalid}
            {compare(scratch,name,next_name)}
            jmp {valid}
        {next_name}:
        """)
    return "".join(check)+f"\njmp {invalid}\n"


def install_drawbar_classifier(machine,jump,compare,*,state):
    classify=machine(f"""
        cmp r12d,9
        jne stock
        lea r9,[rip+state]
        cmp qword ptr [r9+{SELECTED_VEC}],rcx
        jne stock
        mov r12d,10
    stock:
        mov r9d,0x50c00
        jmp {BASE+CLASSIFIER+6}
    """,{"state":state},CLASSIFIER)
    jump(CLASSIFIER,"41b9000c0500",classify)

    socket=machine(f"""
        pushfq
        push r11
        cmp bl,1
        jne stock
        cmp byte ptr [rdi+0x616],9
        jne stock
        {matching(compare,'rdi',8,16,'r11',(MAN_ID,),'custom','stock','actor')}
    custom:
        lea r11,[rip+authored]
        movsd xmm0,qword ptr [r11]
        movups xmm8,xmmword ptr [r11]
        movss xmm7,dword ptr [r11]
        movss xmm5,dword ptr [r11+4]
        jmp resume
    stock:
        lea r11,[rip+original]
        movsd xmm0,qword ptr [r11]
        movaps xmm8,xmmword ptr [r11+0x10]
        movss xmm7,dword ptr [r11+0x20]
        lea r11,[rip+original_height]
        movss xmm5,dword ptr [r11]
    resume:
        pop r11
        popfq
        jmp {BASE+SOCKET_SITE+len(bytes.fromhex(SOCKET_STOCK))}
    authored: .float 0.69,-4.74,-4.74,0.0
    """,{"original":0xB26D7C0,"original_height":0xB267310},SOCKET_SITE,extra_stack=(3,16))
    jump(SOCKET_SITE,SOCKET_STOCK,socket)

    # Both the copied preview and the live action run the same native final
    # comparison. Override only that scalar, not the actual hitch socket or
    # any other tests, and never write the owner ourselves.
    for site, stock_bytes, separation in HITCH_RANGE_GATES:
        check_range = machine(f"""
            push r10
            push r11
            lea r11,[rip+range_state]
            cmp qword ptr [r11+{SELECTED_VEC}],0
            je stock_range
            cmp byte ptr [rbx+0x616],9
            jne stock_range
            {matching(compare,'rbx',8,16,'r11',(MAN_ID,),
                      'range_record','stock_range','range_actor')}
        range_record:
            lea r10,[rdi+rsi]
            cmp qword ptr [r10],0
            jne stock_range
            cmp byte ptr [r10+0x230],1
            jne stock_range
            {matching(compare,'r10',0x48,0x50,'r11',drawbar_ids(False),
                      'man_range','stock_range','range_trailer')}
        man_range:
            lea r11,[rip+horizontal_m]
            jmp compare_range
        stock_range:
            lea r11,[rip+original_range]
        compare_range:
            ucomiss {separation},dword ptr [r11]
            pop r11
            pop r10
            jmp {BASE+site+len(bytes.fromhex(stock_bytes))}
        horizontal_m: .float 1.0
        """, {"range_state":state,"original_range":HITCH_STOCK_RANGE},
            site, extra_stack=(4,16))
        jump(site, stock_bytes, check_range)


def drawbar_ids(allow_legacy):
    return (DRAWBAR_PREFIX, DRAWBAR_ID, LEGACY_ID) if allow_legacy else (DRAWBAR_PREFIX, DRAWBAR_ID)


def install_native_hitch_action(machine, jump, state, compare, *, allow_legacy):
    """Use the Equipment candidate for the game's bound hitch action."""
    target = machine(f"""
        sub rsp,0x40
        lea r11,[rip+hitch_offer]
        cmp byte ptr [r11+0x80],0
        jne stock
        mov rax,qword ptr [rbp+0xd20]
        test rax,rax
        jz stock
        cmp rax,qword ptr [r11+{OFFER_WORLD}]
        jne stock
        cmp rdx,r9
        jae stock
        cmp rdx,qword ptr [rax+0x3178]
        jne stock
        mov r10,rdx
        inc r10
        cmp r10,qword ptr [r11+{OFFER_VEHICLE}]
        jne stock
        mov r10,qword ptr [rax+0x3168]
        sub r10,qword ptr [r11+{OFFER_FRAME}]
        cmp r10,1
        ja stock
        mov r10,qword ptr [r11+{OFFER_HITCH_RECORD}]
        test r10,r10
        jz stock
        sub r10,qword ptr [rax+0x29f8]
        jb stock
        imul rax,qword ptr [rax+0x2a00],0x238
        cmp r10,rax
        jae stock
        mov r10,qword ptr [r11+{OFFER_HITCH_RECORD}]
        cmp byte ptr [r10+0x230],1
        jne stock
        {matching(compare,'r10',0x48,0x50,'rax',drawbar_ids(allow_legacy),
                  'offered','stock','native_hitch_id')}
    offered:
        mov qword ptr [rsp+0x20],1
        mov qword ptr [rsp+0x28],r10
        mov qword ptr [rsp+0x30],1
        mov qword ptr [rsp+0x38],r11
        lea rcx,[rsp+0x20]
        mov qword ptr [r11+{SELECTED_VEC}],rcx
        call {BASE+HITCH_FUNCTION}
        mov r11,qword ptr [rsp+0x38]
        mov qword ptr [r11+{SELECTED_VEC}],0
        mov qword ptr [r11+{OFFER_HITCH_RECORD}],0
        add rsp,0x40
        jmp {BASE+NATIVE_HITCH_ACTION+5}
    stock:
        # A mounted body may only be released via the grounded hook action.
        # A validated drawbar offer above retains the normal hitch binding.
        cmp qword ptr [r11+0x178],0
        je stock_hitch
        mov rax,[rbp+0xd20]
        test rax,rax
        jz stock_hitch
        cmp rdx,[rax+0x3178]
        jne stock_hitch
        cmp rdx,[rax+0x2e58]
        jae stock_hitch
        mov r10,[rax+0x2e50]
        test r10,r10
        jz stock_hitch
        imul rax,rdx,0x620
        add r10,rax
        cmp r10,[r11+0x60]
        jne stock_hitch
        cmp byte ptr [r10+0x616],9
        jne stock_hitch
        xor eax,eax
        add rsp,0x40
        jmp {BASE+NATIVE_HITCH_ACTION+5}
    stock_hitch:
        call {BASE+HITCH_FUNCTION}
        add rsp,0x40
        jmp {BASE+NATIVE_HITCH_ACTION+5}
    """, {"hitch_offer": state}, NATIVE_HITCH_ACTION, extra_stack=(4,0x40))
    jump(NATIVE_HITCH_ACTION, "e86b953700", target)


def drawbar_tick(compare,*,allow_legacy,man_pto=False):
    """Embed the pawn and native-alignment gates within the checked solver tick."""
    names=drawbar_ids(allow_legacy)
    pose=[]
    for record,fields in (
        ("rax",(0x594,0x598,0x59c,0x5a0)),
        ("r9",(0x1ac,0x1b0,0x1b4,0x1b8,0x1bc,0x1c0,0x1c4,0x1e0)),
    ):
        for offset in fields:
            pose.append(f"""
                mov r8d,dword ptr [{record}+{offset}]
                and r8d,0x7fffffff
                cmp r8d,0x7f800000
                jae no_driver
            """)
    man_parked = "cmp byte ptr [r11+0x80],0; jne no_driver" if man_pto else ""
    preserve_man_command = f"cmp byte ptr [r11+{REQUEST_ACTION}],2; ja finish" if man_pto else ""
    return f"""
    no_uk_trailer:
        cmp qword ptr [r11+0x40],0
        jne no_driver
        {man_parked}
        mov rax,qword ptr [rcx+0x2e50]
        test rax,rax
        jz no_driver
        imul r8,rdx,0x620
        add rax,r8
        cmp byte ptr [rax+0x616],9
        jne no_driver
        bt qword ptr [rax],63
        jc no_driver
        cmp byte ptr [rax+0x604],0
        jne no_driver
        mov r8d,dword ptr [rax+0x5b4]
        and r8d,0x7fffffff
        cmp r8d,0x3d75c28f
        ja no_driver
        {matching(compare,'rax',8,16,'r10',(MAN_ID,),'find_drawbar','no_driver','driver_id')}
    find_drawbar:
        mov qword ptr [rsp+0xf0],rcx
        mov qword ptr [rsp+0xf8],rdx
        mov byte ptr [rsp+0xd0],0
        mov r8,qword ptr [rcx+0x2a00]
        mov r9,qword ptr [rcx+0x29f8]
        test r9,r9
        jz no_driver
        xor r10d,r10d
    each_drawbar:
        test r8,r8
        jz found_drawbar
        cmp byte ptr [r9+0x230],1
        jne other_record
        {matching(compare,'r9',0x48,0x50,'rcx',names,'candidate','other_record','drawbar_id')}
    candidate:
        test r10,r10
        jnz no_driver
        mov r10,r9
        jmp drawbar_next
    other_record:
        cmp qword ptr [r9],1
        jne drawbar_next
        cmp qword ptr [r9+8],rdx
        jne drawbar_next
        cmp byte ptr [r9+0x230],0
        jne no_driver
        cmp byte ptr [r9+0x232],2
        jne no_driver
        {matching(compare,'r9',0x48,0x50,'rcx',MOUNTED_BODIES,'seated_body','no_driver','body_id')}
    seated_body:
        cmp byte ptr [rsp+0xd0],0
        jne no_driver
        mov byte ptr [rsp+0xd0],1
    drawbar_next:
        add r9,0x238
        dec r8
        jmp each_drawbar
    found_drawbar:
        test r10,r10
        jz no_driver
        mov qword ptr [rsp+0xe8],r10
        mov r9,r10
        {''.join(pose)}
        test dword ptr [r9+0x1e4],0x7fffffff
        jnz no_driver
        mov rcx,qword ptr [rsp+0xf0]
        mov r8,qword ptr [rcx+0x2a00]
        mov r9,qword ptr [rcx+0x29f8]
    each_carrier:
        test r8,r8
        jz drawbar_owner
        mov rcx,qword ptr [r9+0x78]
        mov rdx,qword ptr [r9+0x80]
    each_load:
        test rdx,rdx
        jz next_carrier
        test rcx,rcx
        jz no_driver
        cmp byte ptr [rcx+0x40],2
        jne next_load
        {matching(compare,'rcx',8,0x10,'rax',names,'no_driver','next_load','carrier_id')}
    next_load:
        add rcx,0x48
        dec rdx
        jmp each_load
    next_carrier:
        add r9,0x238
        dec r8
        jmp each_carrier
    drawbar_owner:
        mov r9,qword ptr [rsp+0xe8]
        mov rdx,qword ptr [rsp+0xf8]
        cmp qword ptr [r9],0
        je aligned_probe
        cmp qword ptr [r9],1
        jne no_driver
        cmp qword ptr [r9+8],rdx
        jne no_driver
        cmp byte ptr [r9+0x232],1
        je offer_unhitch
        cmp byte ptr [r9+0x232],2
        jne no_driver
    offer_unhitch:
        mov eax,2
        jmp validate_drawbar_request
    aligned_probe:
        cmp byte ptr [r9+0x232],0
        jne no_driver
        lea rcx,[rsp+0x100]
        mov rdx,qword ptr [rsp+0xe8]
        mov r8d,0x238
        call {BASE+0x9474850}
        lea rax,[rsp+0x100]
        {native_hitch(0)}
        test al,1
        jnz no_driver
        cmp dl,1
        jne no_driver
        cmp byte ptr [rsp+0x332],2
        je offer_hitch
        # Native mode 1 owns the connection and uses the stock solver to
        # close the residual gap. Allow that result only for modern MAN
        # drawbars, while keeping legacy and unrelated trailers unchanged.
        cmp byte ptr [rsp+0x332],1
        jne no_driver
        mov r9,qword ptr [rsp+0xe8]
        {matching(compare,'r9',0x48,0x50,'r10',drawbar_ids(False),
                  'offer_hitch','no_driver','approach_id')}
    offer_hitch:
        mov eax,1
    validate_drawbar_request:
        lea r11,[rip+drawbar_state]
        mov r10,qword ptr [rsp+0xf0]
        mov rcx,qword ptr [rsp+0xf8]
        inc rcx
        mov qword ptr [r11+{OFFER_WORLD}],r10
        mov qword ptr [r11+{OFFER_VEHICLE}],rcx
        mov byte ptr [r11+{OFFER_PRIMARY}],al
        mov rdx,qword ptr [rsp+0xe8]
        mov qword ptr [r11+{OFFER_HITCH_RECORD}],rdx
        cmp byte ptr [r11+{REQUEST_ACTION}],al
        jne drawbar_done
        mov byte ptr [r11+{REQUEST_ACTION}],0
        {request_scope('r10','rax','drawbar_done','drawbar_matching_request')}
        cmp qword ptr [r11+{REQUEST_VEHICLE}],rcx
        jne drawbar_done
        mov rax,qword ptr [rsp+0xe8]
        {native_hitch(1)}
        test al,1
        jnz drawbar_done
        mov byte ptr [r11+{OFFER_PRIMARY}],0
        mov qword ptr [r11+{OFFER_HITCH_RECORD}],0
    drawbar_done:
        {preserve_man_command}
        mov byte ptr [r11+{REQUEST_ACTION}],0
        jmp finish
    """


def native_hitch(suffix):
    return f"""
        lea rcx,[rsp+0xd0]
        mov qword ptr [rcx],1
        mov qword ptr [rcx+8],rax
        mov qword ptr [rcx+0x10],1
        mov rax,qword ptr [rsp+0xf0]
        mov rdx,qword ptr [rsp+0xf8]
        mov r8,qword ptr [rax+0x2e50]
        mov r9,qword ptr [rax+0x2e58]
        lea r11,[rip+drawbar_scope_{suffix}]
        mov qword ptr [r11+{SELECTED_VEC}],rcx
        call {BASE+HITCH_FUNCTION}
        lea r11,[rip+drawbar_clear_{suffix}]
        mov qword ptr [r11+{SELECTED_VEC}],0
    """
