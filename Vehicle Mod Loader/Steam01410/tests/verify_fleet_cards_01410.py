"""Verify the full dealer list and distinct preview keys inside a fleet runtime."""
from struct import unpack

from dealer_catalogue_01410 import OFFERS, ROW_COUNT, ROW_SIZE, BASE
from uk_tipper_dealer_01410 import UK, MAN_TIPPER, MAN_FLATBED, MAN_DRAWBAR, CARGO_BODIES, DADA
from verify_dealer_01410 import RCX, RDX, RAX, image, returned, run, leaf_cstring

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
        assert image.get_data(description - BASE, length) == offer.description
        for site, expected in [(0x4C809E0, offer.title), (0x4C80B40, offer.preview)]:
            cpu, _ = run(site, [returned], {RCX:category, RDX:offer.kind})
            assert leaf_cstring(cpu, RAX, RDX) == expected, offer.title
        assert offer.preview not in keys
        keys.add(offer.preview)
        print(offer.kind, offer.preview.decode(), offer.title.decode(), offer.description.decode())
assert len(keys) == len(OFFERS) + len(trailers) == 17
