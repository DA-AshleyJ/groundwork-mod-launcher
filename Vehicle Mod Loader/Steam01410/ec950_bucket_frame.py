"""Native filled bucket frame for the Steam 0.1.4.10 EC950EL."""
import fw30x
from ec950_rig_01410 import load_pair, select_machine


# The payload renderers compare the displayed tool transform against the
# bare attachment. Leave all simulation-only queries of that frame alone.
RENDER_CALLS = (0x434133d, 0x43414d9, 0x4341d42, 0x43888a9, 0x449d090, 0x4548d43)


def install(base, thunk, patch, rel, pivots, match_numbered, centre=(0., 2.12, 5.32)):
    """Bind the native bucket centre to the EC950EL's baked a3 mesh frame."""
    # 0x78502a0 adds the standard EX-76 coupler before the final offset.
    # As a3 has that translation baked out, the offset is simply relative
    # to the rig's tool pin. Mode 1 zeroes that offset after this hook.
    if fw30x.large():
        centre = (0.0, 1.1193484154224314, 3.9486286723598862)
    elif fw30x.active():
        centre = (0, 0.7652114216940124, 4.177384451689584)
    site = 0x7850565
    original = bytes.fromhex("0f29742470")
    upper, boom, stick, tool = (pivots[k] for k in ("upper", "boom", "stick", "tool"))
    # Seven saved registers plus a 0x2c0-byte local frame. Compare the
    # calling address relative to the first return site to support ASLR.
    checks = "\n".join(f"cmp r10,{addr - RENDER_CALLS[0]:#x}\nje select" for addr in RENDER_CALLS)
    branch = thunk(f"""
        cmp bl,25
        jne resume
        test bpl,bpl
        je select
        mov r10,[rsp+0x2f8]
        lea r11,[rip+render_return]
        sub r10,r11
        {checks}
        jmp resume
    select:
        mov r9,rax
        {select_machine(match_numbered, "rdi")}
        {load_pair("xmm15", centre[1] - tool[1], centre[2] - tool[2])}
        {load_pair("xmm13", *stick[1:])}
        {load_pair("xmm0", upper[1], 0)}
        movaps [rsp+0x40],xmm0
        {load_pair("xmm0", *boom[1:])}
        movaps [rsp+0x60],xmm0
        {load_pair("xmm0", *tool[1:])}
        movaps [rsp+0x90],xmm0
        {load_pair("xmm0", tool[2], 0)}
        movaps [rsp+0xa0],xmm0
        {load_pair("xmm0", stick[2], 0)}
        movaps [rsp+0x30],xmm0
        xorps xmm0,xmm0
    stock:
        mov rax,r9
    resume:
        movaps [rsp+0x70],xmm6
        jmp {base + site + len(original):#x}
    """, refs={"render_return": RENDER_CALLS[0] + 5}, hook_inside=site)
    patch(site, original, rel(b"\xe9", site, branch))
    return branch
