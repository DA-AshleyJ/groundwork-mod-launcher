"""One isolated EX-76 visual adapter per builder invocation."""
from contextvars import ContextVar
from contextlib import contextmanager

ID = "fellward-f30x"
LARGE = "fellward-f46x"
_current = ContextVar("fellward", default=None)


def active():
    return _current.get() is not None


def large():
    return _current.get() == LARGE


def selected():
    return _current.get()


def variant():
    return "fw46x" if large() else "fw30x"


def model():
    return f"models/{variant()}.glb".encode("ascii")


def marker():
    return "!GWS_FELLWARD_46" if large() else "!GWS_FELLWARD_30"


def suffix():
    return ("-" + (selected() or "volvo-ec950el")).encode("ascii")


@contextmanager
def session(vehicles):
    ids = {mod.mod_id for mod, _ in vehicles}
    solo = ids & {ID, LARGE}
    if solo and len(ids) != 1:
        raise ValueError("Select one Fellward tracked excavator on its own.")
    token = _current.set(next(iter(solo), None))
    try:
        yield
    finally:
        _current.reset(token)
