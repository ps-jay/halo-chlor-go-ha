"""Settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_user: str | None = None
    mqtt_password: str | None = None
    topic_prefix: str = "halo"
    discovery_prefix: str = "homeassistant"
    poll_interval: float = 60.0  # seconds between state reads when idle
    driver: str = "fake"  # "fake" or "appium"
    appium_url: str = "http://localhost:4723"
    adb_address: str | None = None  # e.g. "192.168.1.50:5555"
    device_name: str = "Halo Chlor"  # the row to open on the app's device list

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            mqtt_host=_env("MQTT_HOST", "localhost"),
            mqtt_port=int(_env("MQTT_PORT", "1883")),
            mqtt_user=_env("MQTT_USER"),
            mqtt_password=_env("MQTT_PASSWORD"),
            topic_prefix=_env("TOPIC_PREFIX", "halo"),
            discovery_prefix=_env("DISCOVERY_PREFIX", "homeassistant"),
            poll_interval=float(_env("POLL_INTERVAL", "60")),
            driver=_env("DRIVER", "fake"),
            appium_url=_env("APPIUM_URL", "http://localhost:4723"),
            adb_address=_env("ADB_ADDRESS"),
            device_name=_env("HALO_DEVICE_NAME", "Halo Chlor"),
        )
