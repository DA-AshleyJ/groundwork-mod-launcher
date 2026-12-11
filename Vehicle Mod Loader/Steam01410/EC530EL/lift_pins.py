"""Fit both lift rams only when the native constructor loads the Volvo model."""

from struct import pack, unpack

from ec530_rig import RELEASED_LIFT_RAM_HALF_SPACING
from scania_wheel_binding_01410 import mark_model

MARKER = '!GWS_VOLVO_530EL'
DESCRIPTORS = 0x47FD37F
STOCK = bytes.fromhex('488d8540080000')
HALF_SPACING = RELEASED_LIFT_RAM_HALF_SPACING


def tag_excavator(model):
    return mark_model(model, MARKER)


def install(base, thunk, patch, rel, *, half_spacing=HALF_SPACING):
    first, second = unpack('<QQ', MARKER.encode('ascii'))
    left, right = (unpack('<I', pack('<f', spacing))[0] for spacing in (-half_spacing, half_spacing))
    # The checked EX-76 branch already has two per-instance descriptors on the
    # stack. Only their X components move. The shared stock pin table stays intact.
    branch = thunk(f'''
        mov r10,[rbp+0x750]
        mov r11,[rbp+0x758]
        cmp r11,8
        ja resume
    leftmost:
        test r10,r10
        jz resume
        test r11,r11
        jz leaf
        mov r10,[r10+0x170]
        dec r11
        jmp leftmost
    leaf:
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
        mov dword ptr [rbp+0x850],{left:#x}
        mov dword ptr [rbp+0x85c],{left:#x}
        mov dword ptr [rbp+0x880],{right:#x}
        mov dword ptr [rbp+0x88c],{right:#x}
    resume:
        lea rax,[rbp+0x840]
        jmp {base + DESCRIPTORS + len(STOCK):#x}
    ''', hook_inside=DESCRIPTORS)
    patch(DESCRIPTORS, STOCK, rel(b'\xe9', DESCRIPTORS, branch).ljust(len(STOCK), b'\x90'))
    return branch
