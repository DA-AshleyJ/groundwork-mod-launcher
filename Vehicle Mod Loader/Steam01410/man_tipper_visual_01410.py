
"""Drive the MAN's authored tipper joints from its attached stock actor."""
from struct import iter_unpack, pack, pack_into

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pefile

from uk_solver_01410 import append_uk_section, append_unwind_table, section_origin

# The stock K440 constructor adds this single front hoist after building the
# vehicle model. The MAN body already provides its own two under-bed rams.
STOCK_HOIST_SITE = 0x4819AD4
STOCK_HOIST_CALL = "e867b8f6ff"
STOCK_HOIST = 0x4785340
MAN_MODEL_NODE = b"MAN_DrawbarCoupling\0"


def omit_man_stock_hoist(append, machine, jump):
    """Skip the stock hoist only when this render model has the MAN marker."""
    base = 0x140000000
    marker = append(MAN_MODEL_NODE, 1)
    # The native constructor already uses this model's ordered node-name tree
    # to find its tipper joint. Reuse its root, depth and key layout here.
    route = machine(f"""
        mov r10,qword ptr [rbp+0x9c0]
        mov r11,qword ptr [rbp+0x970]
        cmp r11,8
        ja stock
    scan_node:
        test r10,r10
        jz stock
        xor edx,edx
    find_key:
        movzx r8d,word ptr [r10+0x16a]
        cmp r8d,11
        ja stock
        cmp rdx,r8
        jae descend
        lea rax,[rdx+rdx*2]
        mov rcx,qword ptr [r10+rax*8+0x10]
        mov rax,qword ptr [r10+rax*8+0x18]
        lea r9,[rip+man_model_marker]
    compare_key:
        mov r8b,byte ptr [r9]
        test r8b,r8b
        jz marker_end
        test rax,rax
        jz next_key
        test rcx,rcx
        jz stock
        cmp byte ptr [rcx],r8b
        jb next_key
        ja descend
        inc rcx
        inc r9
        dec rax
        jmp compare_key
    marker_end:
        test rax,rax
        jz done
        jmp descend
    next_key:
        inc edx
        jmp find_key
    descend:
        test r11,r11
        jz stock
        dec r11
        mov r10,qword ptr [r10+rdx*8+0x170]
        jmp scan_node
    stock:
        mov rcx,qword ptr [rbp+0xa38]
        mov rdx,qword ptr [rbp+0xa40]
        mov r8,qword ptr [rbp+0x948]
        mov r9d,9
        call {base+STOCK_HOIST}
    done:
        jmp {base+STOCK_HOIST_SITE+5}
    """, {"man_model_marker":marker}, STOCK_HOIST_SITE)
    jump(STOCK_HOIST_SITE, STOCK_HOIST_CALL, route)

SITE = 0x3AE148A
RESUME = 0x3AE1491
MERGE = 0x3AE2A57
PARENT = 0x3AE0990
STOCK = bytes.fromhex("0fb68630020000")
NATIVE_NODE_DISPATCH = bytes.fromhex("0fb68630020000488d0dd0817606486304814801c84c8b8c24d8000000ffe0")
NATIVE_TRANSFORM_MERGE = bytes.fromhex("4c8b4424384c8b6c2468f3410f1045100f2ec60fb65c244f4c8b9424e8")


