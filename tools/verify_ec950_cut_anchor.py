"""Verify the legacy Preview 30 and earlier EC950 cut helper.

For the shared bucket geometry in Preview 31, run verify_ec950_tooth.py
and verify_ec950_tooth_route.py under Vehicle Mod Loader/Steam01410/tests.

Inputs are immutable QA artefacts. No game is launched and no source is edited.
"""
import argparse
import ctypes as C
import hashlib
import json
import math
from pathlib import Path
from struct import unpack

P = C.POINTER(C.c_double)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def norm(a):
    return math.sqrt(dot(a, a))


def add(*parts):
    return tuple(sum(part[i] for part in parts) for i in range(3))


def scale(k, vector):
    return tuple(k * value for value in vector)


def invoke(fn, a, b, x, z, shift, bad=None):
    zh = math.hypot(z[0], z[2])
    horizontal = (z[0] / zh, z[2] / zh) if zh else (1.0, 0.0)
    native_a = (a[0], a[2], a[1])
    native_b = (b[0], b[2], b[1])
    desc = [*native_a, *native_b, x[0], x[2], *horizontal,
            0.15, 0.008, 1.0608922243118286]
    if bad == "direction":
        desc[8:10] = [-value for value in desc[8:10]]
    if bad == "nan":
        desc[8] = float("nan")
    arr_a = (C.c_double * 3)(*native_a)
    arr_b = (C.c_double * 3)(*native_b)
    arr_desc = (C.c_double * len(desc))(*desc)
    arr_shift = (C.c_double * 3)(*shift)
    status = fn(arr_a, arr_b, arr_desc, arr_shift)
    return status, (arr_a[0], arr_a[2], arr_a[1]), list(arr_desc), desc


def verify_exact_id_guard(exe, witness):
    """Read the built PE, including the stock branch, not a source mock."""
    import capstone
    import pefile
    pe = pefile.PE(str(exe), fast_load=True)
    site = 0x7601fd2
    entry = pe.get_data(site, 5)
    assert entry[0] == 0xe9
    target = site + 5 + unpack("<i", entry[1:])[0]
    expected = json.loads(witness.read_text())["patch_rvas"]["ec950el-tooth-cut-contact"]
    assert target == expected
    stream = list(capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
                  .disasm(pe.get_data(target, 640), target))
    stock = int(stream[9].op_str, 16)  # jne after machine type == 25
    assert stream[8].mnemonic == "cmp" and "[rbp + 0x149e], 0x19" in stream[8].op_str
    assert stream[9].mnemonic == "jne"
    for register, expected_text in (("r10", b"runtime-spawn-"),
                                    ("r11", b"-volvo-ec950el")):
        checks = []
        for index, instruction in enumerate(stream[:-1]):
            if instruction.mnemonic == "cmp" and instruction.op_str.startswith(f"byte ptr [{register}"):
                if len(checks) >= len(expected_text):
                    continue
                value = int(instruction.op_str.rsplit(", ", 1)[1], 16)
                checks.append(value)
                branch = stream[index + 1]
                assert branch.mnemonic == "jne" and int(branch.op_str, 16) == stock
        assert bytes(checks[:len(expected_text)]) == expected_text
    assert any(i.mnemonic == "mov" and i.op_str == "byte ptr [rsp + 0x20], 0"
               for i in stream)
    assert any(i.mnemonic == "jmp" and int(i.op_str, 16) == site + 5
               for i in stream if i.op_str.startswith("0x"))
    return {"patch_rva": target, "machine_guard": "exact runtime-spawn-digits-volvo-ec950el",
            "stock_fallback": True}


def main(dll, calibration, output, expected_sha256=None, exe=None, witness=None):
    assert dll.is_file() and calibration.is_file()
    if expected_sha256 is not None:
        assert sha(dll) == expected_sha256.lower()
    fn = C.WinDLL(str(dll)).ec950_cut_contact
    fn.argtypes = [P, P, P, P]
    fn.restype = C.c_int
    proof = json.loads(calibration.read_text())
    basis = proof["basis_from_native"]
    x, y0, z0 = (basis[name] for name in ("x", "y", "z"))
    stock = proof["stock_query_bucket_local"]
    tooth = proof["authored_tooth_bucket_local"]
    shift = proof["shift_bucket_local"]
    assert norm(tuple(tooth[i] - stock[i] - shift[i] for i in range(3))) < 1e-10
    max_error = 0.0
    applied = 0
    steep = 0
    for index in range(1001):
        angle = 2.268928028 * index / 1000
        c, s = math.cos(angle), math.sin(angle)
        y = add(scale(c, y0), scale(-s, z0))
        z = add(scale(s, y0), scale(c, z0))
        origin = (12.0, 3.0, -41.0)
        point = lambda local: add(origin, scale(local[0], x),
                                  scale(local[1], y), scale(local[2], z))
        a = point(stock)
        b = add(a, scale(0.005, z))
        status, corrected, packet, original = invoke(fn, a, b, x, z, shift)
        if math.hypot(z[0], z[2]) < .2:
            steep += 1
        assert status == 1
        error = norm(tuple(corrected[i] - point(tooth)[i] for i in range(3)))
        max_error = max(max_error, error)
        assert error < 0.001, (index, error)
        assert packet[12] == original[12]  # bucket footprint half-width
        applied += 1
    a = point(stock)
    for label, sample_b, mode, candidate_shift in (
        ("zero travel", a, None, shift),
        ("submillimetre travel", add(a, scale(0.001, z)), None, shift),
        ("reversed direction", add(a, scale(0.005, z)), "direction", shift),
        ("invalid descriptor", add(a, scale(0.005, z)), "nan", shift),
        ("invalid shift", add(a, scale(0.005, z)), None, (4.0, 0.0, 0.0)),
    ):
        status, corrected, packet, original = invoke(fn, a, sample_b, x, z,
                                                       candidate_shift, mode)
        unchanged = (packet[:8] == original[:8] and packet[9:] == original[9:]
                     if mode == "nan" else packet == original)
        assert status == 0 and corrected == a and unchanged, label
    out = {"dll_sha256": sha(dll), "poses": 1001,
           "corrected_poses": applied, "near_vertical_poses_corrected": steep,
           "max_corrected_error_m": max_error,
           "fallback_guards": 5,
           "same_frame_gpu_error_m": proof["prediction_error_m"],
           "live_status": "second pose and positive fill pending"}
    if exe is not None or witness is not None:
        assert exe is not None and witness is not None
        out["binary_guard"] = verify_exact_id_guard(exe, witness)
    if output is not None:
        output.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--calibration", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--witness", type=Path)
    args = parser.parse_args()
    main(args.dll, args.calibration, args.output, args.expected_sha256,
         args.exe, args.witness)
