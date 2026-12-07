"""Route the native cargo toggle to the timber flatbed carried on the MAN drag."""

from struct import pack

from runtime.man_drag_hooklift import ATTACHED, TARGET
from runtime.man_wagon_drag import MAN_FLATBED, MAN_ID, NATIVE_MAN, NATIVE_PLATFORM


CARGO_TARGET_SITE = 0x147524BDC
NATIVE_CARGO_TARGET = 0x1473BC6E0
CARGO_TARGET_ORIGINAL = b"\xe8" + pack("<i", NATIVE_CARGO_TARGET - CARGO_TARGET_SITE - 5)
NATIVE_APPLY_NESTED_TRAILERS = 0x14788C060
NATIVE_APPLY_MACHINE_CARGO = 0x1478A2C30
# These native paths share the same child-trailer update, but each keeps the
# world in a different frame local or nonvolatile register.
NESTED_APPLY_SITES = (
    (0x14733A1A2, "mov rax,rsi"),
    (0x1473618FB, "mov rax,qword ptr [rbp+0x2710]"),
    (0x14738339E, "mov rax,qword ptr [rbp+0x6ce8]"),
    (0x1473932F5, "mov rax,qword ptr [rbp+0x6ce8]"),
    (0x1473BA130, "mov rax,r13"),
    (0x1475B3164, "mov rax,qword ptr [rbp+0x7528]"),
)


def patch_drag_cargo(jump, stub, compare, *, drawbar_id, control_state):
    """Keep cargo on the flatbed record and its hook restraint on the drag."""
    target = stub(f"""
        call {NATIVE_CARGO_TARGET}
        mov qword ptr [rsp],rax
        mov qword ptr [rsp+8],rdx
        cmp byte ptr [rdi+0x100c],0
        jne native_target
        lea r11,[rip+control_state]
        cmp byte ptr [r11+{TARGET}],1
        jne native_target
        cmp byte ptr [r11+{ATTACHED}],1
        jne native_target
        mov rdx,qword ptr [rdi+0x3170]
        cmp rdx,qword ptr [rdi+0x2e50]
        jae native_target
        imul r10,rdx,0x620
        add r10,qword ptr [rdi+0x2e48]
        cmp byte ptr [r10+0x616],{NATIVE_MAN}
        jne native_target
        cmp qword ptr [r10+0x10],{len(MAN_ID)}
        jne native_target
        mov rcx,qword ptr [r10+8]
        test rcx,rcx
        jz native_target
        {compare("rcx", MAN_ID, "native_target")}
        mov qword ptr [rsp+0x10],1
        mov r9,qword ptr [rdi+0x29f8]
        mov r10,qword ptr [rdi+0x29f0]
    find_towed_drag:
        test r9,r9
        jz no_deck
        cmp dword ptr [r10],1
        jne next_towed_drag
        cmp qword ptr [r10+8],rdx
        jne next_towed_drag
        cmp byte ptr [r10+0x230],{NATIVE_PLATFORM}
        jne next_towed_drag
        cmp byte ptr [r10+0x232],2
        jne next_towed_drag
        cmp qword ptr [r10+0x50],{len(drawbar_id)}
        jne next_towed_drag
        mov rcx,qword ptr [r10+0x48]
        test rcx,rcx
        jz next_towed_drag
        {compare("rcx", drawbar_id, "next_towed_drag")}
        jmp find_flatbed_restraint
    next_towed_drag:
        add r10,0x238
        dec r9
        jmp find_towed_drag
    native_target:
        cmp qword ptr [rsp],1
        jne stock
        mov rdx,qword ptr [rsp+8]
        cmp rdx,qword ptr [rdi+0x29f8]
        jae stock
        imul r10,rdx,0x238
        add r10,qword ptr [rdi+0x29f0]
        cmp byte ptr [r10+0x230],{NATIVE_PLATFORM}
        jne stock
        cmp qword ptr [r10+0x50],{len(drawbar_id)}
        jne stock
        mov rcx,qword ptr [r10+0x48]
        test rcx,rcx
        jz stock
        {compare("rcx", drawbar_id, "stock")}
        mov qword ptr [rsp+0x10],0
    find_flatbed_restraint:
        mov r9,qword ptr [r10+0x80]
        mov r8,qword ptr [r10+0x78]
    next_restraint:
        test r9,r9
        jz no_restraint
        cmp byte ptr [r8+0x40],2
        jne advance_restraint
        cmp qword ptr [r8+0x10],{len(MAN_FLATBED)}
        jne advance_restraint
        mov rcx,qword ptr [r8+8]
        test rcx,rcx
        jz advance_restraint
        {compare("rcx", MAN_FLATBED, "advance_restraint")}
        jmp check_loading_position
    advance_restraint:
        add r8,0x48
        dec r9
        jmp next_restraint
    no_restraint:
        cmp qword ptr [rsp+0x10],1
        je no_deck
        jmp stock
    check_loading_position:
        cmp qword ptr [rsp+0x10],1
        je check_arm_phase
        cmp byte ptr [rdi+0x100c],0
        je no_deck
    check_arm_phase:
        mov eax,dword ptr [r10+0x1e4]
        test eax,0x7fffffff
        jz find_flatbed_record
        cmp eax,0x3f800000
        jne no_deck
    find_flatbed_record:
        mov r8,qword ptr [rdi+0x29f0]
        mov r9,qword ptr [rdi+0x29f8]
        xor edx,edx
    next_flatbed:
        cmp rdx,r9
        jae no_deck
        cmp byte ptr [r8+0x230],0
        jne advance_flatbed
        cmp dword ptr [r8],0
        jne advance_flatbed
        cmp qword ptr [r8+0x50],{len(MAN_FLATBED)}
        jne advance_flatbed
        mov rcx,qword ptr [r8+0x48]
        test rcx,rcx
        jz advance_flatbed
        {compare("rcx", MAN_FLATBED, "advance_flatbed")}
        mov eax,1
        jmp finish
    advance_flatbed:
        add r8,0x238
        inc rdx
        jmp next_flatbed
    no_deck:
        xor eax,eax
        xor edx,edx
        jmp finish
    stock:
        mov rax,qword ptr [rsp]
        mov rdx,qword ptr [rsp+8]
    finish:
        jmp {CARGO_TARGET_SITE + len(CARGO_TARGET_ORIGINAL)}
    """, {"control_state": control_state}, CARGO_TARGET_SITE)
    jump(CARGO_TARGET_SITE, CARGO_TARGET_ORIGINAL, target)


