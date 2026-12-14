"""Verify the full dealer list and distinct preview keys inside a fleet runtime."""
from struct import pack, unpack
from pathlib import Path
from zipfile import ZipFile
import json, sys

from dealer_catalogue_01410 import OFFERS, ROW_COUNT, ROW_SIZE, BASE
from uk_tipper_dealer_01410 import UK, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, CARGO_BODIES, DADA
from verify_dealer_01410 import RCX, RDX, RAX, RBP, frame, image, returned, run, leaf_cstring

trailers = (UK, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, *CARGO_BODIES, DADA)
display = 0x4C57887 + unpack("<i", image.get_data(0x4C57883, 4))[0]
count = unpack("<i", image.get_data(0x4C579C4, 4))[0] // ROW_SIZE
assert count == ROW_COUNT + len(OFFERS) + len(trailers)
rows = [image.get_data(display + i * ROW_SIZE, ROW_SIZE) for i in range(count)]
assert len({row[52:54] for row in rows}) == count
keys = set()
for category, offers in ((0, OFFERS), (2, trailers)):
    for offer in offers:
        row, = [r for r in rows if r[52:54] == bytes((category, offer.kind))]
        title, size, description, length = unpack("<QQQQ", row[:32])
        if offer.category:
            assert image.get_data(title - BASE, size) == offer.category
        expected_description = offer.description
        if category == 0 and offer.numbered_slug == b"fellward-f46x" and len(sys.argv)>2:
            with ZipFile(Path(sys.argv[2]) / "fellward-f46x.gwsvehicle") as archive:
                listing = json.loads(archive.read("manifest.json"))["listing"]
            assert listing["title"].encode() == offer.title
            expected_description = listing["description"].encode()
        assert image.get_data(description - BASE, length) == expected_description, offer.title
        for site, expected in [(0x4C809E0, offer.title), (0x4C80B40, offer.preview)]:
            cpu, _ = run(site, [returned], {RCX:category, RDX:offer.kind})
            assert leaf_cstring(cpu, RAX, RDX) == expected, offer.title
        if category == 0:
            cpu, _ = run(0x4C91FC7, [BASE+0x4C92100], {RBP:frame},
                         [(frame+0x7c0, pack("<Q", category)), (frame+0x798, pack("<Q", offer.kind))])
            assert cpu.reg_read(RDX) == ROW_COUNT + OFFERS.index(offer)
        assert offer.preview not in keys
        keys.add(offer.preview)
        print(offer.kind, offer.preview.decode(), offer.title.decode(), offer.description.decode())
assert len(keys) == len(OFFERS) + len(trailers) == 19
