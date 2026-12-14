"""Connect the EC530EL leveller and its cab texture to Steam 0.1.4.10."""
from pathlib import Path
from struct import pack
from zipfile import ZipFile

from volvo_dash_01410 import PREPARE, PREPARE_SITES, SCHEDULER_SITE, UNWIND_SCHEDULER, UNWIND_UPLOAD
from volvo_dash_draw import (
    BYTE_COUNT, BYTES_PER_ROW, HEIGHT, RESOURCE_READ, WIDTH, draw_number,
    make_stub, rgba,
)
from .mirror_bridge import MIRROR_PROC, MIRROR_FRAME, REAR_SIZE, prepare, schedule_mirrors, upload_image
from .mirror_bridge import (
    LEFT_RECORD, RIGHT_RECORD, REAR_RECORD, LEFT_IMAGE, RIGHT_IMAGE, REAR_IMAGE,
    EC950_PROC, EC950_FRAME, EC950_SIZE, EC950_INSTRUMENT_RECORD, EC950_REAR_RECORD,
    EC950_INSTRUMENT_IMAGE, EC950_REAR_IMAGE,
    Q52_PROC, Q52_FRAME, Q52_SIZE, Q52_INSTRUMENT_RECORD, Q52_INSTRUMENT_IMAGE,
    Q52_LEFT_RECORD, Q52_RIGHT_RECORD, Q52_LEFT_IMAGE, Q52_RIGHT_IMAGE,
    EC950_LEFT_RECORD, EC950_RIGHT_RECORD, EC950_LEFT_IMAGE, EC950_RIGHT_IMAGE,
)

ROOT=Path(__file__).resolve().parent
DLL='ec530_levelling.dll'
CONTROL=0x180
RESOLVER=0x1F0
GEOMETRY_PROC=0x208
AUDIO_READY_PROC=0x210
CANVAS=0x800
TICK=0x745CCD0
TICK_CALLS=(0x73EBEEC,0x73EC334)
CHECK_STACK=0x9473AF0
FRAME=0x13B8


def initial_state(*,ec950=False,q52=False):
    data=bytearray(Q52_SIZE if q52 else EC950_SIZE if ec950 else REAR_SIZE)
    data[:8]=b'VOLVOLCD'
    data[80:108]=pack('<7I',0,0xffffffff,0,0,0xffffffff,0xffffffff,0xffffffff)
    data[CONTROL:CONTROL+4]=pack('<I',0x7fc00000)
    return data


