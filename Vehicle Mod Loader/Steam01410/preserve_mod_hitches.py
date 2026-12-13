"""Keep checked MAN body ownership through lowering, lifting and seating.

These stock continuations clear owner/mode on unsupported rigs; do not use
the seated-only check for an already attached hooklift body mid-cycle.
"""

from dataclasses import dataclass
from man_drawbar_01410 import CARGO_PREFIXES, DRAWBAR_PREFIX, TIPPER_PREFIX, compare_bytes, matching



@dataclass(frozen=True)
class Site:
    address: int
    original: bytes
    mask: str
    fleet: str
    reject: int
    body: str = "rsi"
    machine_kind: str = "edx"
    admit: int | None = None


SITES = (
    Site(0x73ECD28, bytes.fromhex("41ba00040500410fa3d20f83ea000000"), "r10d", "r9", 0x73ECE22),
    Site(0x7914BB3, bytes.fromhex("41b900040500410fa3d10f83dd000000"), "r9d", "r12", 0x7914CA0),
    Site(0x7913905, bytes.fromhex("b9000405000fa3c10f8256feffffe9f4fdffff"),
         "ecx", "rdi", 0x791370C, "r13", "eax", 0x7913769),
)


def code(site, base, match, man, tub, drawbar):
    resume = base + (site.admit or site.address + len(site.original))
    no = base + site.reject
    scratch = "rcx" if site.mask == "ecx" else site.mask.removesuffix("d")
    body = site.body
    owner = (f"""
        mov {scratch}, qword ptr [{body}+8]
        cmp {scratch}, rsi
        jae rejected
        imul {scratch}, {scratch}, 0x620
        add {scratch}, {site.fleet}
    """ if site.admit else f"lea {scratch}, [{site.fleet}+rax]")
    return f"""
        mov {site.mask}, 0x50400
        bt {site.mask}, {site.machine_kind}
        jc admitted
        cmp {site.machine_kind}, 9
        jne rejected
        cmp qword ptr [{body}], 1
        jne rejected
        {owner}
        bt qword ptr [{scratch}], 63
        jc rejected
        {match(scratch, 8, 0x10, scratch, man, 'rejected')}
        cmp byte ptr [{body}+0x230], 0
        jne maybe_drawbar
        cmp byte ptr [{body}+0x232], 2
        jb rejected
        cmp byte ptr [{body}+0x232], 5
        ja rejected
        {matching(compare_bytes,body,0x48,0x50,scratch,(tub,TIPPER_PREFIX,b'runtime-low-loader-1',*CARGO_PREFIXES),'admitted','rejected','tub_id')}
        maybe_drawbar:
        cmp byte ptr [{body}+0x230], 1
        jne rejected
        # The native hitch owns a drawbar while aligning (1) and seated (2).
        # Dropping mode 1 here prevents the solver from ever closing the gap.
        cmp byte ptr [{body}+0x232], 1
        jb rejected
        cmp byte ptr [{body}+0x232], 2
        ja rejected
        {matching(compare_bytes,body,0x48,0x50,scratch,(drawbar,b'man-hooklift-drag-0',DRAWBAR_PREFIX),'admitted','rejected','drag_id')}
        admitted:
        mov {site.mask}, 0x50400
        stc
        jmp {resume}
        rejected:
        mov {site.mask}, 0x50400
        clc
        jmp {no}
    """
