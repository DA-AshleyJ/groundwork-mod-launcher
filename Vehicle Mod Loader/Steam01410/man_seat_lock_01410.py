
"""Lock the verified coupled MAN hook body's native body frame to its owner."""
from dataclasses import dataclass
from struct import iter_unpack,pack,pack_into

from keystone import KS_ARCH_X86,KS_MODE_64,Ks
import pefile

from man_drawbar_01410 import MOUNTED_BODIES, compare_bytes, matching
from uk_solver_01410 import append_uk_section,relative_call,section_origin

TRUCK_POSE=0x784D450
POSE_SIGNATURE=bytes.fromhex("5657534881ecc0000000440f29bc24b0000000")
TRUCK_ID=b"runtime-spawn-0-man8"
BODY_ID=b"runtime-low-loader-0"
GOOSENECK=(0.0,.3984,-9.8193)
FRAME=0xF8
FRAME_UNWIND=bytes.fromhex("0107020007011f00")


@dataclass(frozen=True)
class SeatSite:
    rva:int
    original:bytes
    context:bytes
    body:str
    fleet:str
    count:str


SITES=(
    SeatSite(0x73EF9A7,bytes.fromhex("0f138794010000"),bytes.fromhex("f30f118f9c010000"),"rdi","r14","[rbp+0x6b00]"),
    SeatSite(0x791738C,bytes.fromhex("410f138f94010000"),bytes.fromhex("f3410f11879c010000"),"r15","r12","rsi"),
)


def exact(register,ptr_offset,length_offset,identity):
    tests=[]
    for index in range(0,len(identity),8):
        chunk=identity[index:index+8]
        if len(chunk)==8:
            tests.append(f"mov r11, {int.from_bytes(chunk,'little')}\ncmp qword ptr [r10+{index}],r11\njne original")
        else:
            tests.extend(f"cmp byte ptr [r10+{index+n}],{value}\njne original"
                         for n,value in enumerate(chunk))
    return f"""
        cmp qword ptr [{register}+{length_offset}],{len(identity)}
        jne original
        mov r10,[{register}+{ptr_offset}]
        test r10,r10
        jz original
        {chr(10).join(tests)}
    """


def seat_callback(site):
    body=site.body
    general=("rax","rcx","rdx","r8","r9","r10","r11")
    stores=[f"mov [rsp+{0x50+8*i}],{register}" for i,register in enumerate(general)]
    loads=[f"mov {register},[rsp+{0x50+8*i}]" for i,register in enumerate(general)]
    stores += [f"movaps [rsp+{0x90+16*i}],xmm{i}" for i in range(6)]
    loads += [f"movaps xmm{i},[rsp+{0x90+16*i}]" for i in range(6)]
    return f"""
        sub rsp,{FRAME}
        {chr(10).join(stores)}
        cmp qword ptr [{body}],1
        jne original
        cmp byte ptr [{body}+0x230],0
        jne original
        cmp byte ptr [{body}+0x232],2
        jb original
        cmp byte ptr [{body}+0x232],5
        ja original
        {matching(compare_bytes,body,0x48,0x50,'r10',MOUNTED_BODIES,'seat_body','original','seat_body_id')}
    seat_body:
        mov rdx,[{body}+8]
        cmp rdx,{site.count}
        jae original
        test {site.fleet},{site.fleet}
        jz original
        imul rdx,rdx,0x620
        add rdx,{site.fleet}
        cmp byte ptr [rdx+0x616],9
        jne original
        bt qword ptr [rdx],63
        jc original
        {exact("rdx",8,0x10,TRUCK_ID)}
        mov eax,[rdx+0x5a0]
        mov [{body}+0x1e0],eax
        mov dword ptr [{body}+0x1e8],0
        lea rcx,[rsp+0x20]
        call {TRUCK_POSE}
        movups xmm0,[rsp+0x20]
        movups [{body}+0x178],xmm0
        movups [{body}+0x1ac],xmm0
        movups xmm1,[rip+mount]
        movaps xmm2,xmm0
        shufps xmm2,xmm2,0xc9
        movaps xmm3,xmm1
        shufps xmm3,xmm3,0xd2
        mulps xmm2,xmm3
        movaps xmm3,xmm0
        shufps xmm3,xmm3,0xd2
        movaps xmm4,xmm1
        shufps xmm4,xmm4,0xc9
        mulps xmm3,xmm4
        subps xmm2,xmm3
        addps xmm2,xmm2
        movaps xmm3,xmm0
        shufps xmm3,xmm3,0xc9
        movaps xmm4,xmm2
        shufps xmm4,xmm4,0xd2
        mulps xmm3,xmm4
        movaps xmm4,xmm0
        shufps xmm4,xmm4,0xd2
        movaps xmm5,xmm2
        shufps xmm5,xmm5,0xc9
        mulps xmm4,xmm5
        subps xmm3,xmm4
        shufps xmm0,xmm0,0xff
        mulps xmm2,xmm0
        addps xmm3,xmm2
        addps xmm3,xmm1
        addps xmm3,[rsp+0x30]
        movlps [{body}+0x188],xmm3
        movlps [{body}+0x1bc],xmm3
        shufps xmm3,xmm3,0xaa
        movss [{body}+0x190],xmm3
        movss [{body}+0x1c4],xmm3
    original:
        {chr(10).join(loads)}
        .byte {','.join(map(str,site.original))}
        add rsp,{FRAME}
        ret
    mount:
        .byte {','.join(map(str,pack('<4f',*GOOSENECK,0)))}
    """


def prepare_seat(image):
    pe=pefile.PE(data=image,fast_load=True)
    if pe.get_data(TRUCK_POSE,len(POSE_SIGNATURE))!=POSE_SIGNATURE:
        raise ValueError("Unexpected Steam 0.1.4.10 rigid chassis pose routine")
    for site in SITES:
        expected=site.original+site.context
        if pe.get_data(site.rva,len(expected))!=expected:
            raise ValueError(f"Unexpected Steam 0.1.4.10 seated native pose write at {site.rva:#x}")
    return pe


def apply_man_seat(image):
    pe=prepare_seat(image)
    origin,padding,tail=section_origin(pe,image)
    assembler=Ks(KS_ARCH_X86,KS_MODE_64)
    exceptions=pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    table=bytearray(pe.get_data(exceptions.VirtualAddress,exceptions.Size))
    content=bytearray()
    patches=[]
    for site in SITES:
        start=origin+len(content)
        code=bytes(assembler.asm(seat_callback(site),start)[0])
        content.extend(code)
        content.extend(bytes(-len(content)%4))
        unwind=origin+len(content)
        content.extend(FRAME_UNWIND)
        # The final 16 bytes are the immutable gooseneck datum.
        table.extend(pack("<III",start,start+len(code)-16,unwind))
        patches.append((site,relative_call(site.rva,start)))
    records=list(iter_unpack("<III",table))
    if records!=sorted(records):
        raise ValueError("Native Tarwick seat would disorder the PE unwind table")
    pack_into("<II",image,exceptions.get_file_offset(),origin+len(content),len(table))
    content.extend(table)
    for site,branch in patches:
        at=pe.get_offset_from_rva(site.rva)
        image[at:at+len(site.original)]=branch.ljust(len(site.original),b"\x90")
    append_uk_section(image,pe,content,origin,padding,tail)
    return tuple(site.rva for site in SITES)
