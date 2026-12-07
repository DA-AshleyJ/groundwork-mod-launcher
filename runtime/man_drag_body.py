"""Manually secure or release a grounded MAN flatbed on the drag hook."""
from struct import pack

from runtime.man_drag_geometry import PARKED_BIND_Y_DELTA_M, qmul, rotate, rotate_constant
from runtime.man_drag_hooklift import flatbed_restraint
from runtime.man_wagon_drag import MAN_FLATBED, NATIVE_PLATFORM


NATIVE_BIND_TRAILER = 0x1478918E0
NATIVE_REMOVE_EQUIPMENT = 0x147CDAEC0
NATIVE_TERRAIN_HEIGHT = 0x1479C4DF0
BODY_LOOKUP_SITE = 0x147EA68E5
BODY_LOOKUP_ORIGINAL = bytes.fromhex("41807df80174d4")
BODY_BOUNDS_SITE = 0x14788D6C1
BODY_BOUNDS_ORIGINAL = bytes.fromhex("410f2e50500f87fffeffff")
GROUND_ALLOWANCE_M = .20
PICKUP_ALLOWANCE_M = .27
MIN_ROTATION_DOT = .9961947  # Eight degrees of total misalignment at the pin.
ROLLER_RADIUS_M = .18
FLATBED_MASS_KG = 1800.0


def patch_drag_body_retention(jump, stub, compare, *, drawbar_id, track):
    """Use the calibrated hook travel and allow cargo on this drag's flatbed."""
    # The unequal-length lookup path keeps the owning trailer in R12, passed
    # through the stock restraint validator and native string comparisons.
    if len(drawbar_id) == len(MAN_FLATBED):
        raise ValueError("The drag and flatbed must have different stable ID lengths.")
    owner = f"""
        cmp byte ptr [r12+0x230],{NATIVE_PLATFORM}
        jne rejected
        cmp qword ptr [r12+0x50],{len(drawbar_id)}
        jne rejected
        mov r10,qword ptr [r12+0x48]
        test r10,r10
        jz rejected
        {compare("r10", drawbar_id, "rejected")}
    """
    # The snapshot marks a trailer occupied if it contains its own secured
    # goods/equipment. The stock lookup normally rejects every such candidate.
    lookup = stub(f"""
        cmp byte ptr [r13-8],1
        jne accepted
        cmp rbx,{len(MAN_FLATBED)}
        jne rejected
        {compare("r14", MAN_FLATBED, "rejected")}
        {owner}
    accepted:
        jmp {BODY_LOOKUP_SITE + len(BODY_LOOKUP_ORIGINAL)}
    rejected:
        jmp 0x147ea68c0
    """, {}, BODY_LOOKUP_SITE)
    jump(BODY_LOOKUP_SITE, BODY_LOOKUP_ORIGINAL, lookup)

    # Only extend the rearward Z envelope. Native finite, width, height,
    # quaternion, duplicate-ownership and stable-ID checks still execute.
    minimum_z = min(flatbed_restraint(sample, track["deck_offset_m"])[1][2]
                    for sample in track["samples"]) - .025
    bounds = stub(f"""
        ucomiss xmm2,dword ptr [r8+0x50]
        jbe accepted
        cmp byte ptr [rdx+0x40],2
        jne rejected
        cmp qword ptr [rdx+0x10],{len(MAN_FLATBED)}
        jne rejected
        mov r10,qword ptr [rdx+8]
        test r10,r10
        jz rejected
        {compare("r10", MAN_FLATBED, "rejected")}
        {owner}
        movss xmm4,dword ptr [rdx+0x38]
        ucomiss xmm4,dword ptr [rip+minimum_z]
        jb rejected
        ucomiss xmm4,xmm2
        jae rejected
    accepted:
        jmp {BODY_BOUNDS_SITE + len(BODY_BOUNDS_ORIGINAL)}
    rejected:
        jmp 0x14788d5cb
    minimum_z: .float {minimum_z}
    """, {}, BODY_BOUNDS_SITE)
    jump(BODY_BOUNDS_SITE, BODY_BOUNDS_ORIGINAL, bounds)


