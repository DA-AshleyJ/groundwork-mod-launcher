"""Volvo cabin screen and side mirror surfaces for Steam 0.1.4.10."""
from struct import pack, unpack
from keystone import Ks, KS_ARCH_X86, KS_MODE_64
from q52_runtime_01410 import Q52_INSTRUMENT_TAG, Q52_LEFT_TAG, Q52_RIGHT_TAG
from volvo_dash_draw import BYTE_COUNT, HEIGHT, RESOURCE_READ, WIDTH, make_stub

INSTRUMENT_TAG=bytes.fromhex('14252dff162d36ff142730ff182f3aff')
TAGS=(INSTRUMENT_TAG,bytes.fromhex('2b374dff2c3950ff2f3b51ff303c53ff'),
      bytes.fromhex('313d51ff333f56ff354158ff37435aff'))
MIRROR_PROC=0x1F8
MIRROR_FRAME=0x700
LEFT_RECORD=0x28800
RIGHT_RECORD=LEFT_RECORD+0x100
LEFT_IMAGE=RIGHT_RECORD+0x100
RIGHT_IMAGE=LEFT_IMAGE+BYTE_COUNT
SIZE=RIGHT_IMAGE+BYTE_COUNT
REAR_TAG=bytes.fromhex('324652ff354857ff364a59ff374d5aff')
REAR_RECORD=SIZE
REAR_IMAGE=REAR_RECORD+0x100
REAR_SIZE=REAR_IMAGE+BYTE_COUNT
EC950_PROC=0x200
EC950_FRAME=REAR_SIZE
EC950_INSTRUMENT_RECORD=EC950_FRAME+0x100
EC950_REAR_RECORD=EC950_INSTRUMENT_RECORD+0x100
EC950_INSTRUMENT_IMAGE=EC950_REAR_RECORD+0x100
EC950_REAR_IMAGE=EC950_INSTRUMENT_IMAGE+BYTE_COUNT
EC950_LEFT_TAG=bytes.fromhex('5c485dff5f4a60ff604b61ff614c62ff')
EC950_RIGHT_TAG=bytes.fromhex('624562ff654765ff664866ff674967ff')
EC950_LEFT_RECORD=EC950_REAR_IMAGE+BYTE_COUNT
EC950_RIGHT_RECORD=EC950_LEFT_RECORD+0x100
# The fourth display argument is a contiguous left/right RGBA pair.
EC950_LEFT_IMAGE=EC950_RIGHT_RECORD+0x100
EC950_RIGHT_IMAGE=EC950_LEFT_IMAGE+BYTE_COUNT
EC950_SIZE=EC950_RIGHT_IMAGE+BYTE_COUNT

# The loader's monitor switches between stats and the rear camera. It consumes
# one monitor image and the two contiguous side views. No fourth texture.
Q52_PROC=0x220
Q52_FRAME=EC950_SIZE
Q52_INSTRUMENT_RECORD=Q52_FRAME+0x100
Q52_LEFT_RECORD=Q52_INSTRUMENT_RECORD+0x100
Q52_RIGHT_RECORD=Q52_LEFT_RECORD+0x100
Q52_INSTRUMENT_IMAGE=Q52_RIGHT_RECORD+0x100
Q52_LEFT_IMAGE=Q52_INSTRUMENT_IMAGE+BYTE_COUNT
Q52_RIGHT_IMAGE=Q52_LEFT_IMAGE+BYTE_COUNT
Q52_SIZE=Q52_RIGHT_IMAGE+BYTE_COUNT


def assemble(code,origin):
    return bytes(Ks(KS_ARCH_X86,KS_MODE_64).asm(code,origin)[0])


