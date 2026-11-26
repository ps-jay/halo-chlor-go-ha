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
            "pump_speed": "Low",
            "ph": "7.4",
            "orp": "710",
            "cell_output": "40",
        }

    def read_state(self) -> dict[str, str]:
        time.sleep(self._latency)
        return dict(self._state)

    def apply(self, key: str, value: str) -> None:
        time.sleep(self._latency)
        self._state[key] = value

    def close(self) -> None:
        pass


def make_driver(settings) -> HaloDriver:
    if settings.driver == "fake":
        return FakeDriver(latency=1.0)
    if settings.driver == "appium":
        raise NotImplementedError(
            "The Appium driver is not written yet: first inventory the app's "
            "screens with Appium Inspector (see README)."
        )
    raise ValueError(f"unknown DRIVER: {settings.driver!r}")
