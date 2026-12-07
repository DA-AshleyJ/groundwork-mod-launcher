"""Select the MAN drag model for the matching native trailer instance."""

from struct import unpack

from runtime.man_wagon_drag import DRAWBAR_ID, NATIVE_PLATFORM


DRAG_MODEL_KEY = b"models/man-drawbar-drag.glb"
DRAG_MODEL_TAG = 0xC1
ENQUEUE_MODEL = 0x144464280

# On the second queue, RDI has already advanced to the next trailer record.
QUEUE_SITES = (
    (0x143AF2C1F, "rsi", 0, "e85c169700", "4180f901"),
    (0x1443066D5, "rdi", -0x238, "e8a6db1500", "4180f901"),
)
TAG_SITE = 0x1444642B6
TAG_NATIVE = bytes.fromhex("44888d6d010000410fb6d9")
MODEL_SITE = 0x144464530
MODEL_NATIVE = bytes.fromhex("488d0529d9d4054d8b0404")


def patch_man_drag_model(pe, jump, stub, compare, *,
                         drawbar_id=DRAWBAR_ID, model_key=DRAG_MODEL_KEY):
    """Preserve the stock and installed UK paths while adding a private alias."""
    if not drawbar_id or len(drawbar_id) > 64 or b"\0" in drawbar_id:
        raise ValueError("Invalid drawbar trailer identity")
    if (len(model_key) != len(b"models/platform-trailer.glb")
            or not model_key.startswith(b"models/")
            or not model_key.endswith(b".glb")
            or model_key in (b"models/platform-trailer.glb", b"models/aggregate-tipper.glb")
            or any(byte < 0x21 or byte > 0x7E for byte in model_key)):
        raise ValueError("Invalid private drawbar model alias")

    base = pe.OPTIONAL_HEADER.ImageBase

    def read(address, length):
        return pe.get_data(address - base, length)

    def checked_branch(site, native, adapter_prefix, *, queue=False):
        current = read(site, len(native))
        if current == native:
            return current, None
        if current[:1] != b"\xe9" or current[5:] != b"\x90" * (len(native) - 5):
            raise ValueError(f"Unexpected trailer model selection at {site:#x}")
        target = site + 5 + unpack("<i", current[1:5])[0]
        if queue:
            # UK wraps a call to its own per-instance classifier and resumes
            # at the same return address as the original native call.
            wrapper = read(target, 10)
            if (wrapper[:6] != bytes.fromhex("e805000000e9")
                    or target + 10 + unpack("<i", wrapper[6:])[0] != site + 5):
                raise ValueError(f"Unexpected trailer model queue adapter at {site:#x}")
            entry = target + 10
        else:
            entry = target
        if read(entry, len(adapter_prefix)) != adapter_prefix:
            raise ValueError(f"Unknown trailer model adapter at {site:#x}")
        return current, target

    queues = [
        (site, record, offset, *checked_branch(
            site, bytes.fromhex(native), bytes.fromhex(prefix), queue=True))
        for site, record, offset, native, prefix in QUEUE_SITES
    ]
    tag_original, tag_adapter = checked_branch(
        TAG_SITE, TAG_NATIVE, TAG_NATIVE + bytes.fromhex("83e37f"))
    model_original, model_adapter = checked_branch(
        MODEL_SITE, MODEL_NATIVE, bytes.fromhex("80bd6d0100008175"))
    adapted_sites = [target is not None for _, _, _, _, target in queues]
    adapted_sites += [tag_adapter is not None, model_adapter is not None]
    if any(adapted_sites) and not all(adapted_sites):
        raise ValueError("The installed trailer model adapter is incomplete")

    for site, record, offset, original, adapter in queues:
        returns = f"call {ENQUEUE_MODEL}\njmp {site + 5}"
        fallback = f"jmp {adapter}" if adapter is not None else returns
        selected = stub(f"""
            cmp r9b, {NATIVE_PLATFORM}
            jne stock
            cmp qword ptr [{record} + {offset + 0x50}], {len(drawbar_id)}
            jne stock
            mov rax, qword ptr [{record} + {offset + 0x48}]
            test rax, rax
            jz stock
            {compare("rax", drawbar_id, "stock")}
            mov r9b, {DRAG_MODEL_TAG}
            {returns}
        stock:
            {fallback}
        """, {}, site)
        jump(site, original, selected)

    tag_fallback = (f"jmp {tag_adapter}" if tag_adapter is not None else
                    f".byte {','.join(map(str, TAG_NATIVE))}\njmp {TAG_SITE+len(TAG_NATIVE)}")
    selected = stub(f"""
        cmp r9b, {DRAG_MODEL_TAG}
        jne stock
        mov byte ptr [rbp+0x16d], r9b
        mov ebx, {NATIVE_PLATFORM}
        jmp {TAG_SITE + len(TAG_NATIVE)}
    stock:
        {tag_fallback}
    """, {}, TAG_SITE)
    jump(TAG_SITE, tag_original, selected)

    model_resume = MODEL_SITE + len(MODEL_NATIVE)
    model_fallback = (f"jmp {model_adapter}" if model_adapter is not None else f"""
        lea rax, [rip + stock_model_paths]
        mov r8, qword ptr [r12+rax]
        jmp {model_resume}
    """)
    path_table = MODEL_SITE + 7 + unpack("<i", MODEL_NATIVE[3:7])[0]
    refs = {} if model_adapter is not None else {"stock_model_paths": path_table}
    selected = stub(f"""
        cmp byte ptr [rbp+0x16d], {DRAG_MODEL_TAG}
        jne stock
        mov byte ptr [rbp+0x16d], {NATIVE_PLATFORM}
        lea r8, [rip + drag_model_key]
        mov r9d, {len(model_key)}
        jmp {model_resume}
    stock:
        {model_fallback}
    drag_model_key:
        .byte {','.join(map(str, model_key))}
    """, refs, MODEL_SITE)
    jump(MODEL_SITE, model_original, selected)
