"""Recognise all instances of each MAN body in the packaged 0.1.4.8 adapter."""

from hashlib import sha256
from re import compile
from struct import pack

BODY_ID_PREFIX = b"runtime-low-loader-"
BODY_SUFFIXES = (b"0abcdefghijklmnopqrstuvwxyz", b"1ABCDEFGHIJKLMNOPQRSTUVWXYZ")

# The authored body predicates already check the length and prefix. Every
# remaining exact suffix test has this form and immediately branches on ZF.
# Each digest covers the RVAs, instructions and following branch bytes in a
# checked seed section, including both legacy and portable MAN packages.
PREDICATE = compile(rb"\x41?\x81[\x78-\x7b\x7d-\x7f]\x10er-[01](?=\x74|\x75|\x0f[\x84\x85])")
SEED_PREDICATES = {
    b".volvo": (42, "613d85dd689e547c413d0c212a7b6e321ecf6c6d9caaa60bc5a9122b67ad4bb7"),
    b".manlife": (9, "ec19f3f8f350a78e914f63dea0f07884f1769301895f4753aa33239dd2e33ae1"),
    b".manfill": (1, "613cb9990976f25bad2513ea8072bf518d6c69feb958e64165103a4efeb431ea"),
    b".manpad": (121, "83d6731dee74252e1006e418e60c22d9207cff55553f36887907a5e392767b7d"),
}
REGISTERS = ("rax", "rcx", "rdx", "rbx", None, "rbp", "rsi", "rdi",
             "r8", "r9", "r10", "r11", None, "r13", "r14", "r15")


def identify_body(identity):
    """Return body type 0 (tipper), 1 (flatbed), or None (any other trailer)."""
    if len(identity) == 20 and identity.startswith(BODY_ID_PREFIX):
        for body_type, suffixes in enumerate(BODY_SUFFIXES):
            if identity[-1] in suffixes:
                return body_type
    return None


def seed_body_predicates(image):
    """Return the validated instruction sites and their unchanged operands."""
    base = image.OPTIONAL_HEADER.ImageBase
    sections = {section.Name.rstrip(b"\0"): section for section in image.sections}
    for name, (expected_count, expected_hash) in SEED_PREDICATES.items():
        section = sections.get(name)
        if section is None or not section.IMAGE_SCN_MEM_EXECUTE:
            raise ValueError(f"Missing executable MAN body adapter section {name!r}")
        data = section.get_data()
        matches = list(PREDICATE.finditer(data))
        signature = sha256()
        for match in matches:
            signature.update(pack("<I", section.VirtualAddress + match.start()))
            signature.update(data[match.start():match.end() + 6])
        if len(matches) != expected_count or signature.hexdigest() != expected_hash:
            raise ValueError(f"Unexpected MAN body predicates in {name!r}")
        for match in matches:
            original = match[0]
            register_index = (original[-6] & 7) + (8 if original[0] == 0x41 else 0)
            yield (base + section.VirtualAddress + match.start(), original,
                   REGISTERS[register_index], original[-1] - ord("0"))


def suffix_predicate(register, body_type, continuation):
    """Set CMP flags for a legacy or typed suffix without changing registers."""
    suffixes = BODY_SUFFIXES[body_type]
    legacy = int.from_bytes(b"er-" + suffixes[:1], "little")
    return f"""
        cmp dword ptr [{register} + 16], {legacy}
        je done
        cmp word ptr [{register} + 16], 0x7265
        jne original_result
        cmp byte ptr [{register} + 18], 0x2d
        jne original_result
        cmp byte ptr [{register} + 19], {suffixes[1]}
        jb original_result
        cmp byte ptr [{register} + 19], {suffixes[-1]}
        ja original_result
        cmp rsp, rsp
        jmp done
    original_result:
        cmp dword ptr [{register} + 16], {legacy}
    done:
        jmp {continuation}
    """


def install_body_identity_matches(image, jump, stub, *, body_types=(1,)):
    """Expand compatible type checks while retaining each selected record's identity.

    Bulk tippers require a cargo adapter with one ledger entry and projection
    per instance before their singleton predicates can be widened.
    """
    for site, original, register, body_type in tuple(seed_body_predicates(image)):
        if body_type in body_types:
            replacement = stub(suffix_predicate(register, body_type, site + len(original)), site)
            jump(site, original, replacement)
