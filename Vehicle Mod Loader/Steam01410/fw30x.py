"""EX-76 family. Keep per-model assembly state scoped to a single builder call."""
from contextlib import contextmanager
from contextvars import ContextVar

ID = "fellward-f30x"
LARGE = "fellward-f46x"
X96 = "volvo-ec950el"
MODELS = {X96: "v0950", ID: "fw30x", LARGE: "fw46x"}
CARDS = {X96: b"ui/store-cards/gwm08.png", ID: b"ui/store-cards/gwm19.png",
         LARGE: b"ui/store-cards/gwm20.png"}
_fleet = ContextVar("excavator_rigs", default=None)
_current = ContextVar("excavator_model", default=None)


def rigs():
    return _fleet.get() or {}


def enabled():
    return tuple(key for key in (ID, LARGE) if key in rigs())


def selected():
    model_id = _current.get()
    return None if model_id == X96 else model_id


def active():
    return bool(selected()) if _current.get() else bool(enabled())


def large():
    return selected() == LARGE


def variant():
    return MODELS[_current.get() or X96]


def model(key=None):
    return f"models/{MODELS[key] if key else variant()}.glb".encode("ascii")


def marker():
    return "!GWS_FELLWARD_46" if large() else "!GWS_FELLWARD_30"


def suffix():
    return ("-" + (selected() or X96)).encode("ascii")


@contextmanager
def using(mod_id):
    token = _current.set(mod_id or X96)
    try:
        yield
    finally:
        _current.reset(token)


@contextmanager
def session(vehicles):
    from excavator_rig import read_rig
    packages = {mod.mod_id: mod for mod, _ in vehicles}
    # A fixed order keeps the camera table, model routing and rebuilds deterministic.
    fleet = {key: read_rig(packages[key].rig, key) for key in MODELS if key in packages}
    token = _fleet.set(fleet)
    try:
        yield
    finally:
        _fleet.reset(token)
