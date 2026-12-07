"""Connect the EC530EL leveller and its cab texture to Steam 0.1.4.10."""
from pathlib import Path
from struct import pack
from zipfile import ZipFile

from volvo_dash_01410 import PREPARE, PREPARE_SITES, SCHEDULER_SITE, UNWIND_SCHEDULER, UNWIND_UPLOAD
from volvo_dash_draw import (
    BYTE_COUNT, BYTES_PER_ROW, HEIGHT, RESOURCE_READ, WIDTH, draw_number,
    make_stub, rgba,
)
from .mirror_bridge import MIRROR_PROC, REAR_SIZE, prepare, schedule_mirrors, upload_image
from .mirror_bridge import LEFT_RECORD, RIGHT_RECORD, REAR_RECORD, LEFT_IMAGE, RIGHT_IMAGE, REAR_IMAGE

ROOT=Path(__file__).resolve().parent
DLL='ec530_levelling.dll'
CONTROL=0x180
RESOLVER=0x1F0
CANVAS=0x800
TICK=0x745CCD0
TICK_CALLS=(0x73EBEEC,0x73EC334)
CHECK_STACK=0x9473AF0
FRAME=0x13B8


def initial_state():
    data=bytearray(REAR_SIZE)
    data[:8]=b'VOLVOLCD'
    data[80:108]=pack('<7I',0,0xffffffff,0,0,0xffffffff,0xffffffff,0xffffffff)
    data[CONTROL:CONTROL+4]=pack('<I',0x7fc00000)
    return data


