"""Fit the width of the contained payload to the EC950EL cutting bucket."""
from ec950_rig_01410 import hook, load_pair, select_machine


def install(base, thunk, patch, rel, measurements, match_numbered):
    """Use the same wall clearance as the stock digging bucket."""
    site = 0x75debf6
    original = bytes.fromhex("f30f10057297c803")
    # Kind 25 only. RSI is the machine. The native code has calculated the
    # centre and fore/aft bounds from the sample contour, but loads a fixed
    # donor half-width here. Keep its 25 mm inset and downstream min clamp.
    half_width = measurements["bucket_inside_width_m"] * .5 - .025
    return hook(thunk, patch, rel, site, original, f"""
        {select_machine(match_numbered, "rsi")}
        {load_pair("xmm0", half_width, 0.)}
        jmp resume
    stock:
        {load_pair("xmm0", .775329053401947, 0.)}
    resume:
        jmp {base + site + len(original):#x}
    """)
