"""Native filled bucket frame for the Steam 0.1.4.10 EC950EL."""
import fw30x
from ec950_rig_01410 import load_pair, machine_routes


# The payload renderers compare the displayed tool transform against the
# bare attachment. Leave all simulation-only queries of that frame alone.
RENDER_CALLS = (0x434133d, 0x43414d9, 0x4341d42, 0x43888a9, 0x449d090, 0x4548d43)


def install(base, thunk, patch, rel, rigs):
    """Fit the payload centre to each authored a3 frame."""
    centres = {
        fw30x.LARGE: (0.0, 1.1193484154224314, 3.9486286723598862),
        fw30x.ID: (0., 0.7652114216940124, 4.177384451689584),
        "volvo-ec950el": (0., 2.12, 5.32),
    }

    def frame(key, rig):
        centre = centres[key]
        upper, boom, stick, tool = (rig["pivots"][k] for k in ("upper", "boom", "stick", "tool"))
        return f"""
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
        """

    site = 0x7850565
    original = bytes.fromhex("0f29742470")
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
        {machine_routes("rdi", rigs, frame)}
    stock:
        mov rax,r9
    resume:
        movaps [rsp+0x70],xmm6
        jmp {base + site + len(original):#x}
    """, refs={"render_return": RENDER_CALLS[0] + 5}, hook_inside=site)
    patch(site, original, rel(b"\xe9", site, branch))
    return branch
