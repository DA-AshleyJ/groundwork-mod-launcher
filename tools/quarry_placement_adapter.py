"""Placeable tool state and slot-scoped persistence for the Groundwork adapter."""
from dataclasses import asdict, dataclass, replace
import json
from math import isfinite
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol
from uuid import uuid4

@dataclass(frozen=True)
class Placement:
    id: str
    asset: str
    position: tuple[float, float, float]
    heading_degrees: int


class World(Protocol):
    def ground_under_aim(self) -> tuple[float, float, float] | None: ...
    def blocked_reason(self, placement: Placement) -> str | None: ...
    def show_preview(self, placement: Placement | None, reason: str | None) -> None: ...
    def ensure_spawned(self, placement: Placement) -> None:
        """Create the model and collision together, idempotent by placement ID."""
        ...
    def remove(self, placement_id: str) -> None: ...


class PlacementTool:
    def __init__(self, world: World, slot: Path, map_id: str):
        self.world = world
        self.sidecar = slot.with_suffix(".quick-placements.json")
        self.map_id = map_id
        self.catalogue = {"village-house": "Quarry site office"}
        self.selected = None
        self.heading = 0
        self.preview = None
        self.placed = self._read()

    def _read(self):
        try:
            with self.sidecar.open(encoding="utf-8") as stream:
                data = json.load(stream)
        except FileNotFoundError:
            return {}
        if data["version"] != 1 or data["map_id"] != self.map_id:
            raise ValueError("Placement data belongs to a different worksite or version.")
        result = {}
        for row in data["placements"]:
            item = Placement(row["id"], row["asset"], tuple(row["position"]), row["heading_degrees"])
            if (not isinstance(item.id, str) or not item.id or item.id in result
                    or not isinstance(item.asset, str) or not item.asset
                    or not self._valid_position(item.position)
                    or type(item.heading_degrees) is not int or not 0 <= item.heading_degrees < 360):
                raise ValueError("Invalid saved placement.")
            result[item.id] = item
        return result

    @staticmethod
    def _valid_position(position):
        return len(position) == 3 and all(type(v) in (int, float) and isfinite(v) for v in position)

    def _write(self, placements):
        data = {"version": 1, "map_id": self.map_id,
                "placements": [asdict(item) for item in placements.values()]}
        pending = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.sidecar.parent,
                                    delete=False) as stream:
                pending = Path(stream.name)
                json.dump(data, stream, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            pending.replace(self.sidecar)
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)

    def restore(self):
        for item in self.placed.values():
            if item.asset in self.catalogue:
                self.world.ensure_spawned(item)

    def select(self, asset):
        if asset not in self.catalogue:
            raise ValueError("That item is unavailable.")
        self.selected = asset
        self.heading = 0
        self.aim()

    def aim(self):
        if self.selected is None:
            return "Select an item."
        position = self.world.ground_under_aim()
        if position is None or not self._valid_position(position):
            self.preview = None
            reason = "Aim at the ground."
        else:
            self.preview = Placement("", self.selected, tuple(position), self.heading)
            reason = self.world.blocked_reason(self.preview)
        self.world.show_preview(self.preview, reason)
        return reason

    def rotate(self, direction):
        if self.selected is not None:
            self.heading = (self.heading + (15 if direction > 0 else -15)) % 360
            self.aim()

    def cancel(self):
        self.selected = None
        self.preview = None
        self.world.show_preview(None, None)

    def place(self):
        reason = self.aim()
        if reason is not None:
            return reason
        item = replace(self.preview, id=uuid4().hex)
        updated = {**self.placed, item.id: item}
        self.world.ensure_spawned(item)
        try:
            self._write(updated)
        except OSError:
            self.world.remove(item.id)
            raise
        self.placed = updated
        self.cancel()
        return None
