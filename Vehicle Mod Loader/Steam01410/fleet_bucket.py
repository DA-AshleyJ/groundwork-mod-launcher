"""Steam 0.1.4.10, scoped to numbered fleet spawns."""
from struct import pack, unpack_from

SIZES = {b'volvo-ec530el':4.2,b'volvo-ec950el':7.65,b'volvo-l120h':9.5,b'volvo-ewr130e':.73}

def install(base, pe, routes, match, thunk, patch, rel, embed):
    from runtime.vehicle_dealer_ids import STEAM_01410_LOADER_IDS
    active = [(name,kind,SIZES[name]) for _,(ident,kind,_,_) in routes
              if (name:=ident.split(b'-',3)[-1]) in SIZES]
    if not active:
        return {}
    def bits(v):
        return int.from_bytes(pack('<f',v),'little')
    def choose(record, action, default):
        # Record expressions use the original stack pointer plus 40 bytes.
        code = f'pushfq\npush rax\npush r9\npush r10\npush r11\n{record}\n'
        for n,(name,kind,value) in enumerate(active):
            code += f'cmp byte ptr [r9+0x616],{kind}\njne next{n}\n'
            code += match('r9',8,16,b'runtime-spawn-',b'-'+name,f'digit{n}',f'next{n}')
            code += f'\n{action(n,kind,value)}\njmp finish\nnext{n}:\n'
        return code+default+'\nfinish:\npop r11\npop r10\npop r9\npop rax\npopfq\n'
    def hook(site,code,size=7):
        dest=thunk(code+f'\njmp {base+site+size}',hook_inside=site)
        patch(site,pe.get_data(site,size),rel(b'\xe9',site,dest)+b'\x90'*(size-5))
    tables={}
    for site,record in (
        (0x3f6979d,'mov r9,[rsp+0xd8]'),(0x47d51cf,'mov r9,rax'),
        (0x4872036,'mov r9,rdx'),(0x4baf51b,'mov r9,r12'),
        (0x739ca78,'mov r9,r14'),(0x739d199,'mov r9,r15'),
        (0x748a126,'mov r9,rsi'),(0x748c969,'mov r9,rsi'),
        (0x74f3e98,'mov r9,rdi'),(0x7559902,'mov r9,[rbp+0x2b8]'),
        (0x7cd5427,'mov r9,rax')):
        raw=pe.get_data(site,7)
        reg={0x05:'rax',0x0d:'rcx',0x15:'rdx'}[raw[2]]
        stock=site+7+unpack_from('<i',raw,3)[0]
        def load(n,k,v):
            target=stock
            if n>=0:
                key=(stock,n)
                if key not in tables:
                    buf=bytearray(pe.get_data(stock,124))
                    assert buf[k*4:k*4+4]==pack('<f',{0:1.45,15:2.7,25:3.3}[k])
                    buf[k*4:k*4+4]=pack('<f',v)
                    tables[key]=embed(buf,4)
                target=tables[key]
            # Relative displacement from the call site via the builder relocation helper.
            label=f'tab{n+1}'
            refs[label]=target
            return f'lea {reg},[rip+{label}]'+('\nmov [rsp+24],rax' if reg=='rax' else '')
        refs={}
        code=choose(record,load,load(-1,None,None))
        dest=thunk(code+f'jmp {base+site+7}',hook_inside=site,refs=refs)
        patch(site,raw,rel(b'\xe9',site,dest)+b'\x90\x90')
    def call(site,old,code):
        patch(site,rel(b'\xe8',site,old),rel(b'\xe8',site,thunk(code)))
    def set_value(n,k,v):
        return f'mov eax,{bits(v)}\nmovd xmm0,eax\nmov qword ptr [rsp+24],{k}'
    for site in (0x4bb1efd,0x4bb4cad,0x4bb73d2):
        code=choose('mov r9,[rbp+0x1e60]',set_value,'jmp fallback')
        call(site,0x78ef270,code+'ret\nfallback:\npop r11\npop r10\npop r9\npop rax\npopfq\njmp 0x1478ef270')
    for site,old in ((0x4c86518,0x78ef260),(0x4c865fc,0x78ef270)):
        code=''
        for n,(name,k,v) in enumerate(active):
            code+=f'cmp cl,{STEAM_01410_LOADER_IDS[name.decode()]}\njne next{n}\nmov eax,{bits(v)}\nmovd xmm0,eax\nmovzx eax,cl\nret\nnext{n}:\n'
        call(site,old,code+f'jmp {base+old}')
    # Eighth argument ends at +0x40. Pass a per-call override in the following slot.
    code=choose('lea r9,[rbp+0xe88]',lambda n,k,v:f'mov dword ptr [rsp+0x70],{bits(v)}','mov dword ptr [rsp+0x70],0')
    call(0x760366d,0x7530d50,code+'jmp 0x147530d50')
    hook(0x7531988,'movss xmm14,[rax+rcx*4]\ncmp dword ptr [rbp+0x380],0\nje done\nmovss xmm14,[rbp+0x380]\ndone:',6)
    return {'bucket_m3':{name.decode():v for name,k,v in active}}
