"""Only this checked arm table matches the measured deck and throat datums."""
from hashlib import sha256

MEASURED_HOOK_MOTION = "26cbf75f7f63a173e93b0e18b21b2108792394df983e8ac464f3ad3b4e290da5"


def supported_body_exchange(track):
    return track is not None and sha256(track).hexdigest() == MEASURED_HOOK_MOTION
