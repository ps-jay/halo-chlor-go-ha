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

    def __init__(self, screen="devices", pump="Auto", valve="Spa", light="Off", speed="High", colour="Aqua"):
        self.screen, self.pump, self.valve, self.light, self.speed = screen, pump, valve, light, speed
        self.colour = colour
        self.gestures: list[tuple[int, int]] = []
        self.taps: list[str] = []

    @property
    def _home_fixture(self):
        return "home_on" if self.pump == "On" else "home"  # speed buttons only while On

    @property
    def page_source(self):
        return source(self._home_fixture if self.screen == "home" else self.screen)

    def get_screenshot_as_png(self):
        if self.screen in ("lights", "colour_menu"):
            return lights_png(self.light, self.colour)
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
        elif how == screens.COLOUR_BUTTON:
            self.screen = "colour_menu"
        elif how == "//android.widget.Button[@text='CLOSE']" and self.screen == "colour_menu":
            self.screen = "lights"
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

    def execute_script(self, name, args):
        """The real app's colour menu: a tap just above a label picks that colour
        and the menu closes itself. Taps elsewhere (including on the label) do nothing."""
        assert name == "mobile: clickGesture"
        x, y = args["x"], args["y"]
        self.gestures.append((x, y))
        if self.screen != "colour_menu":
            return
        for colour in screens.LIGHT_COLOURS:
            px, py = screens.swatch_point(source("colour_menu"), colour)
            if abs(x - px) < 40 and abs(y - py) < 30:
                self.colour, self.screen = colour, "lights"
                if self.light == "Off":
                    self.light = "On"  # reported by the owner: choosing a colour turns Off lights on

    def back(self):
        self.taps.append("<back>")
        self.screen = "home"

    def quit(self):
        pass


def make(session) -> AppiumDriver:
    driver = AppiumDriver(Settings(adb_address="10.0.0.2:5555"), settle=0, poll=0, screen_timeout=2)
    driver._driver = session  # skip creating a real Appium session
    return driver


