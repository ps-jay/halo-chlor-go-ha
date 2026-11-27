"""AppiumDriver's navigation and press logic, against a scripted fake session
that serves the real captured screens. No Appium server or Pi needed."""

import pytest
from helpers import home_png, lights_png, source

from halo_mqtt import screens
from halo_mqtt.appium_driver import AppiumDriver
from halo_mqtt.config import Settings


class FakeElement:
    def __init__(self, session, how):
        self._session, self._how = session, how

    def click(self):
        self._session.click(self._how)


class FakeSession:
    """Starts on a given screen; taps move between screens and change the
    selected buttons, like the real app."""

    def __init__(self, screen="devices", pump="Auto", valve="Spa", light="Off", speed="High"):
        self.screen, self.pump, self.valve, self.light, self.speed = screen, pump, valve, light, speed
        self.taps: list[str] = []

    @property
    def _home_fixture(self):
        return "home_on" if self.pump == "On" else "home"  # speed buttons only while On

    @property
    def page_source(self):
        return source(self._home_fixture if self.screen == "home" else self.screen)

    def get_screenshot_as_png(self):
        if self.screen == "lights":
            return lights_png(self.light)
        speed = self.speed if self.pump == "On" else None
        return home_png(self.pump, self.valve, speed, fixture=self._home_fixture)

    def find_element(self, by, value):
        return FakeElement(self, value)

    def click(self, how):
        self.taps.append(how)
        if how.startswith("//android.widget.TextView[starts-with(@text,'Halo Chlor')"):
            self.screen = "home"
        elif how == screens.NAV_LIGHTS:
            self.screen = "lights"
        elif how == screens.NAV_HOME:
            self.screen = "home"
        else:
            for value, desc in screens.PUMP_BUTTONS.items():
                if how == desc and self.screen == "home":
                    self.pump = value
            for value, desc in screens.VALVE_BUTTONS.items():
                if how == desc:
                    self.valve = value
            for value, desc in screens.SPEED_BUTTONS.items():
                if how == desc and self.pump == "On":
                    self.speed = value
            for value, desc in screens.LIGHT_BUTTONS.items():
                if how == desc and self.screen == "lights":
                    self.light = value

    def back(self):
        self.taps.append("<back>")
        self.screen = "home"

    def quit(self):
        pass


def make(session) -> AppiumDriver:
    driver = AppiumDriver(Settings(adb_address="10.0.0.2:5555"), settle=0, screen_timeout=2)
    driver._driver = session  # skip creating a real Appium session
    return driver


def test_read_state_opens_the_device_and_reads_both_tabs():
    session = FakeSession(screen="devices", pump="Auto", valve="Spa", light="Off")
    state = make(session).read_state()
    assert state == {
        "orp": "654", "ph": "7.5", "unit_status": "Standby",
        "pump_mode": "Auto", "pool_spa": "Spa", "light_mode": "Off",
    }
    assert session.screen == "home"  # left on Home, ready for the next call


def test_apply_taps_the_right_button():
    session = FakeSession(screen="home", pump="Auto")
    make(session).apply("pump_mode", "Off")
    assert session.taps == [screens.PUMP_BUTTONS["Off"]]
    assert session.pump == "Off"


def test_apply_is_idempotent_when_already_selected():
    session = FakeSession(screen="home", pump="Auto")
    make(session).apply("pump_mode", "Auto")
    assert session.taps == []  # nothing tapped


def test_light_command_goes_to_lights_and_back():
    session = FakeSession(screen="home", light="Off")
    make(session).apply("light_mode", "On")
    assert session.light == "On"
    assert session.taps == [screens.NAV_LIGHTS, screens.LIGHT_BUTTONS["On"], screens.NAV_HOME]
    assert session.screen == "home"


def test_pool_spa_refused_unless_pump_is_on():
    session = FakeSession(screen="home", pump="Auto", valve="Spa")
    with pytest.raises(RuntimeError, match="pump is On"):
        make(session).apply("pool_spa", "Pool")
    assert session.valve == "Spa" and screens.VALVE_BUTTONS["Pool"] not in session.taps


def test_pool_spa_allowed_when_pump_is_on():
    session = FakeSession(screen="home", pump="On", valve="Spa")
    make(session).apply("pool_spa", "Pool")
    assert session.valve == "Pool"


def test_pump_speed_taps_the_speed_button_while_on():
    session = FakeSession(screen="home", pump="On", speed="High")
    make(session).apply("pump_speed", "Low")
    assert session.taps == [screens.SPEED_BUTTONS["Low"]]
    assert session.speed == "Low"


def test_pump_speed_already_selected_is_not_tapped():
    session = FakeSession(screen="home", pump="On", speed="Low")
    make(session).apply("pump_speed", "Low")
    assert session.taps == []


def test_pump_speed_refused_unless_pump_is_on():
    session = FakeSession(screen="home", pump="Auto")
    with pytest.raises(RuntimeError, match="pump is On"):
        make(session).apply("pump_speed", "Low")
    assert session.taps == []


def test_read_state_includes_speed_only_while_on():
    on = make(FakeSession(screen="home", pump="On", speed="Medium")).read_state()
    assert on["pump_speed"] == "Medium"
    auto = make(FakeSession(screen="home", pump="Auto")).read_state()
    assert "pump_speed" not in auto


def test_unknown_key_is_rejected():
    with pytest.raises(ValueError):
        make(FakeSession(screen="home")).apply("cell_output", "50")


def test_closes_the_favourites_modal_before_continuing():
    session = FakeSession(screen="modal")

    def click(how, original=session.click):
        if how == "//android.widget.Button[@text='CLOSE']":
            session.taps.append(how)
            session.screen = "home"
        else:
            original(how)

    session.click = click
    make(session).read_state()
    assert session.taps[0] == "//android.widget.Button[@text='CLOSE']"


def test_error_drops_the_session_so_the_next_call_rebuilds_it():
    session = FakeSession(screen="settings")  # unknown screen; fake back() goes Home
    driver = make(session)
    session.screen = "nowhere"  # fixture doesn't exist -> source() raises
    with pytest.raises(FileNotFoundError):
        driver.read_state()
    assert driver._driver is None


class SlowConnectSession(FakeSession):
    """The device list stays on screen for a few polls after the row is tapped,
    as the app does while it connects."""

    def __init__(self, polls_to_connect, **kw):
        super().__init__(**kw)
        self._polls_left = None
        self._polls_to_connect = polls_to_connect

    @property
    def page_source(self):
        if self._polls_left is not None:
            if self._polls_left > 0:
                self._polls_left -= 1
                return source("devices")
            self._polls_left = None
            self.screen = "home"
        return super().page_source

    def click(self, how):
        super().click(how)
        if how.startswith("//android.widget.TextView[starts-with(@text,'Halo Chlor')"):
            self.screen = "devices"
            self._polls_left = self._polls_to_connect


def test_device_row_is_tapped_once_while_the_app_connects():
    session = SlowConnectSession(polls_to_connect=3, screen="devices")
    driver = AppiumDriver(Settings(adb_address="10.0.0.2:5555"), settle=0, screen_timeout=5)
    driver._driver = session
    driver.read_state()
    row_taps = [t for t in session.taps if t.startswith("//android.widget.TextView")]
    assert len(row_taps) == 1
