"""The entities exposed to Home Assistant.

PLACEHOLDERS: this list is a guess based on the values other people have read
out of the Halo Chlor GO app (pump mode, speed, pH, ORP, cell output). The real
list comes from inventorying the app's screens with Appium Inspector.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Entity:
    key: str  # used in topics and unique_id
    name: str
    kind: str  # "sensor" or "select"
    options: tuple[str, ...] = ()  # for kind == "select"
    unit: str | None = None  # for kind == "sensor"

    @property
    def writable(self) -> bool:
        return self.kind == "select"


ENTITIES: tuple[Entity, ...] = (
    Entity("pump_mode", "Pump mode", "select", options=("Off", "Auto", "On")),
    Entity("pump_speed", "Pump speed", "select", options=("Low", "Medium", "High")),
    Entity("ph", "pH", "sensor"),
    Entity("orp", "ORP", "sensor", unit="mV"),
    Entity("cell_output", "Cell output", "sensor", unit="%"),
)

BY_KEY: dict[str, Entity] = {e.key: e for e in ENTITIES}
