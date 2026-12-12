"""Apply the original authored drawbar calibration on Steam 0.1.4.10."""
from hashlib import sha256
from struct import pack, pack_into

from man_drawbar_01410 import BASE, drawbar_ids, matching, numbered
from uk_tipper_dealer_01410 import UK_PREFIX

STOCK_ROW = 0xB2785E8
PHYSICS_TABLE = 0xB3D97E8
VISUAL_TABLE = 0xA234D80
STOCK_ROW_SHA256 = "baa347a1d10f9f67ef54d9805db4048fcc04239233b5f668cf7d682c95aa54ea"
DECK_OFFSET = 5.278 - 8.05
CALIBRATION = {
    0x08:1.13, 0x0C:DECK_OFFSET-.14, 0x10:1.327,
    0x24:3600.0, 0x28:14000.0, 0x34:.69, 0x38:5.278,
    0x3C:1.327, 0x44:5.3, 0x48:DECK_OFFSET+2.65,
    0x4C:2.48, 0x50:8.39,
    0x60:DECK_OFFSET+3.52, 0x64:DECK_OFFSET+2.885, 0x68:DECK_OFFSET+2.25,
    0x6C:-1.02, 0x70:1.02, 0x74:.485,
}

# The aggregate tipper reuses the stock platform-trailer physics row. Its
# published GLB has a 1.160 m kingpin, 0.526 m tyres and three axle pivots at
# +0.188, -1.082 and -2.352 m. The stock row puts every tyre about 1.69 m
# behind its visible wheel and gives them a 0.399 m radius.
UK_CALIBRATION = {
    0x34: 1.160, 0x60: 0.188, 0x64: -1.082, 0x68: -2.352,
    0x6C: -1.035, 0x70: 1.035, 0x74: 0.526,
}

DIRECT = (
    (0x73ED799,"488d05","rax","qword ptr [rbp+0x6be0]"),
    (0x73EF6D6,"488d05","rax","rdi"),
    (0x75485C0,"488d05","rax","rcx+rax"),
    (0x7548760,"488d05","rax","rcx+rax"),
    (0x7548DEA,"488d05","rax","rcx+rax"),
    (0x790A420,"488d0d","rcx","r10"),
    (0x790C474,"488d05","rax","rcx"),
    (0x791558D,"488d05","rax","r13"),
    (0x7916D40,"488d05","rax","r13"),
    (0x791A615,"488d05","rax","rbx"),
    (0x791B9C1,"488d15","rdx","rbx"),
)
INDEXED = (
    (0x3AF8458,"488d05","rax","4a8b34f0","rsi","r15",VISUAL_TABLE),
    (0x3AF8534,"488d05","rax","4a8b04f0","rax","r15",VISUAL_TABLE),
    (0x3AE2ECF,"488d15","rdx","488b0cca","rcx","r8",VISUAL_TABLE),
    (0x4487BCD,"4c8d15","r10","498b04c2","rax","qword ptr [rdx]",VISUAL_TABLE),
    (0x73ECCCC,"488d05","rax","4a8b14c0","rdx","rsi",PHYSICS_TABLE),
    (0x73ECED6,"488d0d","rcx","4a8b0cc1","rcx","rsi",PHYSICS_TABLE),
    (0x73ECF3C,"488d15","rdx","488b04c2","rax","rsi",PHYSICS_TABLE),
    (0x73EF03A,"488d0d","rcx","488b04c1","rax","rdx",PHYSICS_TABLE),
    (0x73FFD24,"488d0d","rcx","488b04c1","rax","rsi",PHYSICS_TABLE),
    (0x7426D48,"488d0d","rcx","488b04c1","rax","r14",PHYSICS_TABLE),
    (0x74D25AD,"488d0d","rcx","4c8b34c1","r14","r12",PHYSICS_TABLE),
    (0x79065D8,"488d15","rdx","488b0cca","rcx","rsi",PHYSICS_TABLE),
    (0x7906768,"488d0d","rcx","488b3cc1","rdi","r12",PHYSICS_TABLE),
    (0x7908928,"488d0d","rcx","488b04c1","rax","rbx",PHYSICS_TABLE),
    (0x790BE74,"488d15","rdx","4c8b04ca","r8","r14",PHYSICS_TABLE),
    (0x790FCE7,"488d15","rdx","488b04ca","rax","rdi",PHYSICS_TABLE),
    (0x791242D,"488d0d","rcx","488b04c1","rax","rbp",PHYSICS_TABLE),
    (0x791283B,"488d0d","rcx","488b04c1","rax","rdi+rsi",PHYSICS_TABLE),
    (0x7912F75,"488d0d","rcx","488b04c1","rax","rbp",PHYSICS_TABLE),
    (0x7914147,"488d0d","rcx","488b1cc1","rbx","rsi+rdi",PHYSICS_TABLE),
    (0x7914B57,"488d05","rax","4a8b3cc0","rdi","rsi",PHYSICS_TABLE),
    (0x7914D39,"488d0d","rcx","4a8b0cc1","rcx","rsi",PHYSICS_TABLE),
    (0x7914D8B,"488d15","rdx","488b04c2","rax","rsi",PHYSICS_TABLE),
    (0x7916748,"488d0d","rcx","488b04c1","rax","r15",PHYSICS_TABLE),
    (0x791877E,"488d0d","rcx","4c8b3408","r14","rdi",PHYSICS_TABLE),
    (0x791A82C,"488d0d","rcx","488b04c1","rax","rbx",PHYSICS_TABLE),
    (0x791BB2C,"488d0d","rcx","4a8b0cf1","rcx","rbx",PHYSICS_TABLE),
    (0x791CA35,"488d0d","rcx","488b04c1","rax","rsi",PHYSICS_TABLE),
    (0x791D17C,"488d15","rdx","488b04c2","rax",("qword ptr [rsp+0x40]",-0x1a0),PHYSICS_TABLE),
)
DEFERRED = (
    (0x4B80E08,"0fb606498b04c7","","rax","rsi-0x230","r11"),
    (0x73749B3,"440fb68c10300200004f8b0cc8","","r9","rax+rdx","r11"),
    (0x7395B66,"4f8b14d3","0f57f6","r10","r8+r9","rdx"),
    (0x7466B96,"488b04c1","0f57c9","rax","rsi","r11"),
    (0x75634E4,"488b04c1","4c8b8380000000","rax","rbx","r11"),
    (0x791A025,"4c8b04c2","0f57d2","r8","rcx","r11"),
)
RANGE_CAPTURE = (0x791BD1C,"f30f10b1e0010000")
RANGE_SELECT = (0x791BD77,"4c8d256adaab03")
RANGE_USE = (0x791BE25,"4b8b04fcf30f105838")