def _floats(label, values):
    packed = pack("<4f", *values)
    return label + ": .byte " + ",".join(map(str, packed))


def build_drag_body_toggle(stub, compare, *, drawbar_id, track):
    """Return a Win64 function (world, hitched drag) -> whether the lock changed."""
    lower = track["samples"][-1]
    deck_offset = track["deck_offset_m"]
    deck_q, deck_p = flatbed_restraint(lower, deck_offset)
    inverse_q = tuple(-axis for axis in deck_q[:3]) + (deck_q[3],)
    pickup = tuple(lower["pickup_pin"][:2]) + (lower["pickup_pin"][2] + deck_offset,)
    bar_parked = rotate(tuple(a-b for a,b in zip(pickup, deck_p, strict=True)), inverse_q)
    bar_loading = (bar_parked[0], bar_parked[1] - PARKED_BIND_Y_DELTA_M, bar_parked[2])
    axle_x, axle_y, axle_z = lower["axle"]

    # Keep the target body ID separate from the owner's heap-allocated match.
    # Scratch 0x20-0x40 is reserved for stack arguments at native call sites.
    return stub(f"""
        sub rsp,0xf8
        mov qword ptr [rsp+0x48],rcx
        mov qword ptr [rsp+0x50],rdx
        mov qword ptr [rsp+0x58],0
        mov qword ptr [rsp+0x60],0
        cmp dword ptr [rdx],1
        jne failed
        cmp byte ptr [rdx+0x230],{NATIVE_PLATFORM}
        jne failed
        cmp byte ptr [rdx+0x232],2
        jne failed
        cmp dword ptr [rdx+0x1e4],0x3f800000
        jne failed
        cmp qword ptr [rdx+0x50],{len(drawbar_id)}
        jne failed
        mov rax,qword ptr [rdx+0x48]
        test rax,rax
        jz failed
        {compare("rax", drawbar_id, "failed")}

        mov r8,qword ptr [rcx+0x29f0]
        mov r9,qword ptr [rcx+0x29f8]
        mov r10,r8
    find_body:
        test r9,r9
        jz found_body
        cmp qword ptr [r10],0
        jne next_body
        cmp byte ptr [r10+0x230],0
        jne next_body
        mov al,byte ptr [r10+0x232]
        test al,al
        je body_mode_ready
        cmp al,4
        jne next_body
    body_mode_ready:
        cmp qword ptr [r10+0x50],{len(MAN_FLATBED)}
        jne next_body
        mov rax,qword ptr [r10+0x48]
        test rax,rax
        jz next_body
        {compare("rax", MAN_FLATBED, "next_body")}
        cmp qword ptr [rsp+0x58],0
        jne failed
        mov qword ptr [rsp+0x58],r10
    next_body:
        add r10,0x238
        dec r9
        jmp find_body

    found_body:
        cmp qword ptr [rsp+0x58],0
        je failed
        mov r9,qword ptr [rcx+0x29f8]
    find_existing_owner:
        test r9,r9
        jz check_ground
        mov r10,qword ptr [r8+0x80]
        mov r11,qword ptr [r8+0x78]
    find_equipment:
        test r10,r10
        jz next_owner
        cmp byte ptr [r11+0x40],2
        jne next_equipment
        cmp qword ptr [r11+0x10],{len(MAN_FLATBED)}
        jne next_equipment
        mov rax,qword ptr [r11+8]
        test rax,rax
        jz next_equipment
        {compare("rax", MAN_FLATBED, "next_equipment")}
        cmp r8,rdx
        jne failed
        cmp qword ptr [rsp+0x60],0
        jne failed
        mov qword ptr [rsp+0x60],r11
    next_equipment:
        add r11,0x48
        dec r10
        jmp find_equipment
    next_owner:
        add r8,0x238
        dec r9
        jmp find_existing_owner

    check_ground:
        {rotate_constant("rdx", 0x178, "roller_ground")}
        movups xmm1,xmmword ptr [rdx+0x188]
        addps xmm3,xmm1
        movups xmmword ptr [rsp+0xd0],xmm3
        movaps xmm1,xmm3
        movaps xmm2,xmm3
        shufps xmm2,xmm2,0xaa
        lea rcx,[rcx+0x1958]
        call {NATIVE_TERRAIN_HEIGHT}
        subss xmm0,dword ptr [rsp+0xd4]
        movups xmm1,xmmword ptr [rip+absolute_mask]
        andps xmm0,xmm1
        ucomiss xmm0,dword ptr [rip+ground_allowance]
        jp failed
        ja failed
        cmp qword ptr [rsp+0x60],0
        jne release

        mov rdx,qword ptr [rsp+0x50]
        {rotate_constant("rdx", 0x178, "pickup")}
        movups xmm1,xmmword ptr [rdx+0x188]
        addps xmm3,xmm1
        movups xmmword ptr [rsp+0x70],xmm3
        {qmul("rdx+0x178", "rip+deck_rotation", "rsp+0x90")}
        {rotate_constant("rdx", 0x178, "deck_translation")}
        movups xmm1,xmmword ptr [rdx+0x188]
        addps xmm3,xmm1
        movups xmmword ptr [rsp+0xa0],xmm3

        mov r10,qword ptr [rsp+0x58]
        movups xmm0,xmmword ptr [r10+0x178]
        movups xmm1,xmmword ptr [rsp+0x90]
        dpps xmm0,xmm1,0xf1
        movups xmm1,xmmword ptr [rip+absolute_mask]
        andps xmm0,xmm1
        ucomiss xmm0,dword ptr [rip+minimum_alignment]
        jb failed
        cmp byte ptr [r10+0x232],0
        je parked_pin
        {rotate_constant("r10", 0x178, "bar_loading")}
        jmp compare_pin
    parked_pin:
        {rotate_constant("r10", 0x178, "bar_parked")}
    compare_pin:
        movups xmm1,xmmword ptr [r10+0x188]
        addps xmm3,xmm1
        movups xmm1,xmmword ptr [rsp+0x70]
        subps xmm3,xmm1
        dpps xmm3,xmm3,0x71
        ucomiss xmm3,dword ptr [rip+pickup_allowance_squared]
        jp failed
        ja failed

        movss xmm0,dword ptr [rip+base_mass]
        xorps xmm1,xmm1
        cmp dword ptr [r10+0x90],2
        je sum_extras
        movss xmm2,dword ptr [r10+0xa4]
        maxss xmm2,xmm1
        addss xmm0,xmm2
    sum_extras:
        mov rcx,qword ptr [r10+0x68]
        mov rax,qword ptr [r10+0x60]
    next_extra:
        test rcx,rcx
        jz bind
        movss xmm2,dword ptr [rax+0x1c]
        maxss xmm2,xmm1
        addss xmm0,xmm2
        add rax,0x38
        dec rcx
        jmp next_extra
    bind:
        movss dword ptr [rsp+0x30],xmm0
        mov dword ptr [rsp+0x38],0
        mov byte ptr [rsp+0x40],1
        lea rax,[rsp+0xa0]
        mov qword ptr [rsp+0x20],rax
        lea rax,[rsp+0x90]
        mov qword ptr [rsp+0x28],rax
        mov rcx,qword ptr [rsp+0x50]
        mov edx,2
        mov r8,qword ptr [r10+0x48]
        mov r9,qword ptr [r10+0x50]
        call {NATIVE_BIND_TRAILER}
        cmp al,0xe
        jne failed

        mov r10,qword ptr [rsp+0x58]
        cmp byte ptr [r10+0x232],4
        jne publish_attached_pose
        movss xmm5,dword ptr [rip+parked_shift]
        call shift_payload
    publish_attached_pose:
        mov byte ptr [r10+0x232],0
        mov dword ptr [r10+0x1e4],0
        jmp publish_pose

    release:
        mov r10,qword ptr [rsp+0x58]
        cmp byte ptr [r10+0x232],0
        jne failed
        mov rcx,qword ptr [rsp+0x50]
        mov rax,qword ptr [rcx+0x80]
        mov qword ptr [rsp+0xe0],rax
        add rcx,0x70
        lea rdx,[rsp+0xb0]
        mov qword ptr [rdx],2
        mov rax,qword ptr [r10+0x48]
        mov qword ptr [rdx+0x10],rax
        mov rax,qword ptr [r10+0x50]
        mov qword ptr [rdx+0x18],rax
        mov r8d,1
        call {NATIVE_REMOVE_EQUIPMENT}
        mov rdx,qword ptr [rsp+0x50]
        mov rax,qword ptr [rsp+0xe0]
        cmp qword ptr [rdx+0x80],rax
        jae failed

        mov r10,qword ptr [rsp+0x58]
        movups xmm0,xmmword ptr [r10+0x178]
        movups xmmword ptr [rsp+0x90],xmm0
        {rotate_constant("r10", 0x178, "release_shift")}
        movups xmm1,xmmword ptr [r10+0x188]
        addps xmm3,xmm1
        movups xmmword ptr [rsp+0xa0],xmm3
        movss xmm5,dword ptr [rip+loading_shift]
        call shift_payload
        mov byte ptr [r10+0x232],4
        mov dword ptr [r10+0x1e4],0x3f800000

    publish_pose:
        movups xmm0,xmmword ptr [rsp+0x90]
        movups xmmword ptr [r10+0x178],xmm0
        movups xmmword ptr [r10+0x1ac],xmm0
        movups xmm0,xmmword ptr [rsp+0xa0]
        movlps qword ptr [r10+0x188],xmm0
        movlps qword ptr [r10+0x1bc],xmm0
        movhlps xmm1,xmm0
        movss dword ptr [r10+0x190],xmm1
        movss dword ptr [r10+0x1c4],xmm1
        xorps xmm0,xmm0
        movups xmmword ptr [r10+0x194],xmm0
        movlps qword ptr [r10+0x1a4],xmm0
        movups xmmword ptr [r10+0x1c8],xmm0
        movlps qword ptr [r10+0x1d8],xmm0
        mov word ptr [r10+0x22c],0x101
        mov eax,1
        jmp done
    failed:
        xor eax,eax
    done:
        add rsp,0xf8
        ret

    shift_payload:
        cmp dword ptr [r10+0x90],2
        je move_extras
        movss xmm0,dword ptr [r10+0xac]
        addss xmm0,xmm5
        movss dword ptr [r10+0xac],xmm0
    move_extras:
        mov rcx,qword ptr [r10+0x68]
        mov rax,qword ptr [r10+0x60]
    move_next_extra:
        test rcx,rcx
        jz payload_shifted
        movss xmm0,dword ptr [rax+0x24]
        addss xmm0,xmm5
        movss dword ptr [rax+0x24],xmm0
        add rax,0x38
        dec rcx
        jmp move_next_extra
    payload_shifted:
        ret

    {_floats("roller_ground", (axle_x, axle_y - ROLLER_RADIUS_M, axle_z + deck_offset, 0.0))}
    {_floats("pickup", (*pickup, 0.0))}
    {_floats("deck_rotation", deck_q)}
    {_floats("deck_translation", (*deck_p, 0.0))}
    {_floats("bar_loading", (*bar_loading, 0.0))}
    {_floats("bar_parked", (*bar_parked, 0.0))}
    {_floats("release_shift", (0.0, PARKED_BIND_Y_DELTA_M, 0.0, 0.0))}
    absolute_mask: .long 0x7fffffff,0x7fffffff,0x7fffffff,0x7fffffff
    ground_allowance: .float {GROUND_ALLOWANCE_M}
    pickup_allowance_squared: .float {PICKUP_ALLOWANCE_M ** 2}
    minimum_alignment: .float {MIN_ROTATION_DOT}
    base_mass: .float {FLATBED_MASS_KG}
    parked_shift: .float {PARKED_BIND_Y_DELTA_M}
    loading_shift: .float {-PARKED_BIND_Y_DELTA_M}
    """, {}, None)
