"""Dada uses the standard Equipment wheel sector, separate from the tipper's lock."""
from man_drag_equipment_01410 import OFFER_WORLD, OFFER_VEHICLE, OFFER_WHEEL, REQUEST_VEHICLE, REQUEST_WHEEL, request_scope
from man_drawbar_01410 import numbered
from uk_tipper_dealer_01410 import DADA

def identify(compare,record,miss,label):
    return numbered(compare,f"qword ptr [{record}+0x48]",f"qword ptr [{record}+0x50]",
                    "rcx",DADA.prefix,miss,label)

def ordinal(record,label):
    return f"""
        mov rax,[{record}+0x48]
        mov rcx,[{record}+0x50]
        add rcx,rax
        add rax,{len(DADA.prefix)}
        xor edx,edx
    {label}:
        imul rdx,rdx,10
        movzx r10d,byte ptr [rax]
        lea rdx,[rdx+r10-48]
        inc rax
        cmp rax,rcx
        jb {label}
    """

def solver(compare,trailer):
    return f"""
        {identify(compare,trailer,'other_steering','dada_name')}
        lea r11,[rip+dada_lock]
        mov rax,[{trailer}+8]
        inc rax
        cmp [r11],rax
        jne stock
        {ordinal(trailer,'dada_n')}
        cmp [r11+8],rdx
        jne stock
        jmp locked
    other_steering:
    """

def tick(compare,world_slot):
    from drawbar_steering_01410 import straighten
    return f"""
        mov rcx,[rbp+{world_slot}]
        test rcx,rcx
        jz no_dada
        cmp byte ptr [rcx+0x100c],0
        jne no_dada
        mov rdx,[rcx+0x3178]
        cmp rdx,[rcx+0x2e58]
        jae no_dada
        mov r8,[rcx+0x2a00]
        cmp r8,1024
        ja no_dada
        mov r9,[rcx+0x29f8]
        test r9,r9
        jz no_dada
    dada_scan:
        test r8,r8
        je no_dada
        cmp qword ptr [r9],1
        jne dada_next
        cmp qword ptr [r9+8],rdx
        jne dada_next
        cmp byte ptr [r9+0x230],1
        jne dada_next
        cmp byte ptr [r9+0x232],2
        jne dada_next
        {identify(compare,'r9','dada_next','dada_id')}
        jmp dada_here
    dada_next:
        add r9,0x238
        dec r8
        jmp dada_scan
    dada_here:
        {ordinal('r9','dada_ordinal')}
        lea r8,[rip+dada_control]
        mov rcx,[r9+8]
        inc rcx
        mov [r11+{OFFER_VEHICLE}],rcx
        mov eax,9
        cmp [r8],rcx
        jne dada_request
        cmp [r8+8],rdx
        jne dada_request
        inc eax
    dada_request:
        mov rcx,[rbp+{world_slot}]
        mov [r11+{OFFER_WORLD}],rcx
        cmp byte ptr [r11+{REQUEST_WHEEL}],al
        jne dada_publish
        mov r10,[r11+{REQUEST_VEHICLE}]
        cmp r10,[r11+{OFFER_VEHICLE}]
        jne dada_publish
        {request_scope('rcx','r10','dada_publish','dada_scope')}
        xor r10d,r10d
        cmp eax,9
        cmove r10,[r11+{OFFER_VEHICLE}]
        mov [r8],r10
        mov [r8+8],rdx
        xor eax,3
    dada_publish:
        mov byte ptr [r11+{OFFER_WHEEL}],al
        cmp eax,10
        jne wheel_ready
        {straighten('r9')}
        jmp wheel_ready
    no_dada:
    """
