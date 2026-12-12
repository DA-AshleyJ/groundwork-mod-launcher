"""Check the EC950 native contact points and bucket geometry in the built DLL.

Run on Windows with the candidate ec530_levelling.dll and EC950 .gwsvehicle.
The fixture poses are measured against the visible centre tooth in GPU draws,
in the rotating upper frame. B and E are save-load poses under ground load,
so the rendered joint angles can settle slightly between load and capture.
"""
import ctypes as C
import json
from math import cos, dist, sin
from pathlib import Path
from struct import pack_into, unpack_from
import sys
from zipfile import ZipFile


# (saved arm angles, GPU tooth Y/Z, maximum deviation in metres)
POSES = [
    ((-.85, -.35, -.45), (6.564375, 3.779484), .001),
    ((.15, -1.75, -1.05), (-4.204463, 9.676294), .035),
    ((-.55, -1.55, -1.90), (4.985636, 13.331341), .001),
    ((-.20, -1.20, -1.30), (-1.108587, 9.239327), .025),
]
ID = b"runtime-spawn-8-volvo-ec950el"


def run(dll, package):
    library = C.WinDLL(str(Path(dll).resolve()))
    geometry = library.ec950_bucket_geometry
    geometry.argtypes = [C.c_void_p, C.POINTER(C.c_double), C.c_void_p, C.POINTER(C.c_float)]
    geometry.restype = C.c_int
    with ZipFile(package) as archive:
        rig = json.loads(archive.read("excavator.rig.json"))
    assert rig["id"] == "volvo-ec950el"
    p = rig["pivots"]
    layout = (C.c_double * 12)(*rig["bucket_linkage"]["teeth_contact"],
                               *p["tool"], *p["stick"], *p["boom"])
    machine = C.create_string_buffer(0x620)
    slug = C.create_string_buffer(ID)
    pack_into("<QQ", machine, 8, C.addressof(slug), len(ID))
    pack_into("<B", machine, 0x616, 25)
    errors = []
    count = 0
    for angles, (y, z), tolerance in POSES:
        pack_into("<f", machine, 0x5c8, angles[0])
        pack_into("<ff", machine, 0x5d4, *angles[1:])
        worst = 0.
        for heading in (-1.1, 0., .23):
            pack_into("<4f", machine, 0x594, -227., .25, 123.5, heading)
            body = (C.c_float * 7)(0., sin(heading/2), 0., cos(heading/2), -227., .25, 123.5)
            for swing in (-2.9, 0., .4, 3.):
                pack_into("<f", machine, 0x5dc, swing)
                c, s = cos(heading + swing), sin(heading + swing)
                expected = (-227 + z*s, .25+y, 123.5 + z*c)
                result = C.create_string_buffer(0x48)
                samples = C.create_string_buffer(0x48*6)
                names = [C.create_string_buffer(f"tooth_{i}".encode()) for i in range(5)]
                names.append(C.create_string_buffer(b"cutting_floor"))
                pack_into("<QQQI", result, 0, 6, C.addressof(samples), 6, 1)
                for n,lane in enumerate((-1., 1., 0.)):
                    pack_into("<3f", result, 0x1c+12*n, expected[0]+lane*c-1.8*s, expected[1]-.95,
                              expected[2]-lane*s-1.8*c)
                for n, name in enumerate(names):
                    pack_into("<QQ", samples, 0x48*n+8, C.addressof(name), len(name.value))
                    for side in range(2):
                        lane = .5*(n-2)
                        pack_into("<3f", samples, 0x48*n+0x18+side*12,
                                  expected[0]+lane*c-2*s, expected[1]-.8+.125*side, expected[2]-lane*s-2*c)
                assert geometry(result, layout, machine, body) == 1
                for n, lane in enumerate((-1., 1., 0.)):
                    output = unpack_from("<3f", result, 0x1c+12*n)
                    target = (expected[0]+lane*c, expected[1], expected[2]-lane*s)
                    assert dist(output, target) < tolerance
                for n in range(6):
                    for side in range(2):
                        sample = unpack_from("<3f", samples, 0x48*n+0x18+side*12)
                        lane = .5*(n-2)
                        target = (expected[0]+lane*c, expected[1]+.125*side, expected[2]-lane*s)
                        assert dist(sample, target) < tolerance, (angles, sample, target)
                        worst = max(worst, dist(sample, target))
                        count += 1
        errors.append(round(worst * 1000, 3))
    before = result.raw, samples.raw
    pack_into("<f", machine, 0x5d4, float("nan"))
    assert geometry(result, layout, machine, body) == 0
    pack_into("<f", machine, 0x5d4, angles[1])
    pack_into("<B", machine, 0x616, 24)
    assert geometry(result, layout, machine, body) == 0
    assert (result.raw, samples.raw) == before
    pack_into("<B", machine, 0x616, 25)
    pack_into("<Q", result, 0, 1 << 63)
    assert geometry(result, layout, machine, body) == 0
    # The pinned digging bucket has four cutting lanes and 18 shell segments.
    pack_into("<QQQI", result, 0, 22, 0, 22, 1)
    names = [f"tooth_{i}" for i in range(1, 5)] + ["cutting_floor"]
    names += [f"curved_back_{i}" for i in range(1, 17)] + ["top_lip"]
    names = [C.create_string_buffer(name.encode()) for name in names]
    samples = C.create_string_buffer(0x48 * len(names))
    pack_into("<Q", result, 8, C.addressof(samples))
    for n, name in enumerate(names):
        pack_into("<QQ", samples, 0x48*n+8, C.addressof(name), len(name.value))
        pack_into("<3f", samples, 0x48*n+0x18, *expected)
        pack_into("<3f", samples, 0x48*n+0x30, c, 0, -s)
    linkage = rig["bucket_linkage"]
    contour = linkage["collision_contour"]
    width = rig["linkage_measurements"]["bucket_inside_width_m"]
    span = linkage["cutting_teeth"][-1][0] - linkage["cutting_teeth"][0][0]
    path = [x for i in [19, *range(17, -1, -1), 21] for x in contour[i]]
    full = (C.c_double * 74)(*layout, span, *path, width)
    assert geometry(result, full, machine, body) == 1
    def point(n, side=0):
        return unpack_from("<3f", samples, 0x48*n+0x18+12*side)
    assert abs(dist(point(0), point(3)) - span) < .0001
    assert abs(dist(unpack_from("<3f", result, 0x1c), unpack_from("<3f", result, 0x28)) - width) < .0001
    for n in range(4, 22):
        assert abs(unpack_from("<f", samples, 0x48*n+0x3c)[0] - width) < .0001
        if n > 4:
            assert point(n-1, 1) == point(n)
        k = (n-3)*3
        assert abs(dist(point(n), point(n, 1)) - dist(path[k:k+3], path[k+3:k+6])) < .0001
    # Raised machine under a full bucket. The body quaternion includes
    # swing, taken from its GPU transform, so supply zero extra swing.
    raised = (C.c_float * 7)(.029595324, .650414889, -.034134958, .758234442,
                              -226.991744, .15885285, 123.500068)
    tip = (-215.999113, 2.996043, 125.147974)
    pack_into("<f", machine, 0x5c8, -.3694679)
    pack_into("<3f", machine, 0x5d4, -2.0495200, -.0715584, 0.)
    pack_into("<3f", result, 0x34, *tip)
    for n in range(4):
        pack_into("<3f", samples, 0x48*n+0x18, *tip)
    assert geometry(result, full, machine, raised) == 1
    assert dist(unpack_from("<3f", result, 0x34), tip) < .001
    print(f"Digging bucket spans {span:.3f} m across probes, {width:.3f} m inside. All 18 segments passed.")
    print(f"{count} endpoints and 48 edges passed. Maximum errors A, B, C, E in mm {errors}.")


if __name__ == "__main__":
    run(*sys.argv[1:])
