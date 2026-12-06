"""Shared drawbar geometry and native pose fragments for the launcher."""


PARKED_BIND_Y_DELTA_M = .180 - .09088485 - .515


def rotate(point, rotation):
    x, y, z, w = rotation
    a, b, c = point
    dx, dy, dz = 2 * (y*c-z*b), 2 * (z*a-x*c), 2 * (x*b-y*a)
    return a+w*dx+y*dz-z*dy, b+w*dy+z*dx-x*dz, c+w*dz+x*dy-y*dx


def multiply_rotation(first, second):
    x, y, z, w = first
    a, b, c, d = second
    return (
        w*a+x*d+y*c-z*b,
        w*b-x*c+y*d+z*a,
        w*c+x*b-y*a+z*d,
        w*d-x*a-y*b-z*c,
    )


def qmul(first,second,dest):
    return f"""
        movups xmm0, xmmword ptr [{first}]
        movups xmm1, xmmword ptr [{second}]
        movaps xmm2, xmm0
        shufps xmm2, xmm2, 0xff
        mulps xmm2, xmm1
        movaps xmm3, xmm1
        shufps xmm3, xmm3, 0xff
        mulps xmm3, xmm0
        addps xmm2, xmm3
        movaps xmm3, xmm0
        shufps xmm3, xmm3, 0xc9
        movaps xmm4, xmm1
        shufps xmm4, xmm4, 0xd2
        mulps xmm3, xmm4
        movaps xmm4, xmm0
        shufps xmm4, xmm4, 0xd2
        movaps xmm5, xmm1
        shufps xmm5, xmm5, 0xc9
        mulps xmm4, xmm5
        subps xmm3, xmm4
        addps xmm2, xmm3
        movups xmmword ptr [{dest}], xmm2
        movaps xmm2, xmm0
        dpps xmm2, xmm1, 0x71
        shufps xmm0, xmm0, 0xff
        shufps xmm1, xmm1, 0xff
        mulss xmm0, xmm1
        subss xmm0, xmm2
        movss dword ptr [{dest} + 12], xmm0
    """


def rotate_constant(register, quaternion_offset, label):
    # q*v*q^-1 via two cross products. The fourth SIMD lane is scratch.
    return f"""
        movups xmm0, xmmword ptr [{register} + {quaternion_offset}]
        movups xmm1, xmmword ptr [rip + {label}]
        movaps xmm2, xmm0
        shufps xmm2, xmm2, 0xc9
        movaps xmm3, xmm1
        shufps xmm3, xmm3, 0xd2
        mulps xmm2, xmm3
        movaps xmm3, xmm0
        shufps xmm3, xmm3, 0xd2
        movaps xmm4, xmm1
        shufps xmm4, xmm4, 0xc9
        mulps xmm3, xmm4
        subps xmm2, xmm3
        addps xmm2, xmm2
        movaps xmm3, xmm0
        shufps xmm3, xmm3, 0xc9
        movaps xmm4, xmm2
        shufps xmm4, xmm4, 0xd2
        mulps xmm3, xmm4
        movaps xmm4, xmm0
        shufps xmm4, xmm4, 0xd2
        movaps xmm5, xmm2
        shufps xmm5, xmm5, 0xc9
        mulps xmm4, xmm5
        subps xmm3, xmm4
        shufps xmm0, xmm0, 0xff
        mulps xmm2, xmm0
        addps xmm3, xmm2
        addps xmm3, xmm1
    """


def sample_bind_pose_assembly(*, steps, compose_bind_pose):
    """Emit the native renderer's joint interpolation for ECX track and XMM3 phase."""
    return f"""
        imul ecx, ecx, {(steps + 2) * 32}
        xorps xmm2, xmm2
        maxss xmm3, xmm2
        minss xmm3, dword ptr [rip + phase_end]
        mulss xmm3, dword ptr [rip + phase_scale]
        cvttss2si eax, xmm3
        cvtsi2ss xmm2, eax
        subss xmm3, xmm2
        shufps xmm3, xmm3, 0
        shl eax, 5
        add ecx, eax
        lea r8, [rip + table]
        lea rax, [r8 + rcx]
        movups xmm2, xmmword ptr [rax]
        movups xmm4, xmmword ptr [rax + 32]
        subps xmm4, xmm2
        mulps xmm4, xmm3
        addps xmm4, xmm2
        movaps xmm5, xmm4
        dpps xmm5, xmm4, 0xff
        sqrtps xmm5, xmm5
        divps xmm4, xmm5
        movaps xmmword ptr [rsp + 0x260], xmm4
        movups xmm2, xmmword ptr [rax + 16]
        movups xmm4, xmmword ptr [rax + 48]
        subps xmm4, xmm2
        mulps xmm4, xmm3
        addps xmm4, xmm2
        movaps xmmword ptr [rsp + 0x270], xmm4
        lea rax, [rsp + 0x260]
        mov r8, qword ptr [rsp + 0x38]
        jmp {compose_bind_pose}
    """
