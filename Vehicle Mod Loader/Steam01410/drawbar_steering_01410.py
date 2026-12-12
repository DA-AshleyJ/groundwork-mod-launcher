"""Steering locks for hitched mod trailers on Steam 0.1.4.10."""
from man_drag_equipment_01410 import (
    OFFER_VEHICLE, OFFER_WHEEL, OFFER_WORLD, REQUEST_VEHICLE, REQUEST_WHEEL, request_scope,
)
from man_drawbar_01410 import BASE, LEGACY_ID, MAN_ID, drawbar_ids, matching, numbered
from uk_tipper_dealer_01410 import UK_PREFIX

LOCK_OWNER = 0xE0
LOCK_OWNER_LEGACY = 0xE8
TIPPER_LOCK_OWNER = 0x120
TIPPER_LOCK_NUMBER = 0x128
SOLVER_STORES = (
    (0x73ED316, "f30f11870c020000", "rdi"),
    (0x791512F, "f30f11860c020000", "rsi"),
)
AXLE_YAW = (0x1F4, 0x200, 0x20C)


def lock_owner_slot(record, key):
    return f"""
        lea {key},[r11+{LOCK_OWNER}]
        cmp qword ptr [{record}+0x50],{len(LEGACY_ID)}
        jne lock_slot
        add {key},{LOCK_OWNER_LEGACY-LOCK_OWNER}
    lock_slot:
    """


def tipper_number(record):
    # The game assigns a decimal ordinal to each purchased tipper. Keep the
    # ordinal, not a pointer into a trailer array that can move between ticks.
    return f"""
        mov rax,qword ptr [{record}+0x48]
        mov rcx,qword ptr [{record}+0x50]
        add rcx,rax
        add rax,{len(UK_PREFIX)}
        xor edx,edx
    tipper_digit:
        imul rdx,rdx,10
        movzx r10d,byte ptr [rax]
        lea rdx,[rdx+r10-48]
        inc rax
        cmp rax,rcx
        jb tipper_digit
    """


def straighten(record):
    return "\n".join(f"mov dword ptr [{record}+{offset}],0" for offset in AXLE_YAW)


def install_steering_solver(machine, jump, compare, *, state, drawbar, allow_legacy, uk_tipper,dada=0):
    names = drawbar_ids(allow_legacy)
    for site, original, trailer in SOLVER_STORES:
        uk_route = f"""
        check_tipper:
            {numbered(compare, f'qword ptr [{trailer}+0x48]', f'qword ptr [{trailer}+0x50]',
                      'rcx', UK_PREFIX, 'stock', 'tipper_identity')}
            mov rax,qword ptr [{trailer}+8]
            inc rax
            cmp qword ptr [r11+{TIPPER_LOCK_OWNER}],rax
            jne stock
            {tipper_number(trailer)}
            cmp qword ptr [r11+{TIPPER_LOCK_NUMBER}],rdx
            jne stock
            jmp locked
        """ if uk_tipper else "check_tipper: jmp stock"
        from dada_tick import solver
        man_route = f"""
            {matching(compare,trailer,0x48,0x50,'rcx',names,'matched','check_tipper','steered')}
        matched:
            {lock_owner_slot(trailer,'rax')}
            mov rcx,qword ptr [{trailer}+8]
            inc rcx
            cmp qword ptr [rax],rcx
            jne stock
            jmp locked
        """ if drawbar else ""
        route = machine(f"""
            pushfq
            push rax
            push rcx
            push r11
            push rdx
            push r10
            cmp byte ptr [{trailer}+0x230],1
            jne stock
            cmp byte ptr [{trailer}+0x232],2
            jne stock
            cmp qword ptr [{trailer}],1
            jne stock
            lea r11,[rip+state]
            {solver(compare,trailer) if dada else ""}
            {man_route}
            {uk_route}
        locked:
            {straighten(trailer)}
            jmp finish
        stock:
            movss dword ptr [{trailer}+0x20c],xmm0
        finish:
            pop r10
            pop rdx
            pop r11
            pop rcx
            pop rax
            popfq
            jmp {BASE+site+8}
        """,{"state":state}|({"dada_lock":dada+0x350} if dada else {}),site,extra_stack=(8,48))
        jump(site, original, route)