def controller(base,state,imports,embed,thunk,patch,rel,*,rig=None,ec530=True,ec950=None,
               ec950_rig=None,q52=False):
    def symbol(name):
        return imports[name]-base

    path_rva=embed(DLL.encode('utf-16le')+b'\0\0',2)
    name=b'ec530_input' if ec530 else b'scania_input'
    if ec950:
        name=b'ec530_input_with_cameras'
    elif rig is not None:
        name=b'ec530_input_with_rig'
    name_rva=embed(name+b'\0',1)
    refs=dict(
        check_stack=CHECK_STACK, path=path_rva, export_name=name_rva,
        load_library=symbol(b'LoadLibraryExW'), get_export=symbol(b'GetProcAddress'),
        loaded_function=state+RESOLVER, loaded_success=state+RESOLVER,
        loaded_error=state+RESOLVER, control=state+CONTROL,
    )
    saved_rcx=0x30
    saved_rdx=0x38
    pass_args=[]
    if rig is not None or ec950:
        # Win64 stack arguments seven and eight occupy the old RCX/RDX save slots.
        saved_rcx=0x60
        if rig is None:
            pass_args.append('mov qword ptr [rsp+0x30],0')
        else:
            refs['dig_rig']=embed(rig.dig_assist.pack(),4)
            pass_args.extend(('lea rax,[rip+dig_rig]','mov [rsp+0x30],rax'))
    if ec950:
        saved_rdx=0x68
        from ec530_rig import ec950_dig_assist
        import fw30x

        def pack_camera(item):
            camera = item["cabin_display"]
            return (pack("<I9f", ec530, *camera["rear_eye"], *camera["rear_forward"],
                         *camera["rear_up"]) + ec950_dig_assist(item).pack())

        # The active machine selects its own camera and Dig Assist geometry in the DLL.
        rigs = fw30x.rigs() or {fw30x.X96: ec950_rig}
        configs = b"".join(pack_camera(rigs[key]) if key in rigs else pack("<I100x", ec530)
                           for key in (fw30x.X96, fw30x.ID, fw30x.LARGE))
        if len(configs) != 3 * 104:
            raise ValueError("Unexpected excavator camera layout")
        refs['camera_config']=embed(configs,4)
        pass_args.extend(('lea rax,[rip+camera_config]','mov [rsp+0x38],rax'))

    render_exports=[]
    if ec530:
        render_exports.append(('ec530',b'ec530_mirrors',MIRROR_PROC))
    if ec950:
        render_exports.append(('ec950',b'ec950_all_displays',EC950_PROC))
        render_exports.append(('ec950_geometry',b'ec950_bucket_geometry',GEOMETRY_PROC))
    if q52:
        render_exports.append(('q52',b'q52_display',Q52_PROC))
    render_exports.append(('audio_ready',b'ec950_audio_ready',AUDIO_READY_PROC))
    render_exports.append(('truck_ready',b'scania_audio_ready',0x218))
    load_exports=[]
    for key,export,offset in render_exports:
        refs[f'{key}_name']=embed(export+b'\0',1)
        refs[f'{key}_proc']=state+offset
        refs[f'{key}_lookup']=symbol(b'GetProcAddress')
        load_exports.append(f"""
            mov rcx,[rsp+0x58]
            lea rdx,[rip+{key}_name]
            lea rax,[rip+{key}_lookup]
            call qword ptr [rax]
            lea r11,[rip+{key}_proc]
            mov [r11],rax
        """)
    refs['controller_again']=state+RESOLVER
    load_exports.append('lea r11,[rip+controller_again]\nmov rax,[r11]')
    exports=''.join(load_exports)
    arguments='\n'.join(pass_args)
    assembly=f'''
        mov eax,{FRAME}
        lea r11,[rip+check_stack]
        call r11
        sub rsp,rax
        mov [rsp+{saved_rcx:#x}],rcx
        mov [rsp+{saved_rdx:#x}],rdx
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
        {exports}
    call_controller:
        mov [rsp+0x50],rax
        mov dword ptr [rsp+0x20],0
        mov eax,[rsp+0x1370]
        mov [rsp+0x28],eax
        mov rcx,[rsp+{saved_rcx:#x}]
        mov rdx,[rsp+{saved_rdx:#x}]
        lea r8,[rip+control]
        lea r9,[rsp+0x70]
        {arguments}
        call qword ptr [rsp+0x50]
        mov [rsp+{saved_rdx:#x}],rax
        jmp native_tick
    failed:
        lea r11,[rip+loaded_error]
        mov qword ptr [r11],-1
    native_tick:
        mov rcx,[rsp+{saved_rcx:#x}]
        mov rdx,[rsp+{saved_rdx:#x}]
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


def _ec530_instrument(base,state,layout,emit,embed,add_unwind):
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
    return upload


def display(base,state,embed,patch,add_unwind,*,loader_display=None,ec530=True,ec950=None,q52=False):
    def call(site,old,new):
        rel=lambda destination: b'\xe8'+pack('<i',destination-site-5)
        patch(site,rel(old),rel(new))

    def emit(factory):
        address=embed(b'')
        if embed(factory(base+address))!=address:
            raise ValueError("Instrument code alignment changed")
        return address

    for i,(site,slot) in enumerate(PREPARE_SITES,1):
        following=loader_display['prepare_hooks'][i-1] if loader_display else PREPARE
        hook=emit(lambda address:prepare(address,base+state,base+following,slot,i,ec530=ec530,ec950=ec950,q52=q52))
        call(site,PREPARE,hook)

    layout=embed(pack('<Q4I3I',0,1,BYTES_PER_ROW,1,HEIGHT,WIDTH,HEIGHT,1))
    witness={}
    textures=[]
    uploads=[]
    if ec530:
        upload=_ec530_instrument(base,state,layout,emit,embed,add_unwind)
        witness.update(ec530_screen=state,ec530_texture_upload=upload)
        uploads.append(base+upload)
        textures.extend((record,texture,MIRROR_FRAME) for record,texture in (
            (LEFT_RECORD,LEFT_IMAGE),(RIGHT_RECORD,RIGHT_IMAGE),(REAR_RECORD,REAR_IMAGE),
        ))
    if ec950:
        witness.update(
            ec950_instrument=state+EC950_INSTRUMENT_RECORD,
            ec950_rear=state+EC950_REAR_RECORD,
            ec950_instrument_image=state+EC950_INSTRUMENT_IMAGE,
            ec950_rear_image=state+EC950_REAR_IMAGE,
            ec950_frame=state+EC950_FRAME,
            ec950_left=state+EC950_LEFT_RECORD,
            ec950_right=state+EC950_RIGHT_RECORD,
            ec950_left_image=state+EC950_LEFT_IMAGE,
            ec950_right_image=state+EC950_RIGHT_IMAGE,
        )
        textures.extend(((EC950_INSTRUMENT_RECORD,EC950_INSTRUMENT_IMAGE,EC950_FRAME),
                         (EC950_REAR_RECORD,EC950_REAR_IMAGE,EC950_FRAME),
                         (EC950_LEFT_RECORD,EC950_LEFT_IMAGE,EC950_FRAME),
                         (EC950_RIGHT_RECORD,EC950_RIGHT_IMAGE,EC950_FRAME)))
    if q52:
        witness.update(q52_instrument=state+Q52_INSTRUMENT_RECORD,
                       q52_instrument_image=state+Q52_INSTRUMENT_IMAGE,
                       q52_frame=state+Q52_FRAME, q52_left=state+Q52_LEFT_RECORD,
                       q52_right=state+Q52_RIGHT_RECORD, q52_left_image=state+Q52_LEFT_IMAGE,
                       q52_right_image=state+Q52_RIGHT_IMAGE)
        textures.extend(((Q52_INSTRUMENT_RECORD,Q52_INSTRUMENT_IMAGE,Q52_FRAME),
                         (Q52_LEFT_RECORD,Q52_LEFT_IMAGE,Q52_FRAME),
                         (Q52_RIGHT_RECORD,Q52_RIGHT_IMAGE,Q52_FRAME)))
    for record,texture,frame in textures:
        surface=emit(lambda address:upload_image(address,base,base+state,record,texture,base+layout,frame=frame))
        add_unwind(surface,embed(b'',1),UNWIND_UPLOAD)
        uploads.append(base+surface)
    if loader_display:
        uploads.extend(base+loader_display[key] for key in ('dashboard_upload','tablet_upload'))
        if 'scania_speed_upload' in loader_display:
            uploads.append(base+loader_display['scania_speed_upload'])
    scheduler=emit(lambda address:schedule_mirrors(address,base,base+state,uploads,ec530=ec530,ec950=bool(ec950),q52=q52))
    add_unwind(scheduler,embed(b'',1),UNWIND_SCHEDULER)
    call(SCHEDULER_SITE,RESOURCE_READ,scheduler)
    if ec530:
        witness['ec530_display_scheduler']=scheduler
    if ec950:
        witness['ec950_display_scheduler']=scheduler
    if q52:
        witness['q52_display_scheduler']=scheduler
    return witness
