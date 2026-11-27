import asyncio
import threading
import time

import pytest

from halo_mqtt.core import Controller
from halo_mqtt.driver import FakeDriver


class BrokenApplyDriver(FakeDriver):
    """Pretends the UI tap sequence failed: the app never changes."""

    def apply(self, key, value):
        raise RuntimeError("element not found")


async def _run_briefly(controller, published, seconds=0.3):
    async def publish(state):
        published.append(dict(state))

    task = asyncio.create_task(controller.run(publish))
    await asyncio.sleep(seconds)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_submit_validation():
    c = Controller(FakeDriver(), poll_interval=60)
    assert c.submit("pump_mode", "Auto") is True
    assert c.submit("pump_mode", "Turbo") is False  # not an option
    assert c.submit("ph", "7.0") is False  # read-only sensor
    assert c.submit("nonsense", "x") is False  # unknown entity


async def test_initial_poll_publishes_state():
    published = []
    await _run_briefly(Controller(FakeDriver(), poll_interval=60), published)
    assert published and published[0]["pump_mode"] == "Auto"


async def test_command_is_applied_and_read_back():
    c = Controller(FakeDriver(), poll_interval=60)
    published = []
    assert c.submit("pump_mode", "Off")
    await _run_briefly(c, published)
    assert published[-1]["pump_mode"] == "Off"


async def test_failed_command_publishes_the_truth():
    c = Controller(BrokenApplyDriver(), poll_interval=60)
    published = []
    assert c.submit("pump_mode", "Off")
    await _run_briefly(c, published)
    # The app never changed, so the published value must still be the old one.
    assert published[-1]["pump_mode"] == "Auto"


async def test_polls_on_interval_when_idle():
    published = []
    await _run_briefly(Controller(FakeDriver(), poll_interval=0.1), published, seconds=0.45)
    assert len(published) >= 3


class OverlapDetectingDriver(FakeDriver):
    """Slow driver that records whether two calls were ever in flight at once."""

    def __init__(self):
        super().__init__()
        self._guard = threading.Lock()
        self._inside = 0
        self.max_inside = 0

    def _enter(self):
        with self._guard:
            self._inside += 1
            self.max_inside = max(self.max_inside, self._inside)
        time.sleep(0.3)
        with self._guard:
            self._inside -= 1

    def read_state(self):
        self._enter()
        return super().read_state()

    def apply(self, key, value):
        self._enter()
        super().apply(key, value)


async def test_driver_calls_never_overlap_across_a_restart():
    """The MQTT adapter cancels and restarts `run` when the broker reconnects.
    A driver call already running in its thread can't be cancelled, so the
    restarted run must wait for it: the Halo allows only one connection."""
    driver = OverlapDetectingDriver()
    c = Controller(driver, poll_interval=60)

    async def publish(state):
        pass

    first = asyncio.create_task(c.run(publish))
    await asyncio.sleep(0.1)  # first poll is now mid-call in its thread
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first

    second = asyncio.create_task(c.run(publish))
    await asyncio.sleep(0.9)
    second.cancel()
    with pytest.raises(asyncio.CancelledError):
        await second

    assert driver.max_inside == 1


class CountingDriver(FakeDriver):
    def __init__(self):
        super().__init__()
        self.applied = []

    def apply(self, key, value):
        self.applied.append((key, value))
        super().apply(key, value)


async def test_command_refused_when_requirement_not_met():
    driver = CountingDriver()  # starts with pump_mode=Auto
    c = Controller(driver, poll_interval=60)
    published = []
    assert c.submit("pool_spa", "Pool")  # valid value, but needs pump_mode=On
    await _run_briefly(c, published)
    assert driver.applied == []  # never reached the app
    assert published[-1]["pool_spa"] == "Spa"  # truth still published


async def test_command_runs_once_requirement_is_met():
    driver = CountingDriver()
    c = Controller(driver, poll_interval=60)
    published = []
    assert c.submit("pump_mode", "On")
    assert c.submit("pool_spa", "Pool")  # queued behind it, so sees pump_mode=On
    await _run_briefly(c, published, seconds=0.5)
    assert driver.applied == [("pump_mode", "On"), ("pool_spa", "Pool")]
    assert published[-1]["pool_spa"] == "Pool"


async def test_pump_speed_refused_while_pump_is_auto():
    driver = CountingDriver()
    c = Controller(driver, poll_interval=60)
    published = []
    assert c.submit("pump_speed", "Low")
    await _run_briefly(c, published)
    assert driver.applied == []
    assert "pump_speed" not in published[-1]


async def test_pump_speed_follows_pump_on():
    driver = CountingDriver()
    c = Controller(driver, poll_interval=60)
    published = []
    assert c.submit("pump_mode", "On")
    assert c.submit("pump_speed", "Low")
    await _run_briefly(c, published, seconds=0.5)
    assert driver.applied == [("pump_mode", "On"), ("pump_speed", "Low")]
    assert published[-1]["pump_speed"] == "Low"


async def test_light_colour_while_lights_are_off_is_applied_and_lights_come_on():
    driver = CountingDriver()  # starts with light_mode=Off
    c = Controller(driver, poll_interval=60)
    published = []
    assert c.submit("light_colour", "Rainbow")
    await _run_briefly(c, published)
    assert driver.applied == [("light_colour", "Rainbow")]
    assert published[-1]["light_colour"] == "Rainbow"
    assert published[-1]["light_mode"] == "On"  # the read-back shows the side effect
