"""Keep the MAN drawbar's saved nested flatbed and its occupied cargo."""

from struct import pack
from man_drawbar_01410 import DRAWBAR_PREFIX, CARGO_PREFIXES, compare_bytes, matching, numbered

LOOKUP_SITE = 0x7F22BF5
LOOKUP_STOCK = bytes.fromhex("41807df80174d4")
LOOKUP_REJECT = 0x7F22BD0
LOOKUP_OWNER_CALL = 0x7907AD5
LOOKUP_OWNER = 0x7F22B40
BOUNDS_SITE = 0x79079D1
BOUNDS_STOCK = bytes.fromhex("410f2e50500f87fffeffff")
BOUNDS_REJECT = 0x79078DB
FLATBED = b"runtime-low-loader-1"
DRAWBARS = (b"runtime-platform-trailer-3", b"man-hooklift-drag-0")
# Rearmost authored flatbed restraint from the installed drawbar's full track
# plus the established 25 mm model tolerance.
LOWEST_REAR_Z = -8.77699970436223


def _owner(match):
    return f"""
        test r12, r12
        jz rejected
        cmp byte ptr [r12+0x230], 1
        jne rejected
        {matching(compare_bytes,'r12',0x48,0x50,'r10',(*DRAWBARS,DRAWBAR_PREFIX),'known_drawbar','rejected','owner_id')}
        known_drawbar:
    """


def lookup(base, match, compare):
    checks = []
    for i, prefix in enumerate(CARGO_PREFIXES):
        checks.append(numbered(compare,'r14','rbx','r10',prefix,f'next_flat_{i}',f'lookup_digit_{i}'))
        checks.append(f"jmp flatbed\nnext_flat_{i}:")
    return f"""
        cmp byte ptr [r13-8], 1
        jne accepted
        cmp rbx, {len(FLATBED)}
        jne numbered_flatbed
        {compare('r14', FLATBED, 'rejected')}
        jmp flatbed
        numbered_flatbed:
        {chr(10).join(checks)}
        jmp rejected
        flatbed:
        lea r10, [rip+expected_caller]
        cmp [rsp+0x68], r10
        jne rejected
        {_owner(match)}
        accepted:
        jmp {base+LOOKUP_SITE+len(LOOKUP_STOCK)}
        rejected:
        jmp {base+LOOKUP_REJECT}
    """


def bounds(base, match, literal):
    return f"""
        ucomiss xmm2, dword ptr [r8+0x50]
        jbe accepted
        cmp byte ptr [rdx+0x40], 2
        jne rejected
        {matching(compare_bytes,'rdx',8,0x10,'r10',(FLATBED,*CARGO_PREFIXES),'flatbed','rejected','bounds_body')}
        flatbed:
        {_owner(match)}
        movss xmm4, dword ptr [rdx+0x38]
        ucomiss xmm4, dword ptr [rip+minimum_z]
        jb rejected
        ucomiss xmm4, xmm2
        jae rejected
        accepted:
        jmp {base+BOUNDS_SITE+len(BOUNDS_STOCK)}
        rejected:
        jmp {base+BOUNDS_REJECT}
        {literal('minimum_z', pack('<f', LOWEST_REAR_Z))}
    """
