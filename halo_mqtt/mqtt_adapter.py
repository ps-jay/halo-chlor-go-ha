"""MQTT adapter: Home Assistant discovery, state publishing, command intake.

Topics (prefix defaults to "halo"):
    halo/status              "online" / "offline" (last-will), retained
    halo/<key>/state         current value, retained
    halo/<key>/set           command from Home Assistant, NOT retained
"""

from __future__ import annotations

import asyncio
import json
import logging

import aiomqtt

from .config import Settings
from .core import Controller
from .entities import ENTITIES, Entity

log = logging.getLogger(__name__)

DEVICE = {
    "identifiers": ["halo_chlor"],
    "name": "Halo Chlor",
    "manufacturer": "AstralPool",
}


def discovery_topic(settings: Settings, entity: Entity) -> str:
    return f"{settings.discovery_prefix}/{entity.kind}/halo_{entity.key}/config"


def discovery_payload(settings: Settings, entity: Entity) -> dict:
    prefix = settings.topic_prefix
    payload: dict = {
        "name": entity.name,
        "unique_id": f"halo_{entity.key}",
        "state_topic": f"{prefix}/{entity.key}/state",
        "availability_topic": f"{prefix}/status",
        "device": DEVICE,
    }
    if entity.kind == "select":
        payload["command_topic"] = f"{prefix}/{entity.key}/set"
        payload["options"] = list(entity.options)
    if entity.unit:
        payload["unit_of_measurement"] = entity.unit
    if entity.device_class:
        payload["device_class"] = entity.device_class
    if entity.state_class:
        payload["state_class"] = entity.state_class
    return payload


def state_messages(prefix: str, state: dict[str, str]) -> list[tuple[str, str]]:
    """(topic, payload) for every entity.

    A value the app did not give us (e.g. pump speed while the pump is Auto) is
    published as "None", which Home Assistant shows as unknown, so a stale
    retained value is never left behind.
    """
    return [(f"{prefix}/{e.key}/state", state.get(e.key, "None")) for e in ENTITIES]


class MqttAdapter:
    def __init__(self, settings: Settings, controller: Controller) -> None:
        self._s = settings
        self._controller = controller
        self._delay = 1.0

    async def run_forever(self) -> None:
        """Connect, serve, and reconnect with backoff if the broker goes away."""
        while True:
            try:
                await self._serve()
            except* aiomqtt.MqttError as group:
                log.warning("MQTT connection lost (%s); retrying in %.0fs", group.exceptions[0], self._delay)
            await asyncio.sleep(self._delay)
            self._delay = min(self._delay * 2, 60.0)

    async def _serve(self) -> None:
        prefix = self._s.topic_prefix
        client = aiomqtt.Client(
            hostname=self._s.mqtt_host,
            port=self._s.mqtt_port,
            username=self._s.mqtt_user,
            password=self._s.mqtt_password,
            will=aiomqtt.Will(topic=f"{prefix}/status", payload="offline", qos=1, retain=True),
        )
        async with client:
            self._delay = 1.0  # connected: the next outage backs off afresh
            await client.publish(f"{prefix}/status", "online", qos=1, retain=True)
            for entity in ENTITIES:
                await client.publish(
                    discovery_topic(self._s, entity),
                    json.dumps(discovery_payload(self._s, entity)),
                    qos=1,
                    retain=True,
                )
            await client.subscribe(f"{prefix}/+/set", qos=1)

            async def publish_state(state: dict[str, str]) -> None:
                for topic, payload in state_messages(prefix, state):
                    await client.publish(topic, payload, qos=1, retain=True)

            async def listen() -> None:
                async for message in client.messages:
                    if message.retain:
                        # Never act on a retained command: it would replay on
                        # every reconnect.
                        log.warning("ignoring retained command on %s", message.topic)
                        continue
                    parts = str(message.topic).split("/")
                    if len(parts) < 2:
                        continue
                    self._controller.submit(parts[-2], message.payload.decode())

            async with asyncio.TaskGroup() as tg:
                tg.create_task(listen())
                tg.create_task(self._controller.run(publish_state))
