"""Dunfell Q52 driver displays, physical lights and per-seat audio for 0.1.4.10."""
import io
from struct import pack
import wave

Q52_INSTRUMENT_TAG = bytes.fromhex("214059ff25455aff28475dff294960ff")
Q52_LEFT_TAG = bytes.fromhex("514c52ff534e54ff555056ff575258ff")
Q52_RIGHT_TAG = bytes.fromhex("525152ff545354ff565556ff585758ff")

Q52_CUES = (
    "Engine_low_exterior.wav", "Engine_load_exterior.wav",
    "Hydraulic_pressure.wav", "Hydraulic_lift.wav",
    "Engine_low_interior.wav", "Engine_load_interior.wav",
)


def q52_recordings(package):
    """Assemble the selected loader's six independent PCM16 loops in mixer order."""
    if package is None:
        return None
    if package.mod_id != "dunfell-q52":
        raise ValueError("Expected the Dunfell Q52 package")
    clips = []
    for name in Q52_CUES:
        if name not in package.audio:
            raise ValueError(f"Missing Dunfell Q52 audio recording {name}")
        with wave.open(io.BytesIO(package.audio[name])) as source:
            if (source.getframerate(), source.getsampwidth(), source.getnchannels()) != (48000, 2, 1):
                raise ValueError(f"Expected 48 kHz mono PCM16 for {name}")
            data = source.readframes(source.getnframes())
            if len(data) != source.getnframes() * 2 or len(data) < 9600 or not any(data):
                raise ValueError(f"Incomplete or silent Dunfell Q52 recording {name}")
            clips.append(data)
    return b"GWSWLPCM" + pack("<6I", *(len(c) // 2 for c in clips)) + b"".join(clips)


def tag_q52_mirrors(data):
    """Give the two Q52 mirrors dedicated texture IDs in the runtime copy.

    The authored side mirrors use the original EC950EL surface IDs. Swap just
    the registration pixels so parked and selected machines can coexist.
    """
    from PIL import Image
    from EC530EL.mirror_bridge import EC950_LEFT_TAG, EC950_RIGHT_TAG
    from man_tipper_asset_01410 import read, write_model

    document, binary = read(data)
    surfaces = {image.get("name"): image for image in document["images"]}
    raw = bytearray(binary)
    for side, old, new in (("left", EC950_LEFT_TAG, Q52_LEFT_TAG),
                           ("right", EC950_RIGHT_TAG, Q52_RIGHT_TAG)):
        entry = surfaces.get("Q52 mirror " + side)
        if not entry or entry.get("mimeType") != "image/png":
            raise ValueError(f"Missing Q52 {side} mirror texture")
        view = document["bufferViews"][entry["bufferView"]]
        offset, size = view["byteOffset"], view["byteLength"]
        with Image.open(io.BytesIO(binary[offset:offset + size])) as image:
            if image.mode != "RGBA" or image.size != (256, 160):
                raise ValueError(f"Unexpected Q52 {side} mirror dimensions")
            tag = image.crop((0, 0, 4, 1)).tobytes()
            if tag == new:
                continue
            if tag != old:
                raise ValueError(f"Unexpected Q52 {side} mirror ID")
            image.paste(Image.frombytes("RGBA", (4, 1), new), (0, 0))
            output = io.BytesIO()
            image.save(output, format="PNG", optimize=True)
        png = output.getvalue()
        # Keep other buffer view offsets unchanged, even with a different PNG encoder.
        if len(png) > size:
            view["byteOffset"] = len(raw)
            raw.extend(png)
            raw.extend(bytes(-len(raw) % 4))
        else:
            raw[offset:offset + size] = png.ljust(size, b"\0")
        view["byteLength"] = len(png)
    document["buffers"][0]["byteLength"] = len(raw)
    return write_model(document, raw)


def fixture_records():
    """Lamp IDs match the numbered groups on the Q52's cab and rear chassis."""
    from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD

    rows = []
    for i, side in enumerate((-1, 1)):
        rows.extend((
            (1+i, "Headlight", (.625*side, 3.868, .212), 14, 5*side, 9400, 52, 52),
            (3+i, "WorkLight", (.332*side, 4.001, .389), 24, 19*side, 12800, 46, 64),
            (5+i, "WorkLight", (.491*side, 3.897, -.882), 25, 180-16*side, 9200, 38, 72),
            (7+i, "RearLight", (.829*side, 2.364, -4.045), 0, 180, 1250, 5, 85),
        ))
    rows.append((9, "Beacon", (.624, 4.093, -.704), 0, 0, 4400, 9, 50))
    return b"".join(LAMP_RECORD.pack(i, *position, pitch, yaw, 0, lumens, reach, angle, 0,
                                     LAMP_KINDS[kind], 0, True)
                    for i, kind, position, pitch, yaw, lumens, reach, angle in sorted(rows))