def prepare(origin, state, stock, asset_slot, site, *, ec530=True, ec950=None, q52=False):
    surfaces=list(zip(TAGS+(REAR_TAG,), (0,LEFT_RECORD,RIGHT_RECORD,REAR_RECORD), strict=True)) if ec530 else []
    if ec950:
        surfaces.extend((
            (bytes.fromhex(ec950["instrument_tag"]),EC950_INSTRUMENT_RECORD),
            (bytes.fromhex(ec950["rear_tag"]),EC950_REAR_RECORD),
            (EC950_LEFT_TAG,EC950_LEFT_RECORD),
            (EC950_RIGHT_TAG,EC950_RIGHT_RECORD),
        ))
    if q52:
        surfaces.extend(((Q52_INSTRUMENT_TAG,Q52_INSTRUMENT_RECORD),
                         (Q52_LEFT_TAG,Q52_LEFT_RECORD),
                         (Q52_RIGHT_TAG,Q52_RIGHT_RECORD)))
    if len({tag for tag,_ in surfaces})!=len(surfaces):
        raise ValueError("Cab displays need distinct texture tags")
    branches=[]
    for n,(tag,offset) in enumerate(surfaces):
        lo,hi=unpack('<QQ',tag)
        branches.append(f'''
        tag_{n}:
            mov r10,{lo:#x}
            cmp qword ptr [r11],r10
            jne tag_{n+1}
            mov r10,{hi:#x}
            cmp qword ptr [r11+8],r10
            jne tag_{n+1}
            add rax,{offset}
            jmp matched
        ''')
    assembly=f'''
        lea rax,[rip+{state-(origin+7):#x}]
        lock inc dword ptr [rax+8]
        cmp dword ptr [rdx+0xa0],{WIDTH}
        jne resume
        cmp dword ptr [rdx+0xa4],{HEIGHT}
        jne resume
        cmp dword ptr [rdx+0xa8],1
        jne resume
        cmp qword ptr [rdx+0x10],{BYTE_COUNT}
        jne resume
        mov r10,0x8000000000000000
        cmp qword ptr [rdx],r10
        je resume
        mov r11,[rdx+8]
        test r11,r11
        jz resume
        {''.join(branches)}
        tag_{len(surfaces)}:
        jmp resume
      matched:
        movzx r10d,byte ptr [rbp+{asset_slot:#x}]
        cmp r10d,1
        ja resume
        mov dword ptr [rax+20],{site}
        mov dword ptr [rax+24],{WIDTH}
        mov dword ptr [rax+28],{HEIGHT}
        mov dword ptr [rax+32],1
        mov qword ptr [rax+56],{BYTE_COUNT}
        test r10d,r10d
        jnz uuid
        mov dword ptr [rax+36],0
        mov r10,[rbp+{asset_slot+4:#x}]
        mov [rax+40],r10
        mov qword ptr [rax+48],0
        jmp publish
      uuid:
        mov r10,[rbp+{asset_slot:#x}]
        mov [rax+36],r10
        mov r10,[rbp+{asset_slot+8:#x}]
        mov [rax+44],r10
        movzx r10d,byte ptr [rbp+{asset_slot+16:#x}]
        mov [rax+52],r10d
      publish:
        lock inc dword ptr [rax+16]
      resume:
        jmp {stock:#x}
    '''
    return assemble(assembly,origin)


def upload_image(origin,base,state,record,texture,layout,*,frame=MIRROR_FRAME):
    sample='mov eax,[r10]\nmov [rsp+0x74],eax'
    if frame in (EC950_FRAME,Q52_FRAME):
        sample+='\ntest eax,eax\njz done'
    panel={'sample':sample,'changed':'je done','paint':'','publish':'','references':{}}
    return make_stub(origin,base,state+record,state+frame,layout,layout+24,panel,state+texture)


def schedule_mirrors(origin,base,state,uploads,*,ec530=True,ec950=False,q52=False):
    offsets=[]
    def rip(offset):
        offsets.append(offset)
        return f"[rip+{0x71580000+len(offsets):#x}]"

    callbacks=[]
    if ec530:
        callbacks.append((MIRROR_PROC,(LEFT_IMAGE,RIGHT_IMAGE,REAR_IMAGE,MIRROR_FRAME)))
    if ec950:
        callbacks.append((EC950_PROC,(EC950_INSTRUMENT_IMAGE,EC950_REAR_IMAGE,EC950_FRAME,EC950_LEFT_IMAGE)))
    if q52:
        callbacks.append((Q52_PROC,(Q52_INSTRUMENT_IMAGE,None,Q52_FRAME,Q52_LEFT_IMAGE)))
    render=[]
    for index,(function,pointers) in enumerate(callbacks):
        arguments="\n".join(
            f"lea {reg},{rip(offset)}" if offset is not None else f"xor {reg},{reg}"
            for reg,offset in zip(("rcx","rdx","r8","r9"),pointers)
        )
        render.append(f"""
            mov rax,{rip(function)}
            test rax,rax
            jz next_callback_{index}
            {arguments}
            call rax
        next_callback_{index}:
        """)
    render.extend(f"mov rcx,[rsp+0x20]\ncall {upload:#x}\n" for upload in uploads)
    code=assemble(f"""
        sub rsp,0x38
        mov [rsp+0x20],rcx
        call {base+RESOURCE_READ:#x}
        mov [rsp+0x28],rax
        {''.join(render)}
        mov rax,[rsp+0x28]
        add rsp,0x38
        ret
    """,origin)
    result=bytearray(code)
    for i,offset in enumerate(offsets,1):
        marker=pack('<I',0x71580000+i)
        if result.count(marker)!=1:
            raise ValueError("Unexpected camera reference encoding")
        at=result.index(marker)
        result[at:at+4]=pack('<i',state+offset-origin-at-4)
    return result
