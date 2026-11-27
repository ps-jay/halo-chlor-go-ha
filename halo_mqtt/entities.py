"""The entities exposed to Home Assistant.

Taken from the app inventory (docs/app-inventory.md): the Home screen's
Off/Auto/On pump control, Pool/Spa valve selection and ORP/pH/status readouts,
and the Lights screen's Off/Auto/On.

Pump speed (Low/Medium/High) only has buttons while the pump is On.
"""

from __future__ import annotations

from dataclasses import dataclass

from .screens import LIGHT_COLOURS


@dataclass(frozen=True)
class Entity:
    key: str  # used in topics and unique_id
    name: str
    kind: str  # "sensor" or "select"
    options: tuple[str, ...] = ()  # for kind == "select"
    unit: str | None = None  # for kind == "sensor"
    device_class: str | None = None
    state_class: str | None = None
    # A command is only run while these (key, value) pairs hold in the app's
    # last read-back state; otherwise it is refused.
    requires: tuple[tuple[str, str], ...] = ()

    @property
    def writable(self) -> bool:
        return self.kind == "select"


ENTITIES: tuple[Entity, ...] = (
    # off: no pumping. auto: the unit chooses speed and pool/spa. on: the user does.
    Entity("pump_mode", "Pump mode", "select", options=("Off", "Auto", "On")),
    # Which way the actuated valves point. The user only controls it when the pump is On.
    Entity("pool_spa", "Pool/Spa", "select", options=("Pool", "Spa"), requires=(("pump_mode", "On"),)),
    # The speed buttons only exist while the pump is On; the unit picks the speed itself otherwise.
    Entity("pump_speed", "Pump speed", "select", options=("Low", "Medium", "High"), requires=(("pump_mode", "On"),)),
    Entity("light_mode", "Light mode", "select", options=("Off", "Auto", "On")),
    # Choosing a colour while the lights are Off turns them On (reported by the owner), so
    # light_mode may change too; the read-back after a command publishes both. Not yet
    # tried while the lights are Auto.
    Entity("light_colour", "Light colour", "select", options=LIGHT_COLOURS),
    Entity("unit_status", "Status", "sensor"),
    # The app shows "ORP was 654" in Standby: the last measured value, not a live one.
    Entity("orp", "ORP", "sensor", unit="mV", state_class="measurement"),
    Entity("ph", "pH", "sensor", device_class="ph", state_class="measurement"),
)

BY_KEY: dict[str, Entity] = {e.key: e for e in ENTITIES}
