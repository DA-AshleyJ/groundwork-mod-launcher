"""Assign Groundwork dealer IDs and protect saves written with older assignments."""

from hashlib import sha256

OFFER_SLOTS = (28, 24, 17, 12, 8, 7, 5, 4, 3, 2)
DADA_DEALER_ID = 0xF6
TIPPER_DEALER_ID = 0xFE
MAN_DEALER_ID = 2
MAN_BODY_DEALER_IDS = {"man-tipper-body": 0xfd, "man-flatbed-body": 0xfc}
MAN_DRAWBAR_DEALER_ID = 0xFB
RELEASE_LOADER_IDS = {"volvo-l120h": 28}
RELEASE_DEALER_IDS = RELEASE_LOADER_IDS | {"uk-aggregate-tipper": TIPPER_DEALER_ID}
STEAM_01410_LOADER_IDS = {
    "volvo-l120h": RELEASE_LOADER_IDS["volvo-l120h"], "scania-xt-6x4": 24,
    "volvo-ec530el": 3, "volvo-ec950el": 4, "liebherr-ltm1050": 5,
    "johndeere50g": 7, "volvo-ewr130e": 8, "dunfell-q52": 12, "fellward-f30x": 17,
    # 31 is reserved for "no hire". Dealer-only, both machines spawn as EX-76.
    "fellward-f46x": 32,
}
MAN_TRAILER_DEALER_IDS = MAN_BODY_DEALER_IDS | {
    "man-drawbar": MAN_DRAWBAR_DEALER_ID,
    "man-dropside-body": 0xfa, "man-cage-body": 0xf9, "man-bolster-body": 0xf8,
}


def studio_loader(vehicles):
    """A local WL-19 may occupy the loader slot in its own fleet profile."""
    candidates = set(vehicles) - STEAM_01410_LOADER_IDS.keys()
    if not candidates:
        return None
    if len(candidates) > 1 or "volvo-l120h" in vehicles:
        raise ValueError("Enable one wheel loader at a time. The Volvo and local loaders share the WL-19 slot.")
    key, = candidates
    item = vehicles[key]
    if item.runtime != "wl19" or not item.listing or not item.thumbnail:
        raise ValueError(f"{key} needs a WL-19 model, shop title, description and PNG for the local loader slot.")
    return item


def loader_offers(mod_ids, *, man=False):
    """Reserve published IDs before allocating slots to local loaders."""
    ordered = sorted(mod_ids)
    if len(set(ordered)) != len(ordered):
        raise ValueError("Each enabled package must have a distinct mod ID")
    reserved = set(RELEASE_LOADER_IDS.values())
    if len(reserved) != len(RELEASE_LOADER_IDS) or not reserved.issubset(OFFER_SLOTS):
        raise ValueError("Release loader IDs must use distinct supported dealer slots")
    available = [slot for slot in OFFER_SLOTS if slot not in reserved and (not man or slot != MAN_DEALER_ID)]
    if sum(mod_id not in RELEASE_LOADER_IDS for mod_id in ordered) > len(available):
        raise ValueError(f"Enable at most {len(available)} loaders without reserved dealer IDs")
    slots = iter(available)
    return {mod_id: RELEASE_LOADER_IDS[mod_id] if mod_id in RELEASE_LOADER_IDS else next(slots)
            for mod_id in ordered}


def dealer_save_profile(profile, offers):
    """Use a separate profile when the former layout would interpret IDs differently."""
    if offers == dict(zip(sorted(offers), OFFER_SLOTS)):
        return profile
    identity = sha256(repr((profile, sorted(offers.items()))).encode("ascii")).hexdigest()
    return "gws-map-" + identity[:12]


def runtime_save_profile(map_profile, offers, tipper):
    default = ("groundwork-mix-test0" if offers else "groundwork-tipper-v1") if tipper else "groundwork-mods-test"
    return dealer_save_profile(map_profile or default, offers)
