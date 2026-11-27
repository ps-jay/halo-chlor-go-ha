"""Drive the Halo Chlor GO Android app through Appium (UiAutomator2).

Synchronous and blocking; the Controller runs it in a worker thread, one call
at a time (the chlorinator allows a single connection).

Design rules:

* Buttons are found by their `content-desc`, never by coordinates.
* Every command sets an absolute value. If the button is already shown as
  selected nothing is tapped, so a repeated command is harmless.
* Nothing here assumes a tap worked. The Controller reads the state back after
  every command and publishes what the app really shows.
* On any error the Appium session is dropped and rebuilt on the next call, and
  the error is raised for the Controller to log.

Pump speed and Pool/Spa are only pressed while the pump is On.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy

from . import screens
from .config import Settings
from .screens import Screen

log = logging.getLogger(__name__)

APP_PACKAGE = "au.com.fabtronics.halochlorgo"


def _home_expected(state: dict[str, str]) -> set[str]:
    """Controls that must show a selected button on Home (speed only exists when On)."""
    return {"pump_mode", "pool_spa"} | ({"pump_speed"} if state.get("pump_mode") == "On" else set())


def _lights_expected(state: dict[str, str]) -> set[str]:
    return {"light_mode"}


class AppiumDriver:
    def __init__(
        self,
        settings: Settings,
        *,
        settle: float = 1.5,
        poll: float = 0.1,
        press_timeout: float = 8.0,
        screen_timeout: float = 45.0,
    ) -> None:
        if settings.adb_address is None:
            raise ValueError("ADB_ADDRESS is required for DRIVER=appium")
        if "'" in settings.device_name:
            raise ValueError("HALO_DEVICE_NAME must not contain a single quote")
        self._s = settings
        self._settle = settle  # pause when the screen is unrecognised or the app is starting
        self._poll = poll  # pause between checks while waiting for the screen to change
        self._press_timeout = press_timeout  # how long to wait for a pressed button to show as selected
        self._screen_timeout = screen_timeout
        self._driver: webdriver.Remote | None = None

    # -- HaloDriver interface -------------------------------------------------

    def read_state(self) -> dict[str, str]:
        try:
            self._go(Screen.HOME)
            state = self._read_screen(screens.read_home, _home_expected)
            # The light's state lives on its own tab; come back to Home after,
            # so the next call starts from a known screen.
            self._go(Screen.LIGHTS)
            state.update(self._read_screen(screens.read_lights, _lights_expected))
            self._go(Screen.HOME)
            return state
        except Exception:
            self._reset()
            raise

    def apply(self, key: str, value: str) -> None:
        try:
            if key == "pump_mode":
                self._go(Screen.HOME)
                self._press(key, screens.PUMP_BUTTONS, value, screens.read_home)
            elif key in ("pool_spa", "pump_speed"):
                self._go(Screen.HOME)
                # The Controller checks this too; check against the screen as well.
                if self._read_screen(screens.read_home, _home_expected).get("pump_mode") != "On":
                    raise RuntimeError(f"{key} can only be changed while the pump is On")
                buttons = screens.VALVE_BUTTONS if key == "pool_spa" else screens.SPEED_BUTTONS
                self._press(key, buttons, value, screens.read_home)
            elif key == "light_mode":
                self._go(Screen.LIGHTS)
                self._press(key, screens.LIGHT_BUTTONS, value, screens.read_lights)
                self._go(Screen.HOME)
            elif key == "light_colour":
                self._go(Screen.LIGHTS)
                self._set_colour(value)
                self._go(Screen.HOME)
            else:
                raise ValueError(f"the Appium driver cannot set {key!r}")
        except Exception:
            self._reset()
            raise

    def close(self) -> None:
        self._reset()

    # -- session --------------------------------------------------------------

    def _session(self) -> webdriver.Remote:
        if self._driver is None:
            options = UiAutomator2Options().load_capabilities(
                {
                    "platformName": "Android",
                    "appium:automationName": "UiAutomator2",
                    "appium:udid": self._s.adb_address,
                    "appium:autoLaunch": False,  # we start the app ourselves, only if needed
                    "appium:noReset": True,
                    "appium:newCommandTimeout": 3600,
                    "appium:uiautomator2ServerInstallTimeout": 120000,
                    "appium:ignoreHiddenApiPolicyError": True,
                }
            )
            log.info("opening Appium session to %s", self._s.adb_address)
            self._driver = webdriver.Remote(self._s.appium_url, options=options)
            self._check_display(self._driver)
        return self._driver

    def _check_display(self, driver) -> None:
        """Warn if the display is not the one the readers were calibrated on.

        A different size or density changes how the app lays itself out, and the
        pixel measurements (selected buttons, colour fills, the colour swatch tap
        point) would be wrong. This only warns: it never changes the device.
        """
        try:
            info = driver.execute_script("mobile: deviceInfo", {})
            actual = (info.get("realDisplaySize"), info.get("displayDensity"))
        except Exception:
            log.debug("could not read the display size and density", exc_info=True)
            return
        if actual != (screens.CALIBRATED_SIZE, screens.CALIBRATED_DENSITY):
            log.warning(
                "display is %s at %s dpi, but this driver is calibrated for %s at %s dpi; readings may be "
                "wrong. Fix: adb -s %s shell wm size %s && adb -s %s shell wm density %s",
                actual[0], actual[1], screens.CALIBRATED_SIZE, screens.CALIBRATED_DENSITY,
                self._s.adb_address, screens.CALIBRATED_SIZE, self._s.adb_address, screens.CALIBRATED_DENSITY,
            )

    def _reset(self) -> None:
        driver, self._driver = self._driver, None
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                log.debug("error closing Appium session", exc_info=True)

    # -- screen handling ------------------------------------------------------

    def _snapshot(self) -> tuple[str, bytes]:
        d = self._session()
        return d.page_source, d.get_screenshot_as_png()

    def _tap(self, desc: str) -> None:
        self._session().find_element(AppiumBy.ACCESSIBILITY_ID, desc).click()

    def _read_screen(
        self,
        read: Callable[[str, bytes], dict[str, str]],
        expected: Callable[[dict[str, str]], set[str]],
    ) -> dict[str, str]:
        """Snapshot and read the current screen.

        Right after a screen change the screenshot can catch a frame that is
        still fading in, with no selected button. If a control that must be
        selected is missing, look again (a few times) before giving up.
        """
        state: dict[str, str] = {}
        for _ in range(3):
            state = read(*self._snapshot())
            if expected(state) <= state.keys():
                break
            time.sleep(self._poll * 3)
        return state

    def _wait_to_leave(self, here: Screen, deadline: float, limit: float = 3.0) -> None:
        """After a tap, wait until the screen is no longer `here`.

        The next step is decided only once the app has moved on, so a slow
        transition is never mistaken for a tap that missed (and tapped again).
        """
        stop = min(deadline, time.monotonic() + limit)
        while time.monotonic() < stop:
            if screens.identify(self._session().page_source) is not here:
                return
            time.sleep(self._poll)

    def _go(self, target: Screen) -> None:
        """Navigate to `target` (HOME or LIGHTS), opening the device if needed."""
        d = self._session()
        deadline = time.monotonic() + self._screen_timeout
        while time.monotonic() < deadline:
            source = d.page_source
            here = screens.identify(source)
            if here is target:
                return
            if here is Screen.HOME and target is Screen.LIGHTS:
                self._tap(screens.NAV_LIGHTS)
                self._wait_to_leave(here, deadline)
            elif here is Screen.LIGHTS and target is Screen.HOME:
                self._tap(screens.NAV_HOME)
                self._wait_to_leave(here, deadline)
            elif here is Screen.DEVICE_LIST:
                log.info("opening %r (this takes the chlorinator's connection)", self._s.device_name)
                d.find_element(
                    AppiumBy.XPATH, f"//android.widget.TextView[starts-with(@text,'{self._s.device_name}')]"
                ).click()
                # Connecting takes a few seconds. Wait it out: tapping again
                # would restart the connection.
                while screens.identify(d.page_source) is Screen.DEVICE_LIST:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("the app did not leave the device list after tapping the device")
                    time.sleep(self._poll)
            elif here is Screen.MODAL:
                d.find_element(AppiumBy.XPATH, "//android.widget.Button[@text='CLOSE']").click()
                self._wait_to_leave(here, deadline)
            elif screens.current_package(source) != APP_PACKAGE:
                log.info("app is not in the foreground; starting it")
                d.activate_app(APP_PACKAGE)
                time.sleep(self._settle)  # nothing to poll for yet: the app is starting
            else:
                log.info("unrecognised screen; going back")
                d.back()
                time.sleep(self._settle)
        raise TimeoutError(f"did not reach {target.value} within {self._screen_timeout:.0f}s")

    def _press(
        self,
        key: str,
        buttons: dict[str, str],
        value: str,
        read: Callable[[str, bytes], dict[str, str]],
    ) -> None:
        """Tap the button for `value` unless it is already shown as selected.

        After the tap, look until the button shows as selected (or
        `press_timeout` passes) instead of waiting a fixed time. A press that
        never shows is only logged: the Controller reads the state back and
        publishes what the app really says.
        """
        expected = _home_expected if read is screens.read_home else _lights_expected
        if self._read_screen(read, expected).get(key) == value:
            log.info("%s is already %s; nothing to tap", key, value)
            return
        self._tap(buttons[value])
        self._wait_selected(read, key, value)

    def _wait_selected(self, read: Callable[[str, bytes], dict[str, str]], key: str, value: str) -> bool:
        """Look until `key` shows as `value`, for up to `press_timeout`. Logs, never raises."""
        deadline = time.monotonic() + self._press_timeout
        while True:
            if read(*self._snapshot()).get(key) == value:
                return True
            if time.monotonic() >= deadline:
                log.warning("%s=%s was pressed but the app does not show it after %.0fs", key, value, self._press_timeout)
                return False

    def _set_colour(self, colour: str) -> None:
        """Choose a light colour from the colour menu (Lights tab must be showing)."""
        state = self._read_screen(screens.read_lights, _lights_expected)
        if state.get("light_colour") == colour:
            log.info("light_colour is already %s; nothing to tap", colour)
            return
        d = self._session()
        deadline = time.monotonic() + self._screen_timeout
        self._tap(screens.COLOUR_BUTTON)
        while screens.identify(source := d.page_source) is not Screen.MODAL:  # wait for the menu
            if time.monotonic() >= deadline:
                raise TimeoutError("the colour menu did not open")
            time.sleep(self._poll)
        point = screens.swatch_point(source, colour)
        if point is None:
            raise ValueError(f"{colour!r} is not in the colour menu")
        # The swatch is an unlabelled image: it is tapped just above its label.
        d.execute_script("mobile: clickGesture", {"x": point[0], "y": point[1]})
        self._wait_to_leave(Screen.MODAL, deadline)  # the menu closes itself once a colour is chosen
        self._go(Screen.LIGHTS)  # closes the menu with CLOSE if it is somehow still open
        self._wait_selected(screens.read_lights, "light_colour", colour)
