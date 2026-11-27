"""Drivers talk to the Halo Chlor GO app. They are synchronous and blocking
(Appium's Python client is), so the controller runs them in a worker thread.
"""

from __future__ import annotations

import time
from typing import Protocol


class HaloDriver(Protocol):
    def read_state(self) -> dict[str, str]:
        """Read every entity's current value from the app."""

    def apply(self, key: str, value: str) -> None:
        """Set a writable entity to `value` through the app's UI.

        Must set an absolute value (never toggle) so a repeated call is harmless.
        """

    def close(self) -> None:
        """Release the app session."""


class FakeDriver:
    """In-memory stand-in so the MQTT side can be built and tested without a Pi."""

    def __init__(self, latency: float = 0.0) -> None:
        self._latency = latency
        self._state = {
            "pump_mode": "Auto",
            "pool_spa": "Spa",
            "light_mode": "Off",
            "light_colour": "Aqua",
            "unit_status": "Standby",
            "orp": "654",
            "ph": "7.5",
        }

    def read_state(self) -> dict[str, str]:
        time.sleep(self._latency)
        return dict(self._state)

    def apply(self, key: str, value: str) -> None:
        time.sleep(self._latency)
        self._state[key] = value
        if key == "light_colour" and self._state.get("light_mode") == "Off":
            self._state["light_mode"] = "On"  # like the real app: choosing a colour turns the lights on
        if key == "pump_mode":
            # Like the real app: speed buttons exist only while the pump is On,
            # and it starts on High.
            if value == "On":
                self._state.setdefault("pump_speed", "High")
            else:
                self._state.pop("pump_speed", None)

    def close(self) -> None:
        pass


def make_driver(settings) -> HaloDriver:
    if settings.driver == "fake":
        return FakeDriver(latency=1.0)
    if settings.driver == "appium":
        from .appium_driver import AppiumDriver  # needs the "appium" extra

        return AppiumDriver(settings)
    raise ValueError(f"unknown DRIVER: {settings.driver!r}")