def controller(base,state,imports,embed,thunk,patch,rel,*,rig=None):
    def symbol(name):
        return imports[name]-base

    path_rva=embed(DLL.encode('utf-16le')+b'\0\0',2)
    name_rva=embed(b'ec530_input\0' if rig is None else b'ec530_input_with_rig\0',1)
    refs=dict(
        check_stack=CHECK_STACK, path=path_rva, export_name=name_rva,
        load_library=symbol(b'LoadLibraryExW'), get_export=symbol(b'GetProcAddress'),
        loaded_function=state+RESOLVER, loaded_success=state+RESOLVER,
        loaded_error=state+RESOLVER, control=state+CONTROL,
    )
    refs.update(mirror_name=embed(b'ec530_mirrors\0',1),mirror_proc=state+MIRROR_PROC,
                get_mirror_export=symbol(b'GetProcAddress'),controller_again=state+RESOLVER)
    saved_rcx=0x30
    pass_rig=''
    if rig is not None:
        # The seventh Win64 argument uses the slot where the six-argument wrapper saved RCX.
        saved_rcx=0x60
        refs['dig_rig']=embed(rig.dig_assist.pack(),4)
        pass_rig='lea rax,[rip+dig_rig]\nmov [rsp+0x30],rax'
    mirror_lookup='''
            mov rcx,[rsp+0x58]
            lea rdx,[rip+mirror_name]
            lea rax,[rip+get_mirror_export]
            call qword ptr [rax]
            lea r11,[rip+mirror_proc]
            mov [r11],rax
            lea r11,[rip+controller_again]
            mov rax,[r11]
        '''
    assembly=f'''
        mov eax,{FRAME}
        lea r11,[rip+check_stack]
        call r11
        sub rsp,rax
        mov [rsp+{saved_rcx:#x}],rcx
        mov [rsp+0x38],rdx
        mov [rsp+0x40],r8
        mov [rsp+0x48],r9
        movups [rsp+0x1370],xmm2
        lea r11,[rip+loaded_function]
        mov rax,[r11]
        cmp rax,-1
        je native_tick
        test rax,rax
        jnz call_controller
        lea rcx,[rip+path]
        xor edx,edx
        mov r8d,0xa00
        lea rax,[rip+load_library]
        call qword ptr [rax]
        test rax,rax
        jz failed
        mov [rsp+0x58],rax
        mov rcx,rax
        lea rdx,[rip+export_name]
        lea rax,[rip+get_export]
        call qword ptr [rax]
        test rax,rax
        jz failed
        lea r11,[rip+loaded_success]
        mov [r11],rax
        {mirror_lookup}
    call_controller:
        mov [rsp+0x50],rax
        mov dword ptr [rsp+0x20],0
        mov eax,[rsp+0x1370]
        mov [rsp+0x28],eax
        mov rcx,[rsp+{saved_rcx:#x}]
        mov rdx,[rsp+0x38]
        lea r8,[rip+control]
        lea r9,[rsp+0x70]
        {pass_rig}
        call qword ptr [rsp+0x50]
        mov [rsp+0x38],rax
        jmp native_tick
    failed:
        lea r11,[rip+loaded_error]
        mov qword ptr [r11],-1
    native_tick:
        mov rcx,[rsp+{saved_rcx:#x}]
        mov rdx,[rsp+0x38]
        mov r8,[rsp+0x40]
        mov r9,[rsp+0x48]
        movups xmm2,[rsp+0x1370]
        call {base+TICK:#x}
        add rsp,{FRAME}
        ret
    '''
    address=thunk(assembly,refs=refs,unwind=bytes.fromhex('011202001201')+pack('<H',FRAME//8))
    for site in TICK_CALLS:
        patch(site,rel(b'\xe8',site,TICK),rel(b'\xe8',site,address))
    return address


def display(base,state,embed,patch,add_unwind,*,loader_display=None):
    def call(site,old,new):
        rel=lambda destination: b'\xe8'+pack('<i',destination-site-5)
        patch(site,rel(old),rel(new))

    def emit(factory):
        address=embed(b'')
        if embed(factory(base+address))!=address:
            raise ValueError('Instrument code alignment changed')
        return address

    for i,(site,slot) in enumerate(PREPARE_SITES,1):
        following=loader_display['prepare_hooks'][i-1] if loader_display else PREPARE
        hook=emit(lambda address:prepare(address,base+state,base+following,slot,i,rear_camera=True))
        call(site,PREPARE,hook)

    layout=embed(pack('<Q4I3I',0,1,BYTES_PER_ROW,1,HEIGHT,WIDTH,HEIGHT,1))
    with ZipFile(ROOT/'ec530_instrument.zip') as art:
        backgrounds=[art.read(f'state-{i}.rgba') for i in range(8)]
        big,small=(art.read(f'digits-{i}.rgba') for i in range(2))
    if any(len(p)!=BYTE_COUNT for p in backgrounds) or len(big)!=24*39*4*11 or len(small)!=16*27*4*11:
        raise ValueError('Unexpected EC530EL instrument artwork dimensions')
    art=base+embed(b''.join(backgrounds))
    big_digits=base+embed(big)
    small_digits=base+embed(small)
    canvas=base+state+CANVAS
    references={0x71430019:art,0x71430018:canvas,0x7143001a:canvas+62*BYTES_PER_ROW+225*4}

    def meter(name,index,shift,x,y,width,height,atlas,show_plus=False):
        unit=0x71430100+index*3
        references[unit]=canvas+y*BYTES_PER_ROW+(x+2*width)*4
        references[unit+1]=atlas
        references[unit+2]=canvas+(y+height//2)*BYTES_PER_ROW+(x-9)*4
        plus=f'''
            test edx,256
            jnz {name}_horizontal
            mov [r10-2*{BYTES_PER_ROW}+12],eax
            mov [r10-{BYTES_PER_ROW}+12],eax
            mov [r10+2*{BYTES_PER_ROW}+12],eax
            mov [r10+3*{BYTES_PER_ROW}+12],eax
        {name}_horizontal:
        ''' if show_plus else f'test edx,256\njz {name}_done'
        return f'''
            mov eax,[rsp+0x74]
            shr eax,{shift}
            and eax,255
            mov [rsp+0x90],eax
        '''+draw_number(name,0x90,unit,unit+1,3,width,height,blank_left=2)+f'''
            mov edx,[rsp+0x74]
            shr edx,{shift}
            test edx,255
            jz {name}_done
            lea r10,[rip+{unit+2:#x}]
            mov ecx,[rsp+0x90]
            cmp ecx,100
            jae {name}_sign
            add r10,{width*4}
            cmp ecx,10
            jae {name}_sign
            add r10,{width*4}
        {name}_sign:
            mov eax,{rgba('e4f2f5'):#x}
            {plus}
            mov [r10],eax
            mov [r10+4],eax
            mov [r10+8],eax
            mov [r10+12],eax
            mov [r10+16],eax
            mov [r10+20],eax
            mov [r10+{BYTES_PER_ROW}],eax
            mov [r10+{BYTES_PER_ROW}+4],eax
            mov [r10+{BYTES_PER_ROW}+8],eax
            mov [r10+{BYTES_PER_ROW}+12],eax
            mov [r10+{BYTES_PER_ROW}+16],eax
            mov [r10+{BYTES_PER_ROW}+20],eax
        {name}_done:
        '''

    panel={
        'sample':'''mov eax,[r10]
            mov [rsp+0x74],eax''',
        'changed':'je done',
        'paint':f'''
            mov eax,[rsp+0x74]
            shr eax,18
            and eax,7
            imul eax,eax,{BYTE_COUNT}
            lea rdx,[rip+0x71430019]
            add rdx,rax
            lea rcx,[rip+0x71430018]
            mov r8d,{BYTE_COUNT}
            call {base+0x9474850:#x}
        '''+meter('grade_cm',0,9,26,42,24,39,big_digits,True)
        +meter('live_angle',1,0,24,103,16,27,small_digits)+f'''
            test dword ptr [rsp+0x74],0x1c0000
            jz ec530_panel_end
        '''+meter('saved_angle',2,21,150,103,16,27,small_digits)+f'''
            mov eax,[rsp+0x74]
            shr eax,9
            mov ecx,eax
            and eax,255
            shr eax,2
            mov edx,19
            cmp eax,edx
            cmova eax,edx
            test ecx,256
            jnz marker_down
            neg eax
        marker_down:
            imul eax,eax,{BYTES_PER_ROW}
            cdqe
            lea r10,[rip+0x7143001a]
            add r10,rax
            mov edx,{rgba('76d6ef'):#x}
            movd xmm0,edx
            pshufd xmm0,xmm0,0
            movups [r10],xmm0
            movups [r10+16],xmm0
            movups [r10+{BYTES_PER_ROW}],xmm0
            movups [r10+{BYTES_PER_ROW}+16],xmm0
            movups [r10+{BYTES_PER_ROW}*2],xmm0
            movups [r10+{BYTES_PER_ROW}*2+16],xmm0
        ec530_panel_end:
        ''',
        'publish':'',
        'references':references,
    }
    upload=emit(lambda address:make_stub(address,base,base+state,base+state+CONTROL,
                         base+layout,base+layout+24,panel,canvas))
    add_unwind(upload,embed(b'',1),UNWIND_UPLOAD)
    uploads=[base+upload]
    for record,texture in ((LEFT_RECORD,LEFT_IMAGE),(RIGHT_RECORD,RIGHT_IMAGE),(REAR_RECORD,REAR_IMAGE)):
        mirror=emit(lambda address:upload_image(address,base,base+state,record,texture,base+layout))
        add_unwind(mirror,embed(b'',1),UNWIND_UPLOAD)
        uploads.append(base+mirror)
    if loader_display:
        uploads.extend(base+loader_display[key] for key in ('dashboard_upload','tablet_upload'))
    scheduler=emit(lambda address:schedule_mirrors(address,base,base+state,uploads,rear_camera=True))
    add_unwind(scheduler,embed(b'',1),UNWIND_SCHEDULER)
    call(SCHEDULER_SITE,RESOURCE_READ,scheduler)
    return {'ec530_screen':state,'ec530_texture_upload':upload,'ec530_display_scheduler':scheduler}