def apply_man_tipper_visual(image,compiled,hook_track=None,*,man=True,uk_tipper=False,volume_refs=None):
    from man_flatbed_contacts_01410 import append_contacts

    pe=pefile.PE(data=image,fast_load=True)
    if not man:
        if hook_track is not None or not uk_tipper:
            raise ValueError("Expected the UK-only trailer contacts")
        dll=pefile.PE(data=compiled)
        if getattr(dll,"DIRECTORY_ENTRY_IMPORT",None) or getattr(dll,"DIRECTORY_ENTRY_BASERELOC",None):
            raise ValueError("The trailer contacts must be import-free and position-independent")
        origin,padding,tail=section_origin(pe,image)
        content=bytearray(dll.get_memory_mapped_image())
        wrappers=append_contacts(image,pe,dll,content,origin,man=False,uk_tipper=True)
        pack_into("<II",image,*append_unwind_table(pe,dll,content,origin,wrappers))
        append_uk_section(image,pe,content,origin,padding,tail)
        return None
    for address, expected in ((SITE,NATIVE_NODE_DISPATCH),(MERGE-10,NATIVE_TRANSFORM_MERGE)):
        if pe.get_data(address,len(expected))!=expected:
            raise ValueError(f"Unexpected Steam 0.1.4.10 trailer renderer at {address:#x}")

    dll = pefile.PE(data=compiled)
    if getattr(dll, "DIRECTORY_ENTRY_IMPORT", None) or getattr(dll, "DIRECTORY_ENTRY_BASERELOC", None):
        raise ValueError("The tipper visuals must be import-free and position-independent")
    body, = [symbol.address for symbol in dll.DIRECTORY_ENTRY_EXPORT.symbols
             if symbol.name == b"ManTipperDraw"]
    origin, padding, tail = section_origin(pe, image)
    content = bytearray(dll.get_memory_mapped_image())
    asm = Ks(KS_ARCH_X86, KS_MODE_64)
    transfer = ""
    track_rva = 0
    if hook_track:
        from man_truck_hooklift_01410 import PART_COUNT, TRACK_BYTES
        if len(hook_track) != (PART_COUNT+1)*TRACK_BYTES:
            raise ValueError("Unexpected Tarwick body-transfer pose table")
        content.extend(bytes(-len(content)%16))
        track_rva = origin + len(content)
        content.extend(hook_track[-TRACK_BYTES:])
        transfer = "lea r10,[rip+0x11223344]; mov [rsp+0x28],r10"
    else:
        transfer = "mov qword ptr [rsp+0x28],0"
    # Reserve a separate input just after DrawPose. Equipment state is
    # created later in assembly, so resolve this reference in the actuator.
    fill = "mov dword ptr [rsp+0xec],0"
    if track_rva and volume_refs is not None:
        fill = "mov eax,[rip+0x4a6b5859]; mov [rsp+0xec],eax"
    bridge = origin + len(content)
    registers = ("rax", "rcx", "rdx", "r8", "r9", "r10")
    save = "\n".join(f"mov [rsp+{0x30+i*8}], {r}" for i, r in enumerate(registers))
    load = "\n".join(f"mov {r}, [rsp+{0x30+i*8}]" for i, r in enumerate(registers))
    save_sse = "\n".join(f"movups [rsp+{0x70+16*i}], xmm{i}" for i in range(6))
    load_sse = "\n".join(f"movups xmm{i}, [rsp+{0x70+16*i}]" for i in range(6))
    stub = bytearray(asm.asm(f"""
        sub rsp, 0xf8
        {save}
        {save_sse}
        mov rcx, rsi
        mov rdx, [rsp+0x160]
        mov r8, [rsp+0x1d8]
        mov r9, [rsp+0x158]
        lea r10, [rsp+0xd0]
        mov [rsp+0x20], r10
        {transfer}
        {fill}
        call {origin + body}
        test eax,eax
        jz original
        movups xmm12, [rsp+0xd0]
        movq xmm6, [rsp+0xe0]
        movss xmm9, [rsp+0xe8]
    original:
        mov r11d, eax
        {load_sse}
        {load}
        add rsp, 0xf8
        ret
    """, bridge)[0])
    if stub[:7]!=bytes.fromhex("4881ecf8000000"):
        raise ValueError("Unexpected Tarwick tipper visual assembler output")
    if track_rva:
        operand = stub.index(pack("<I",0x11223344))
        pack_into("<i",stub,operand,track_rva-(bridge+operand+4))
    if track_rva and volume_refs is not None:
        volume_refs.append(bridge+stub.index(pack("<I",0x4a6b5859)))
    content.extend(stub)
    trampoline = origin + len(content)
    entry = bytes(asm.asm(f"""
        call {bridge}
        test r11d,r11d
        mov r11, [rsp+0x58]
        jz stock
        mov r8, [rsp+0x38]
        mov r13, [rsp+0x68]
        jmp {MERGE}
    stock:
        movzx eax, byte ptr [rsi+0x230]
        jmp {RESUME}
    """, trampoline)[0])
    content.extend(entry)
    content.extend(bytes(-len(content) % 4))

    exception = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
    parent, = (item for item in iter_unpack("<III", pe.get_data(exception.VirtualAddress, exception.Size))
               if item[0] == PARENT and item[0] < SITE < item[1])
    outer_frame = pe.get_data(parent[2], 4)[3:4]
    bridge_unwind = origin + len(content)
    content.extend(bytes.fromhex("0107020007011f00"))
    trampoline_unwind = origin + len(content)
    content.extend(bytes.fromhex("210000") + outer_frame + pack("<III", *parent))
    contact_wrappers = append_contacts(image,pe,dll,content,origin,man=True,uk_tipper=uk_tipper,track=track_rva)
    fields = append_unwind_table(pe, dll, content, origin,
                                 [(bridge, bridge + len(stub), bridge_unwind),
                                  (trampoline, trampoline + len(entry), trampoline_unwind),
                                  *contact_wrappers])
    pack_into("<II", image, *fields)
    at = pe.get_offset_from_rva(SITE)
    image[at:at + len(STOCK)] = (b"\xe9" + pack("<i", trampoline - SITE - 5)).ljust(len(STOCK), b"\x90")
    append_uk_section(image, pe, content, origin, padding, tail)
    return trampoline
