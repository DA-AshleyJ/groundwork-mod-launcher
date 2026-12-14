"""Scope the FW30X donor bindings to one vehicle build, including nested builders."""
from contextvars import ContextVar
from contextlib import contextmanager

ID = "fellward-f30x"
MODEL = b"models/fw30x.glb"
MARKER = "!GWS_FELLWARD_30"
_active = ContextVar("fw30x", default=False)


def active():
    return _active.get()


def suffix():
    return b"-fellward-f30x" if active() else b"-volvo-ec950el"


@contextmanager
def session(vehicles):
    ids = {mod.mod_id for mod, _ in vehicles}
    if ID in ids and len(ids) != 1:
        raise ValueError("Select Fellward FW30X on its own in the vehicle list.")
    token = _active.set(ID in ids)
    try:
        yield
    finally:
        _active.reset(token)