def patch_drag_cargo_follow(jump, stub, compare, *, drawbar_id):
    """Apply the flatbed's secured machines after its final native deck pose."""
    for site, world in NESTED_APPLY_SITES:
        original = b"\xe8" + pack("<i", NATIVE_APPLY_NESTED_TRAILERS - site - 5)
        branch = stub(f"""
            call {NATIVE_APPLY_NESTED_TRAILERS}
            {world}
            mov r9,qword ptr [rax+0x29f8]
            mov r10,qword ptr [rax+0x29f0]
        find_drag:
            test r9,r9
            jz finish
            cmp byte ptr [r10+0x230],{NATIVE_PLATFORM}
            jne next_drag
            cmp qword ptr [r10+0x50],{len(drawbar_id)}
            jne next_drag
            mov r11,qword ptr [r10+0x48]
            test r11,r11
            jz next_drag
            {compare("r11",drawbar_id,"next_drag")}
            mov r9,qword ptr [r10+0x80]
            mov r10,qword ptr [r10+0x78]
        find_restraint:
            test r9,r9
            jz finish
            cmp byte ptr [r10+0x40],2
            jne next_restraint
            cmp qword ptr [r10+0x10],{len(MAN_FLATBED)}
            jne next_restraint
            mov r11,qword ptr [r10+8]
            test r11,r11
            jz next_restraint
            {compare("r11",MAN_FLATBED,"next_restraint")}
            mov r9,qword ptr [rax+0x29f8]
            mov r10,qword ptr [rax+0x29f0]
        find_deck:
            test r9,r9
            jz finish
            cmp qword ptr [r10],0
            jne next_deck
            cmp byte ptr [r10+0x230],0
            jne next_deck
            cmp byte ptr [r10+0x232],0
            jne next_deck
            cmp qword ptr [r10+0x50],{len(MAN_FLATBED)}
            jne next_deck
            mov r11,qword ptr [r10+0x48]
            test r11,r11
            jz next_deck
            {compare("r11",MAN_FLATBED,"next_deck")}
            mov r8,qword ptr [r10+0x68]
            mov r11,qword ptr [r10+0x60]
            cmp dword ptr [r10+0x90],2
            jne primary_machine
            test r8,r8
            jz finish
            jmp extra_machines
        primary_machine:
            mov rcx,qword ptr [r10+0x88]
            cmp rcx,qword ptr [rax+0x2e50]
            jae finish
            imul rdx,rcx,0x620
            add rdx,qword ptr [rax+0x2e48]
            cmp byte ptr [rdx+0x604],0
            jne finish
            mov cl,byte ptr [r10+0xb8]
            cmp byte ptr [rdx+0x616],cl
            jne finish
        extra_machines:
            test r8,r8
            jz apply_deck
            mov rcx,qword ptr [r11]
            cmp rcx,qword ptr [rax+0x2e50]
            jae finish
            imul rdx,rcx,0x620
            add rdx,qword ptr [rax+0x2e48]
            cmp byte ptr [rdx+0x604],0
            jne finish
            mov cl,byte ptr [r11+0x30]
            cmp byte ptr [rdx+0x616],cl
            jne finish
            add r11,0x38
            dec r8
            jmp extra_machines
        apply_deck:
            mov rcx,r10
            mov rdx,qword ptr [rax+0x2e48]
            mov r8,qword ptr [rax+0x2e50]
            call {NATIVE_APPLY_MACHINE_CARGO}
            jmp finish
        next_deck:
            add r10,0x238
            dec r9
            jmp find_deck
        next_restraint:
            add r10,0x48
            dec r9
            jmp find_restraint
        next_drag:
            add r10,0x238
            dec r9
            jmp find_drag
        finish:
            jmp {site + len(original)}
        """, {}, site)
        jump(site, original, branch)
