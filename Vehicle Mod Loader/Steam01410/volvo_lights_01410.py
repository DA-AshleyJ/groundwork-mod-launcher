"""Build the L120H's private fixtures from the authored cab lens geometry."""

import re
from statistics import mean

from runtime.man_light_routing import LAMP_KINDS, LAMP_RECORD
from volvo_light_meshes import glb_parts, primitive_clusters

MOUNT_NAME_VECTOR = 0xA0115B0
STOCK_MOUNTS = (b"Chassis", b"Upper", b"Boom", b"Stick", b"AuxiliaryBoom", b"FrontFrame")
TAG = 0xFE
MODEL_KIND = 15


def roof_anchors(source):
    doc, binary = glb_parts(source)
    body, = (node for node in doc["nodes"] if node.get("name") == "body")
    lens, = (item for item in doc["meshes"][body["mesh"]]["primitives"]
             if doc["materials"][item["material"]]["name"] == "Lights | prismatic polycarbonate")
    glass = primitive_clusters(doc, binary, lens)
    centres = [tuple((a+b)*.5 for a, b in zip(p["min"], p["max"])) for p in glass]
    roof = [(x, y, z) for x, y, z in centres if y > 3.0]
    groups = {
        3: ([p for p in roof if p[0] < 0 and p[2] > .3], 2),
        4: ([p for p in roof if p[0] > 0 and p[2] > .3], 2),
        5: ([p for p in roof if p[2] < -1.04], 4),
        9: ([p for p in roof if p[0] < -.78 and -1.02 < p[2] < -.90], 1),
        10: ([p for p in roof if p[0] > .78 and -1.02 < p[2] < -.90], 1),
    }
    if any(len(group) != count for group, count in groups.values()):
        raise ValueError("Unexpected Dunfell authored roof lens geometry")
    return {index: tuple(mean(values) for values in zip(*group))
            for index, (group, _) in groups.items()}


def records(stock_ron, source):
    # Preserve switch assignments, native mounts and photometry. The authored
    # housings stay in the model, while the scene emitters follow their optics.
    anchors = roof_anchors(source)
    text, = re.findall(r'(?ms)^    "wl-19": \[(.*?)^    \],', stock_ron.decode("utf-8-sig"))
    lamps = []
    found = []
    for entry in re.finditer(r"(?ms)^        \(\r?\n(.*?)^        \),", text):
        fields = dict(re.findall(r"(?m)^\s*(\w+):\s*([^\r\n]+),$", entry[1]))
        identity = int(fields["id"])
        found.append(identity)
        mount = STOCK_MOUNTS.index(fields["mount"].encode("ascii"))
        if fields["operation"] != "On" or fields["hide_fixture"] not in {"true", "false"}:
            raise ValueError("Unexpected stock wheel-loader control profile")
        position = tuple(float(x) for x in fields["position_m"].strip("()").split(","))
        orientation = tuple(float(x) for x in fields["rotation_degrees"].strip("()").split(","))
        gain = tuple(float(fields[key]) for key in ("intensity_lm", "range_m", "beam_degrees"))
        lamps.append(LAMP_RECORD.pack(
            identity, *anchors.get(identity, position), *orientation, *gain,
            mount, LAMP_KINDS[fields["kind"]], 0, identity in anchors or fields["hide_fixture"] == "true",
        ))
    if found != [1, 2, 3, 4, 5, 6, 7, 9, 10]:
        raise ValueError("Could not preserve the verified stock wheel-loader fixture IDs")
    return b"".join(lamps)
