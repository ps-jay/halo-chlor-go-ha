"""The controller: one queue, one worker, one app connection.

The Halo only allows a single connection at a time, so polls and commands must
never overlap. Everything that touches the driver goes through `Controller.run`.
This module knows nothing about MQTT.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable

from .driver import HaloDriver
from .entities import BY_KEY

log = logging.getLogger(__name__)

Publish = Callable[[dict[str, str]], Awaitable[None]]


class Controller:
    def __init__(self, driver: HaloDriver, poll_interval: float) -> None:
        self._driver = driver
        self._poll_interval = poll_interval
        self._queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        self.last_state: dict[str, str] = {}
        # `run` can be cancelled and restarted (the MQTT adapter does this on a
        # reconnect), but a driver call already running in its thread cannot be
        # cancelled. This lock makes a restarted `run` wait for it, so the app
        # never sees two overlapping sessions.
        self._driver_lock = threading.Lock()

    def submit(self, key: str, value: str) -> bool:
        """Queue a command. Returns False (and logs why) if it is not valid."""
        entity = BY_KEY.get(key)
        if entity is None:
            log.warning("command for unknown entity %r ignored", key)
            return False
        if not entity.writable:
            log.warning("command for read-only entity %r ignored", key)
            return False
        if value not in entity.options:
            log.warning("invalid value %r for %s (options: %s)", value, key, entity.options)
            return False
        self._queue.put_nowait((key, value))
        return True

    def _call_driver(self, fn, *args):
        with self._driver_lock:
            return fn(*args)

    async def run(self, publish: Publish) -> None:
        """Poll on an interval and run queued commands, one at a time."""
        await self._poll(publish)
        while True:
            try:
                key, value = await asyncio.wait_for(self._queue.get(), self._poll_interval)
            except asyncio.TimeoutError:
                await self._poll(publish)
                continue
            await self._command(key, value, publish)

    async def _poll(self, publish: Publish) -> None:
        try:
            state = await asyncio.to_thread(self._call_driver, self._driver.read_state)
        except Exception:
            log.exception("reading state from the app failed")
            return
        self.last_state = state
        await publish(state)

    async def _command(self, key: str, value: str, publish: Publish) -> None:
        for need_key, need_value in BY_KEY[key].requires:
            actual_need = self.last_state.get(need_key)
            if actual_need != need_value:
                # Refuse rather than guess. Still publish the truth below.
                log.warning(
                    "refusing %s=%s: needs %s=%s but the app reports %r",
                    key, value, need_key, need_value, actual_need,
                )
                await self._poll(publish)
                return
        log.info("applying %s=%s", key, value)
        try:
            await asyncio.to_thread(self._call_driver, self._driver.apply, key, value)
        except Exception:
            log.exception("applying %s=%s failed", key, value)
        # Always read back and publish what the app really says, so Home
        # Assistant never shows a value that isn't true.
        await self._poll(publish)
        actual = self.last_state.get(key)
        if actual != value:
            log.warning("after setting %s=%s the app reports %r", key, value, actual)
