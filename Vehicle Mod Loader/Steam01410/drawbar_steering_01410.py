"""Steering lock for the exact hitched MAN drawbar on Steam 0.1.4.10."""
from man_drag_equipment_01410 import (
    OFFER_VEHICLE, OFFER_WHEEL, OFFER_WORLD, REQUEST_VEHICLE, REQUEST_WHEEL, request_scope,
)
from man_drawbar_01410 import BASE, DRAWBAR_ID, LEGACY_ID, MAN_ID, drawbar_ids, matching

LOCK_OWNER = 0xE0
LOCK_OWNER_LEGACY = 0xE8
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


def install_steering_solver(machine, jump, compare, *, state, allow_legacy):
    names = drawbar_ids(allow_legacy)
    for site, original, trailer in SOLVER_STORES:
        route = machine(f"""
            pushfq
            push rax
            push rcx
            push r11
            cmp byte ptr [{trailer}+0x230],1
            jne stock
            cmp byte ptr [{trailer}+0x232],2
            jne stock
            cmp qword ptr [{trailer}],1
            jne stock
            {matching(compare,trailer,0x48,0x50,'rcx',names,'matched','stock','steered')}
        matched:
            lea r11,[rip+state]
            {lock_owner_slot(trailer,'rax')}
            mov rcx,qword ptr [{trailer}+8]
            inc rcx
            cmp qword ptr [rax],rcx
            jne stock
            {chr(10).join(f'mov dword ptr [{trailer}+{offset}],0' for offset in AXLE_YAW)}
            jmp finish
        stock:
            movss dword ptr [{trailer}+0x20c],xmm0
        finish:
            pop r11
            pop rcx
            pop rax
            popfq
            jmp {BASE+site+8}
        """,{"state":state},site,extra_stack=(5,32))
        jump(site, original, route)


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