def test_read_state_opens_the_device_and_reads_both_tabs():
    session = FakeSession(screen="devices", pump="Auto", valve="Spa", light="Off")
    state = make(session).read_state()
    assert state == {
        "orp": "654", "ph": "7.5", "unit_status": "Standby",
        "pump_mode": "Auto", "pool_spa": "Spa", "light_mode": "Off", "light_colour": "Aqua",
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
    driver = AppiumDriver(Settings(adb_address="10.0.0.2:5555"), settle=0, poll=0, screen_timeout=5)
    driver._driver = session
    driver.read_state()
    row_taps = [t for t in session.taps if t.startswith("//android.widget.TextView")]
    assert len(row_taps) == 1


def fast(session, **kw) -> AppiumDriver:
    driver = AppiumDriver(Settings(adb_address="10.0.0.2:5555"), settle=0, poll=0, screen_timeout=5, **kw)
    driver._driver = session
    return driver


class SlowTabSession(FakeSession):
    """The tab switch takes a few polls: the old screen stays up for a while."""

    def __init__(self, polls_to_switch, **kw):
        super().__init__(**kw)
        self._pending = None  # (target screen, polls left)
        self._polls_to_switch = polls_to_switch

    @property
    def page_source(self):
        if self._pending is not None:
            target, left = self._pending
            if left > 0:
                self._pending = (target, left - 1)
                return source(self._home_fixture if self.screen == "home" else self.screen)
            self.screen, self._pending = target, None
        return super().page_source

    def click(self, how):
        if how in (screens.NAV_LIGHTS, screens.NAV_HOME):
            self.taps.append(how)
            self._pending = ("lights" if how == screens.NAV_LIGHTS else "home", self._polls_to_switch)
        else:
            super().click(how)


def test_slow_tab_switch_is_not_mistaken_for_a_missed_tap():
    session = SlowTabSession(polls_to_switch=4, screen="home")
    fast(session).read_state()
    assert session.taps.count(screens.NAV_LIGHTS) == 1
    assert session.taps.count(screens.NAV_HOME) == 1


class FadingSession(FakeSession):
    """The first screenshot of each screen is a frame mid-fade: no button looks selected."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.shots = 0

    def get_screenshot_as_png(self):
        self.shots += 1
        if self.shots in (1, 3):  # first frame on Home, first frame on Lights
            return screenshot_blank()
        return super().get_screenshot_as_png()


def screenshot_blank() -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (1920, 1080), (35, 38, 42)).save(out, "PNG")
    return out.getvalue()


def test_a_frame_with_no_selection_is_read_again():
    session = FadingSession(screen="home", pump="Auto", valve="Spa", light="Off")
    state = fast(session).read_state()
    assert state["pump_mode"] == "Auto" and state["pool_spa"] == "Spa" and state["light_mode"] == "Off"


class LaggingSession(FakeSession):
    """The app shows a pressed button as selected only after a few screenshots."""

    def __init__(self, lag, **kw):
        super().__init__(**kw)
        self._lag, self._shots_since_tap, self._shown = lag, None, None

    def click(self, how):
        super().click(how)
        if how in screens.PUMP_BUTTONS.values():
            self._shots_since_tap = 0

    def get_screenshot_as_png(self):
        if self._shots_since_tap is not None and self._shots_since_tap < self._lag:
            self._shots_since_tap += 1
            real, self.pump = self.pump, self._shown or self.pump
            try:
                return super().get_screenshot_as_png()
            finally:
                self.pump = real
        return super().get_screenshot_as_png()


def test_press_waits_until_the_new_selection_shows():
    session = LaggingSession(lag=2, screen="home", pump="Auto")
    session._shown = "Auto"  # what the screen keeps showing until the lag is over
    fast(session).apply("pump_mode", "Off")
    assert session.pump == "Off"
    assert session.taps == [screens.PUMP_BUTTONS["Off"]]  # tapped once, not repeatedly


def test_press_that_never_shows_gives_up_quietly(caplog):
    session = LaggingSession(lag=10**6, screen="home", pump="Auto")
    session._shown = "Auto"
    driver = fast(session, press_timeout=0.3)
    driver.apply("pump_mode", "Off")  # no exception: the Controller's read-back reports the truth
    assert "does not show it" in caplog.text


def test_every_colour_can_be_read():
    for colour in screens.LIGHT_COLOURS:  # includes White and the animated ones
        state = make(FakeSession(screen="home", light="On", colour=colour)).read_state()
        assert state["light_colour"] == colour


def test_every_colour_can_be_chosen_including_white_and_animated():
    for colour in screens.LIGHT_COLOURS:
        session = FakeSession(screen="home", light="On", colour="Aqua" if colour != "Aqua" else "Blue")
        make(session).apply("light_colour", colour)
        assert session.colour == colour, colour
        assert session.screen == "home"  # back on Home afterwards


def test_colour_is_chosen_by_tapping_above_the_label_not_on_it():
    session = FakeSession(screen="lights", light="On", colour="Aqua")
    make(session).apply("light_colour", "Blue")
    label_x, label_y = 825, 329  # Blue's label: [765,329][885,358]
    (x, y), = session.gestures
    assert x == 825 and y < label_y  # just above the label's top edge
    assert session.taps[0] == screens.COLOUR_BUTTON


def test_colour_already_showing_is_not_tapped():
    session = FakeSession(screen="lights", light="On", colour="Rainbow")
    make(session).apply("light_colour", "Rainbow")
    assert session.taps == [screens.NAV_HOME] and session.gestures == []


def test_choosing_a_colour_while_the_lights_are_off_turns_them_on():
    session = FakeSession(screen="home", light="Off", colour="Aqua")
    driver = make(session)
    driver.apply("light_colour", "Blue")
    assert session.colour == "Blue"
    assert session.light == "On"
    state = driver.read_state()
    assert state["light_mode"] == "On" and state["light_colour"] == "Blue"  # the read-back shows the side effect


class InfoSession:
    def __init__(self, info=None, error=None):
        self._info, self._error = info, error

    def execute_script(self, name, args):
        assert name == "mobile: deviceInfo"
        if self._error:
            raise self._error
        return self._info


def test_no_warning_when_the_display_is_the_calibrated_one(caplog):
    driver = make(FakeSession())
    driver._check_display(InfoSession({"realDisplaySize": "560x1080", "displayDensity": 240}))
    assert "calibrated" not in caplog.text


def test_wrong_density_after_a_reboot_is_warned_about_with_the_fix(caplog):
    # What actually happened: the size was right but Android reset the density to 160.
    driver = make(FakeSession())
    driver._check_display(InfoSession({"realDisplaySize": "560x1080", "displayDensity": 160}))
    assert "calibrated for 560x1080 at 240 dpi" in caplog.text
    assert "wm density 240" in caplog.text and "10.0.0.2:5555" in caplog.text


def test_wrong_size_is_warned_about(caplog):
    make(FakeSession())._check_display(InfoSession({"realDisplaySize": "1920x1080", "displayDensity": 240}))
    assert "1920x1080" in caplog.text


def test_display_check_never_breaks_a_session(caplog):
    make(FakeSession())._check_display(InfoSession(error=RuntimeError("not supported")))  # must not raise
