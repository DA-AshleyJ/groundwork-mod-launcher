"""Visual fit for the specifically checked 0.1.4.8 QA fixture read by Steam 0.1.4.10."""

from struct import pack

from authored_bodies import mounted_fit

STOCK_OWNER_POSE = 0x784D450
OWNER_POSE_BYTES = bytes.fromhex("5657534881ecc0000000")
LEGACY_UNWIND = bytes.fromhex("0107020007011d00")  # sub rsp, 0xe8
_NATIVE_DOCK = (0.0, .3984, -9.8193)
_PLAYTHROUGH_BODY_XZ = (-26.771713256835938, -161.73788452148438)
_PLAYTHROUGH_MAN_XZ = (-20.866666793823242, -153.89732360839844)


def _cross(dest, left, right, temp):
    return f"""
        pshufd {dest}, {left}, 0xc9
        pshufd {temp}, {right}, 0xd2
        mulps {dest}, {temp}
        pshufd {temp}, {left}, 0xd2
        pshufd {right}, {right}, 0xc9
        mulps {right}, {temp}
        subps {dest}, {right}
    """


def _rotate():
    # xmm0 = rotate(xmm1, xmm0), scratch xmm2-xmm5.
    return f"""
        movaps xmm4, xmm0
        {_cross("xmm2", "xmm1", "xmm4", "xmm3")}
        addps xmm2, xmm2
        pshufd xmm5, xmm1, 0xff
        mulps xmm5, xmm2
        addps xmm0, xmm5
        {_cross("xmm4", "xmm1", "xmm2", "xmm3")}
        addps xmm0, xmm4
    """


def _product():
    # xmm0 = xmm1 * xmm0 as quaternions, scratch xmm2-xmm5.
    return f"""
        pshufd xmm2, xmm1, 0xff
        pshufd xmm3, xmm0, 0xff
        mulps xmm2, xmm0
        mulps xmm3, xmm1
        addps xmm3, xmm2
        andps xmm3, xmmword ptr [rip+xyz_mask]
        movaps xmm2, xmm1
        dpps xmm2, xmm0, 0x78
        pshufd xmm4, xmm1, 0xff
        mulps xmm4, xmm0
        subps xmm4, xmm2
        andps xmm4, xmmword ptr [rip+w_mask]
        orps xmm3, xmm4
        {_cross("xmm2", "xmm1", "xmm0", "xmm5")}
        addps xmm3, xmm2
        movaps xmm0, xmm3
    """


def gate(fail):
    """Require the retained owner and original body/vehicle site, not a released body anywhere."""
    return f"""
        movss xmm0, dword ptr [rsi+0x188]
        subss xmm0, dword ptr [rip+expected_tip_x]
        andps xmm0, xmmword ptr [rip+absolute_mask]
        ucomiss xmm0, dword ptr [rip+max_drift]
        ja {fail}
        jp {fail}
        movss xmm0, dword ptr [rsi+0x190]
        subss xmm0, dword ptr [rip+expected_tip_z]
        andps xmm0, xmmword ptr [rip+absolute_mask]
        ucomiss xmm0, dword ptr [rip+max_drift]
        ja {fail}
        jp {fail}
        movss xmm0, dword ptr [rax+0x594]
        subss xmm0, dword ptr [rip+expected_man_x]
        andps xmm0, xmmword ptr [rip+absolute_mask]
        ucomiss xmm0, dword ptr [rip+max_drift]
        ja {fail}
        jp {fail}
        movss xmm0, dword ptr [rax+0x59c]
        subss xmm0, dword ptr [rip+expected_man_z]
        andps xmm0, xmmword ptr [rip+absolute_mask]
        ucomiss xmm0, dword ptr [rip+max_drift]
        ja {fail}
        jp {fail}
    """


def gate_literals(literal):
    return "\n".join((
        literal("expected_tip_x", pack("<f", _PLAYTHROUGH_BODY_XZ[0])),
        literal("expected_tip_z", pack("<f", _PLAYTHROUGH_BODY_XZ[1])),
        literal("expected_man_x", pack("<f", _PLAYTHROUGH_MAN_XZ[0])),
        literal("expected_man_z", pack("<f", _PLAYTHROUGH_MAN_XZ[1])),
        literal("max_drift", pack("<f", .125)),
        ".p2align 4",
        literal("absolute_mask", pack("<4I", *([0x7fffffff] * 4))),
    ))


def solve(base, literal):
    """Return the renderer's local tub pose in XMM6/XMM9/XMM12; RAX is the MAN."""
    quat, local = mounted_fit()
    destination = tuple(a + b for a, b in zip(_NATIVE_DOCK, local))
    caller = ("rcx", "rdx", "r8", "r9", "r10", "r11")
    stores = "".join(f"mov [rsp+{0x40+i*8}], {r}\n" for i, r in enumerate(caller))
    restores = "".join(f"mov {r}, [rsp+{0x40+i*8}]\n" for i, r in enumerate(caller))
    stores += "".join(f"movaps [rsp+{0x70+i*16}], xmm{i}\n" for i in range(6))
    restores += "".join(f"movaps xmm{i}, [rsp+{0x70+i*16}]\n" for i in range(6))
    return f"""
        sub rsp, 0xe8
        {stores}
        lea rcx, [rsp+0x20]
        mov rdx, rax
        call {base + STOCK_OWNER_POSE}
        movups xmm0, [rip+owner_local_origin]
        movaps xmm1, [rsp+0x20]
        {_rotate()}
        addps xmm0, xmmword ptr [rsp+0x30]
        movups xmm3, xmmword ptr [rsi+0x188]
        subps xmm0, xmm3
        movups xmm1, xmmword ptr [rsi+0x178]
        xorps xmm1, xmmword ptr [rip+conjugate]
        movaps [rsp+0xd0], xmm1
        {_rotate()}
        movaps xmm6, xmm0
        movhlps xmm9, xmm0
        movaps xmm0, [rsp+0x20]
        movaps xmm1, [rsp+0xd0]
        {_product()}
        movaps xmm1, xmm0
        movaps xmm0, xmmword ptr [rip+bind_inverse]
        {_product()}
        movaps xmm12, xmm0
        {restores}
        add rsp, 0xe8
        ret
        .p2align 4
        {literal('owner_local_origin', pack('<4f', *destination, 0))}
        {literal('bind_inverse', pack('<4f', *quat))}
        {literal('conjugate', pack('<4I', 0x80000000, 0x80000000, 0x80000000, 0))}
        {literal('xyz_mask', pack('<4I', 0xffffffff, 0xffffffff, 0xffffffff, 0))}
        {literal('w_mask', pack('<4I', 0, 0, 0, 0xffffffff))}
    """
