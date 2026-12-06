"""Texture canvas and number drawing helpers for the Volvo dash."""
import struct

from keystone import Ks, KS_ARCH_X86, KS_MODE_64


WIDTH, HEIGHT = 256, 160
BYTES_PER_ROW = WIDTH * 4
BYTE_COUNT = BYTES_PER_ROW * HEIGHT
TAG = bytes.fromhex("12232cff152b35ff13252fff172e39ff")
DASH_TAG = bytes.fromhex("132933ff182f3aff1a303dff192c3dff")
MPS_TO_MPH = 2.2369362920544
MEMCPY = 0x9474850
QUEUE_WRITE = 0x911C360
RESOURCE_READ = 0x602F130
LOOKUP = 0x1FC4DF0
RESERVED_STATE = 0x200

FIELDS = {
    "speed": {"image": "dashboard", "tile": [48, 102], "positions": [[8, 14], [56, 14]]},
    "rpm": {"image": "dashboard", "tile": [32, 86], "positions": [[118, 30], [150, 30], [182, 30], [214, 30]]},
    "payload": {"image": "tablet", "tile": [32, 52], "positions": [[20, 54], [68, 54], [100, 54]]},
    "fill": {"image": "tablet", "tile": [13, 22], "positions": [[194, 108], [207, 108], [220, 108]]},
}

def probe_stub(origin, data, prepare, asset_slot, site_index, *, secondary_tag=None, secondary_offset=0):
    tag_left, tag_right = struct.unpack("<QQ", TAG)
    miss = "resume"
    next_tag = ""
    if secondary_tag is not None:
        second_left, second_right = struct.unpack("<QQ", secondary_tag)
        miss = "check_second"
        next_tag = f"""
        jmp identified
    check_second:
        mov r10, {second_left:#x}
        cmp qword ptr [r11], r10
        jne resume
        mov r10, {second_right:#x}
        cmp qword ptr [r11 + 8], r10
        jne resume
        add rax, {secondary_offset:#x}
        lock inc dword ptr [rax + 8]
        lock inc dword ptr [rax + 12]
        """

    # The call remains a call. The stub tail-jumps to its original target,
    # preserving all four register arguments, stack arguments and return address.
    # RAX/R10/R11 and flags are volatile at the original Win64 call boundary.
    asm = f"""
        lea rax, [rip + {data - (origin + 7):#x}]
        lock inc dword ptr [rax + 8]
        cmp dword ptr [rdx + 0xa0], {WIDTH}
        jne resume
        cmp dword ptr [rdx + 0xa4], {HEIGHT}
        jne resume
        cmp dword ptr [rdx + 0xa8], 1
        jne resume
        cmp qword ptr [rdx + 0x10], {BYTE_COUNT}
        jne resume
        mov r10, 0x8000000000000000
        cmp qword ptr [rdx], r10
        je resume
        mov r11, qword ptr [rdx + 8]
        test r11, r11
        je resume
        lock inc dword ptr [rax + 12]
        mov r10, {tag_left:#x}
        cmp qword ptr [r11], r10
        jne {miss}
        mov r10, {tag_right:#x}
        cmp qword ptr [r11 + 8], r10
        jne {miss}
        {next_tag}
    identified:
        movzx r10d, byte ptr [rbp + {asset_slot:#x}]
        cmp r10d, 1
        ja resume
        mov dword ptr [rax + 20], {site_index}
        mov dword ptr [rax + 24], {WIDTH}
        mov dword ptr [rax + 28], {HEIGHT}
        mov dword ptr [rax + 32], 1
        mov qword ptr [rax + 56], {BYTE_COUNT}
        test r10d, r10d
        jnz uuid_id
        mov dword ptr [rax + 36], 0
        mov r10, qword ptr [rbp + {asset_slot + 4:#x}]
        mov qword ptr [rax + 40], r10
        mov qword ptr [rax + 48], 0
        jmp publish
    uuid_id:
        mov r10, qword ptr [rbp + {asset_slot:#x}]
        mov qword ptr [rax + 36], r10
        mov r10, qword ptr [rbp + {asset_slot + 8:#x}]
        mov qword ptr [rax + 44], r10
        movzx r10d, byte ptr [rbp + {asset_slot + 16:#x}]
        mov dword ptr [rax + 52], r10d
    publish:
        lock inc dword ptr [rax + 16]
    resume:
        jmp {prepare:#x}
    """
    machine, _ = Ks(KS_ARCH_X86, KS_MODE_64).asm(asm, origin)
    return bytes(machine)