def tipper_steering_tick(world_slot):
    """Consume the wheel sector for the UK trailer already found by the PTO scan."""
    return f"""
        mov r9,qword ptr [rsp+0x28]
        cmp byte ptr [r9+0x232],2
        jne tipper_steering_done
        {tipper_number('r9')}
        mov r8,qword ptr [r11+{OFFER_VEHICLE}]
        mov eax,9
        cmp qword ptr [r11+{TIPPER_LOCK_OWNER}],r8
        jne tipper_steering_request
        cmp qword ptr [r11+{TIPPER_LOCK_NUMBER}],rdx
        jne tipper_steering_request
        inc eax
    tipper_steering_request:
        cmp byte ptr [r11+{REQUEST_WHEEL}],al
        jne tipper_steering_publish
        cmp qword ptr [r11+{REQUEST_VEHICLE}],r8
        jne tipper_steering_publish
        mov rcx,qword ptr [rbp+{world_slot}]
        {request_scope('rcx','r10','tipper_steering_publish','tipper_request_matches')}
        xor r10d,r10d
        cmp eax,9
        cmove r10,r8
        mov qword ptr [r11+{TIPPER_LOCK_OWNER}],r10
        mov qword ptr [r11+{TIPPER_LOCK_NUMBER}],rdx
        xor eax,3
    tipper_steering_publish:
        mov byte ptr [r11+{OFFER_WHEEL}],al
        cmp eax,10
        jne tipper_steering_done
        {straighten('r9')}
    tipper_steering_done:
        mov byte ptr [r11+{REQUEST_WHEEL}],0
    """


def steering_tick(compare, *, allow_legacy, world_slot):
    names = drawbar_ids(allow_legacy)
    return f"""
        lea r11,[rip+steering_state]
        mov byte ptr [r11+{OFFER_WHEEL}],0
        mov rcx,qword ptr [rbp+{world_slot}]
        test rcx,rcx
        jz steering_done
        cmp byte ptr [rcx+0x100c],0
        jne steering_done
        mov rdx,qword ptr [rcx+0x3178]
        cmp rdx,qword ptr [rcx+0x2e58]
        jae steering_done
        mov rax,qword ptr [rcx+0x2e50]
        test rax,rax
        jz steering_done
        imul r8,rdx,0x620
        add rax,r8
        cmp byte ptr [rax+0x616],9
        jne steering_done
        cmp byte ptr [rax+0x604],0
        jne steering_done
        {matching(compare,'rax',8,0x10,'r10',(MAN_ID,),'steering_scan','steering_done','steering_driver')}
    steering_scan:
        mov r8,qword ptr [rcx+0x2a00]
        cmp r8,512
        ja steering_done
        mov r9,qword ptr [rcx+0x29f8]
        test r9,r9
        jz steering_done
    steering_next:
        test r8,r8
        jz steering_done
        cmp qword ptr [r9],1
        jne steering_advance
        cmp qword ptr [r9+8],rdx
        jne steering_advance
        cmp byte ptr [r9+0x230],1
        jne steering_advance
        cmp byte ptr [r9+0x232],2
        jne steering_advance
        {matching(compare,'r9',0x48,0x50,'r10',names,'steering_found','steering_advance','steering_trailer')}
    steering_advance:
        add r9,0x238
        dec r8
        jmp steering_next
    steering_found:
        inc rdx
        {lock_owner_slot('r9','r8')}
        mov eax,9
        cmp qword ptr [r8],rdx
        jne steering_request
        inc eax
    steering_request:
        cmp byte ptr [r11+{REQUEST_WHEEL}],al
        jne steering_publish
        cmp qword ptr [r11+{REQUEST_VEHICLE}],rdx
        jne steering_publish
        {request_scope('rcx','r10','steering_publish','steering_matching_request')}
        xor r10d,r10d
        cmp eax,9
        cmove r10,rdx
        mov qword ptr [r8],r10
        xor eax,3
    steering_publish:
        mov byte ptr [r11+{OFFER_WHEEL}],al
        mov qword ptr [r11+{OFFER_WORLD}],rcx
        mov qword ptr [r11+{OFFER_VEHICLE}],rdx
    steering_done:
        mov byte ptr [r11+{REQUEST_WHEEL}],0
    """
