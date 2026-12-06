"""Admit already hitched MAN equipment to the stock 0.1.4.10 trailer solver."""

from dataclasses import dataclass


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
        cmp byte ptr [{body}+0x232], 2
        jne rejected
        {owner}
        bt qword ptr [{scratch}], 63
        jc rejected
        {match(scratch, 8, 0x10, scratch, man, 'rejected')}
        cmp byte ptr [{body}+0x230], 0
        jne maybe_drawbar
        {match(body, 0x48, 0x50, scratch, tub, 'rejected')}
        jmp admitted
        maybe_drawbar:
        cmp byte ptr [{body}+0x230], 1
        jne rejected
        {match(body, 0x48, 0x50, scratch, drawbar, 'admitted_drawbar')}
        jmp admitted
        admitted_drawbar:
        {match(body, 0x48, 0x50, scratch, b'man-hooklift-drag-0', 'rejected')}
        admitted:
        mov {site.mask}, 0x50400
        stc
        jmp {resume}
        rejected:
        mov {site.mask}, 0x50400
        clc
        jmp {no}
    """