def f32_bits(value):
    return struct.unpack("<I",struct.pack("<f",value))[0]


def rgba(rgb):
    return int.from_bytes(bytes.fromhex(rgb)+bytes([255]), "little")


def draw_number(label, value_slot, image_marker, atlas_marker, slots, tile_width, tile_height,
                *, blank_left=None, decimal_gap=None, skip_blanks=False):
    row_bytes = tile_width*4
    row_copy = []
    for i in range(row_bytes//16):
        row_copy.append(f"movups xmm0, [r11 + {i*16}]")
        row_copy.append(f"movups [r10 + {i*16}], xmm0")
    remaining = row_bytes % 16
    if remaining:
        move = {4:"movd",8:"movq"}[remaining]
        end = row_bytes-remaining
        row_copy.extend((f"{move} xmm5, [r11 + {end}]", f"{move} [r10 + {end}], xmm5"))
    blank = ""
    if blank_left is not None:
        emit_blank = f"jmp {label}_finish" if skip_blanks else "mov edx, 10"
        blank = f"""
        cmp dword ptr [rsp + 0x78], {blank_left}
        ja {label}_glyph
        test eax, eax
        jne {label}_glyph
        test edx, edx
        jne {label}_glyph
        {emit_blank}
    {label}_glyph:
        """
    gap = ""
    if decimal_gap is not None:
        after_slot, extra_pixels = decimal_gap
        gap = f"""
        cmp dword ptr [rsp + 0x78], {after_slot}
        jne {label}_advance
        sub qword ptr [rsp + 0x80], {extra_pixels*4}
    {label}_advance:
        """
    return f"""
        mov eax, [rsp + {value_slot:#x}]
        mov [rsp + 0x70], eax
        lea r10, [rip + {image_marker:#x}]
        mov [rsp + 0x80], r10
        mov dword ptr [rsp + 0x78], {slots}
    {label}_digit:
        mov eax, [rsp + 0x70]
        xor edx, edx
        mov ecx, 10
        div ecx
        mov [rsp + 0x70], eax
        {blank}
        imul rdx, rdx, {row_bytes*tile_height}
        lea r11, [rip + {atlas_marker:#x}]
        add r11, rdx
        mov r10, [rsp + 0x80]
        mov ecx, {tile_height}
    {label}_row:
        {chr(10).join(row_copy)}
        add r11, {row_bytes}
        add r10, {BYTES_PER_ROW}
        dec ecx
        jnz {label}_row
    {label}_finish:
        {gap}
        sub qword ptr [rsp + 0x80], {row_bytes}
        dec dword ptr [rsp + 0x78]
        jnz {label}_digit
    """


def background_copy(base):
    return f"""
        lea rcx, [rip + 0x71430018]
        lea rdx, [rip + 0x71430019]
        mov r8d, {BYTE_COUNT}
        call {base+MEMCPY:#x}
    """


def dash_panel(base, canvas, art, glyphs):
    speed = FIELDS["speed"]
    rpm = FIELDS["rpm"]
    speed_x, speed_y = speed["positions"][-1]
    rpm_x, rpm_y = rpm["positions"][-1]
    sample = f"""
        movss xmm0, dword ptr [r10 + 4]
        ucomiss xmm0, xmm0
        jp done
        movd eax, xmm0
        and eax, 0x7fffffff
        movd xmm0, eax
        mov eax, {f32_bits(MPS_TO_MPH):#x}
        movd xmm1, eax
        mulss xmm0, xmm1
        mov eax, {f32_bits(99.):#x}
        movd xmm1, eax
        minss xmm0, xmm1
        mov eax, {f32_bits(.5):#x}
        movd xmm1, eax
        addss xmm0, xmm1
        cvttss2si eax, xmm0
        mov [rsp + 0x90], eax
        mov eax, [rsp + 0x74]
    """
    return {
        "sample":sample,
        "changed":"jne changed\nmov eax,[rsp + 0x90]\ncmp eax,[r11 + 96]\njne changed\njmp done",
        "paint":background_copy(base)
                +draw_number("mph",0x90,0x71430011,0x71430012,len(speed["positions"]),*speed["tile"])
                +draw_number("rpm",0x74,0x71430013,0x71430014,len(rpm["positions"]),*rpm["tile"]),
        "publish":"mov eax,[rsp + 0x90]\nmov [r11 + 96],eax",
        "references":{
            0x71430011:canvas+speed_y*BYTES_PER_ROW+speed_x*4, 0x71430012:glyphs[tuple(speed["tile"])],
            0x71430013:canvas+rpm_y*BYTES_PER_ROW+rpm_x*4, 0x71430014:glyphs[tuple(rpm["tile"])],
            0x71430018:canvas, 0x71430019:art,
        },
    }


def tablet_panel(base, canvas, art, large, small):
    sample = f"""
        movss xmm0,dword ptr [r10 + 8]
        movss xmm2,dword ptr [r10 + 12]
        xorps xmm1,xmm1
        ucomiss xmm0,xmm1
        jb done
        ucomiss xmm2,xmm1
        jbe done
        mov eax,{f32_bits(100.):#x}
        movd xmm4,eax
        movaps xmm3,xmm0
        divss xmm3,xmm2
        mulss xmm3,xmm4
        minss xmm3,xmm4
        mov eax,{f32_bits(.5):#x}
        movd xmm1,eax
        addss xmm3,xmm1
        cvttss2si eax,xmm3
        mov [rsp + 0x8c],eax
        mulss xmm0,xmm4
        mov eax,{f32_bits(999.):#x}
        movd xmm2,eax
        minss xmm0,xmm2
        addss xmm0,xmm1
        cvttss2si eax,xmm0
        mov [rsp + 0x94],eax
        xor eax,eax
        mov [rsp + 0x74],eax
    """
    bar_width = 216
    track = f"""
        imul eax,dword ptr [rsp + 0x8c],{bar_width}
        add eax,50
        xor edx,edx
        mov ecx,100
        div ecx
        mov r8d,eax
        lea r9,[rip + 0x71430017]
        mov ecx,9
    texture_track_row:
        xor edx,edx
    texture_track_column:
        mov eax,{rgba("28424b"):#x}
        mov r11d,{rgba("e2bb66"):#x}
        cmp edx,r8d
        cmovb eax,r11d
        mov [r9 + rdx*4],eax
        inc edx
        cmp edx,{bar_width}
        jb texture_track_column
        add r9,{BYTES_PER_ROW}
        dec ecx
        jnz texture_track_row
    """
    return {
        "sample":sample,
        "changed":"""jne changed
        mov eax,[rsp + 0x94]
        cmp eax,[r11 + 100]
        jne changed
        mov eax,[rsp + 0x8c]
        cmp eax,[r11 + 104]
        jne changed
        jmp done""",
        "paint":background_copy(base)
                +draw_number("bucket",0x94,0x71430011,0x71430012,3,32,52,decimal_gap=(2,16))
                +draw_number("percent",0x8c,0x71430013,0x71430014,3,13,22,blank_left=2,skip_blanks=True)
                +track,
        "publish":"""mov eax,[rsp + 0x94]
        mov [r11 + 100],eax
        mov eax,[rsp + 0x8c]
        mov [r11 + 104],eax""",
        "references":{
            0x71430011:canvas+54*BYTES_PER_ROW+100*4, 0x71430012:large,
            0x71430013:canvas+108*BYTES_PER_ROW+220*4, 0x71430014:small,
            0x71430017:canvas+138*BYTES_PER_ROW+20*4,
            0x71430018:canvas, 0x71430019:art,
        },
    }


def schedule(origin, base, dash, tablet):
    # Retain the verified render-query stack result and re-use it for both uploads.
    asm = f"""
        sub rsp,0x38
        mov [rsp + 0x20],rcx
        call {base+RESOURCE_READ:#x}
        mov [rsp + 0x28],rax
        mov rcx,[rsp + 0x20]
        call {dash:#x}
        mov rcx,[rsp + 0x20]
        call {tablet:#x}
        mov rax,[rsp + 0x28]
        add rsp,0x38
        ret
    """
    return bytes(Ks(KS_ARCH_X86,KS_MODE_64).asm(asm,origin)[0])


def make_stub(origin, base, state, rpm, layout, extent, panel, canvas):
    marks = {
        0x71430001: state,
        0x71430002: rpm,
        0x71430005: layout,
        0x71430006: extent,
        0x71430007: canvas,
    }
    marks.update(panel["references"])
    asm = f"""
        sub rsp, 0x98
        mov [rsp + 0x50], rcx
        xor eax, eax
        mov [rsp + 0x58], rax
        lea r11, [rip + 0x71430001]
        mov [rsp + 0x60], r11
        lock inc dword ptr [r11 + 64]
        mov rax, [rsp + 0x50]
        mov rax, [rax]
        test rax, rax
        jz done
        mov rax, [rax]
        test rax, rax
        jz done
        mov rax, [rax + 0x10]
        test rax, rax
        jz done
        add rax, 0x10
        mov [rsp + 0x68], rax
        mov eax, [r11 + 16]
        test eax, eax
        jz done
        mov [rsp + 0x88], eax
        lock inc dword ptr [r11 + 68]
        cmp byte ptr [r11 + 36], 0
        jne done
        cmp qword ptr [r15 + 0x18], 0
        je done
        lea r10, [rip + 0x71430002]
        movss xmm0, dword ptr [r10]
        xorps xmm1, xmm1
        ucomiss xmm0, xmm1
        jb done
        mov eax, 0x461c3c00
        movd xmm1, eax
        ucomiss xmm0, xmm1
        ja done
        mov eax, 0x3f000000
        movd xmm1, eax
        addss xmm0, xmm1
        cvttss2si eax, xmm0
        mov [rsp + 0x70], eax
        mov [rsp + 0x74], eax
        {panel["sample"]}
        cmp eax, [r11 + 84]
        jne changed
        mov eax, [rsp + 0x88]
        cmp eax, [r11 + 88]
        {panel["changed"]}
    changed:
        lock inc dword ptr [r11 + 72]
        mov rax, [r11 + 40]
        mov r9, 0xc0ac29b7c97c50dd
        xor rax, r9
        mov rcx, 0x9dc0fe5cef68def1
        mul rcx
        xor rdx, rax
        mov rax, 0xf1dc419e76b8b5c6
        xor rdx, rax
        mov rax, rdx
        mul r9
        mov r8, rdx
        xor r8, rax
        mov rcx, [r15]
        mov rdx, [r15 + 8]
        lea r9, [r11 + 36]
        call {base+LOOKUP:#x}
        test rax, rax
        jz done
        mov r11, [rsp + 0x60]
        lock inc dword ptr [r11 + 76]
        lea r10, [rax - 0x160]
        cmp dword ptr [r10 + 0x58], {WIDTH}
        jne bad_descriptor
        cmp dword ptr [r10 + 0x5c], {HEIGHT}
        jne bad_descriptor
        cmp dword ptr [r10 + 0x60], 1
        jne bad_descriptor
        test byte ptr [r10 + 0x7c], 2
        jz bad_descriptor
        add rax, -0xd0
        cmp qword ptr [rax], 0
        je bad_descriptor
        mov [rsp + 0x30], rax
        xorps xmm0, xmm0
        movups xmmword ptr [rsp + 0x38], xmm0
        mov dword ptr [rsp + 0x48], 0

        {panel["paint"]}
        lea rax, [rip + 0x71430005]
        mov [rsp + 0x20], rax
        lea rax, [rip + 0x71430006]
        mov [rsp + 0x28], rax
        mov rcx, [rsp + 0x68]
        lea rdx, [rsp + 0x30]
        lea r8, [rip + 0x71430007]
        mov r9d, {BYTE_COUNT}
        call {base+QUEUE_WRITE:#x}
        mov r11, [rsp + 0x60]
        mov eax, [rsp + 0x74]
        mov [r11 + 84], eax
        mov eax, [rsp + 0x88]
        mov [r11 + 88], eax
        {panel["publish"]}
        lock inc dword ptr [r11 + 80]
        jmp done
    bad_descriptor:
        lock inc dword ptr [r11 + 92]
    done:
        mov rax, [rsp + 0x58]
        add rsp, 0x98
        ret
    """
    machine = bytearray(Ks(KS_ARCH_X86, KS_MODE_64).asm(asm, origin)[0])
    for marker, target in marks.items():
        placeholder = struct.pack("<I", marker)
        offset = machine.index(placeholder)
        if machine.count(placeholder) != 1:
            raise ValueError("Ambiguous Co-Pilot reference marker")
        struct.pack_into("<i", machine, offset, target-origin-offset-4)
    return machine