def install_drawbar_calibration(read,append,machine,jump,compare,*,allow_legacy=False,
                                drawbar=True,uk_tipper=False,dada=0):
    original=read(STOCK_ROW,0x94)
    if sha256(original).hexdigest()!=STOCK_ROW_SHA256:
        raise ValueError("Unexpected 0.1.4.10 stock trailer calibration")
    def calibrated(changes):
        payload=bytearray(original)
        for offset,value in changes.items():
            pack_into("<f",payload,offset,value)
        return append(payload,16)
    row=calibrated(CALIBRATION) if drawbar else None
    uk_row=calibrated(UK_CALIBRATION) if uk_tipper else None
    if uk_tipper:
        # The suspension also sweeps tyres against a hard-coded stock
        # loading platform independently of the driveable height query.
        # A UK aggregate body has no ramps for vehicles to drive onto.
        # Limit the miss to the two wheel-sweep callers. Leave cargo,
        # equipment and the actual bed solids available to their callers.
        site=0x7910B93
        signature="440fb6923002000031c0"
        for caller in (0x737508C,0x7375167):
            if read(caller,5)!=b"\xe8"+pack("<i",0x7910B30-caller-5):
                raise ValueError("The native trailer tyre sweep changed.")
        if read(0x7911C29,5)!=bytes.fromhex("89014889c8"):
            raise ValueError("The native trailer tyre result changed.")
        route=machine(f"""
            movzx r10d,byte ptr [rdx+0x230]
            xor eax,eax
            cmp r10b,1
            jne stock
            lea r11,[rip+first]
            cmp [rsp+0x448],r11
            je check_uk
            lea r11,[rip+next]
            cmp [rsp+0x448],r11
            jne stock
        check_uk:
            {numbered(compare,'qword ptr [rdx+0x48]','qword ptr [rdx+0x50]',
                      'r11',UK_PREFIX,'stock','tipper_digit')}
            jmp {BASE+0x7911C29}
        stock:
            jmp {BASE+0x7910B9D}
        """,{"first":0x7375091,"next":0x737516C},site)
        jump(site,signature,route)
    if dada:
        from dada_sweep import install
        install(machine, jump, compare, dada)
    names=drawbar_ids(allow_legacy) if drawbar else ()
    sites=[]
    for site,opcode,destination,record in DIRECT:
        signature=bytes.fromhex(opcode)+pack("<i",STOCK_ROW-site-7)
        sites.append((site,destination,"","",destination,record,"r11",STOCK_ROW,signature.hex()))
    for site,opcode,table,load,destination,record,native in INDEXED:
        signature=bytes.fromhex(opcode)+pack("<i",native-site-7)+bytes.fromhex(load)
        sites.append((site,table,load,"",destination,record,"r11",native,signature.hex()))
    for site,load,replay,destination,record,scratch in DEFERRED:
        sites.append((site,None,load,replay,destination,record,scratch,None,load+replay))
    site,signature=RANGE_SELECT
    sites.append((site,"r12","4f8b24fc","","r12","r12","r10",PHYSICS_TABLE,signature))
    for site,table,load,replay,destination,record,scratch,native,signature in sites:
        offset=0
        if isinstance(record,tuple):
            record,offset=record
            record=record.replace("rsp+0x40","rsp+0x48")
        identifier=next(reg for reg in ("r10","r11","rcx","rax","rdx")
                        if reg not in (scratch,destination,table))
        capture=(f"mov {scratch},{record}" if record.startswith("qword")
                 else f"lea {scratch},[{record}]")
        if offset:
            capture+=f"\nlea {scratch},[{scratch}{offset:+#x}]"
        stock=f"lea {table},[rip+stock]" if table else ""
        load_bytes=".byte "+",".join(map(str,bytes.fromhex(load))) if load else ""
        replay_bytes=".byte "+",".join(map(str,bytes.fromhex(replay))) if replay else ""
        refs={}
        if drawbar:
            refs["drawbar_row"]=row
        if uk_tipper:
            refs["uk_row"]=uk_row
        if native is not None:
            refs["stock"]=native
        uk_select=f"""
            {numbered(compare,f'qword ptr [{scratch}+0x48]',f'qword ptr [{scratch}+0x50]',
                      identifier,UK_PREFIX,'check_drawbar','uk_row_digit')}
            lea {destination},[rip+uk_row]
            jmp finish
        check_drawbar:
        """ if uk_tipper else ""
        drawbar_select=f"""
            {matching(compare,scratch,0x48,0x50,identifier,names,'authored','check_dada','row_id')}
        authored:
            lea {destination},[rip+drawbar_row]
            jmp finish
        check_dada:
        """ if drawbar else ""
        from uk_tipper_dealer_01410 import DADA
        prefix=DADA.prefix
        p=len(prefix)
        dada_select=f"""
            mov {identifier},qword ptr [{scratch}+0x48]
            test {identifier},{identifier}
            je finish
            mov {scratch},qword ptr [{scratch}+0x50]
            sub {scratch},{p+1}
            cmp {scratch},1
            ja finish
            {compare(identifier,prefix,'finish')}
            test {scratch},{scratch}
            jnz two
            movzx {scratch},byte ptr [{identifier}+{p}]
            sub {scratch},48
            cmp {scratch},9
            ja finish
            jmp chosen
        two:
            movzx {scratch},byte ptr [{identifier}+{p}]
            sub {scratch},49
            cmp {scratch},1
            ja finish
            imul {scratch},{scratch},10
            movzx {identifier},byte ptr [{identifier}+{p+1}]
            sub {identifier},48
            cmp {identifier},9
            ja finish
            lea {scratch},[{scratch}+{identifier}+10]
            cmp {scratch},27
            ja finish
        chosen:
            imul {scratch},{scratch},160
            lea {destination},[rip+dada_row]
            add {destination},{scratch}
        """
        if dada:refs["dada_row"]=dada+2048
        route=machine(f"""
            pushfq
            push {scratch}
            push {identifier}
            {capture}
            {stock}
            {load_bytes}
            cmp byte ptr [{scratch}+0x230],1
            jne finish
            {uk_select}
            {drawbar_select}
            {dada_select if dada else ""}
        finish:
            pop {identifier}
            pop {scratch}
            popfq
            {replay_bytes}
            jmp {BASE+site+len(bytes.fromhex(signature))}
        """,refs,site,extra_stack=(1+sum(2 if reg.startswith("r1") else 1
                                         for reg in (scratch,identifier)),24))
        jump(site,signature,route)

    for (site,signature), replay in (
        (RANGE_CAPTURE,"mov r12,rcx; movss xmm6,dword ptr [rcx+0x1e0]"),
        (RANGE_USE,"mov rax,r12; movss xmm3,dword ptr [rax+0x38]"),
    ):
        route=machine(f"{replay}\njmp {BASE+site+len(bytes.fromhex(signature))}",{},site)
        jump(site,signature,route)
