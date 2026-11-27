from halo_mqtt import screens
from halo_mqtt.screens import Screen
from helpers import home_png, lights_png, source


def test_identify_each_screen():
    assert screens.identify(source("devices")) is Screen.DEVICE_LIST
    assert screens.identify(source("home")) is Screen.HOME
    assert screens.identify(source("lights")) is Screen.LIGHTS
    assert screens.identify(source("modal")) is Screen.MODAL  # Favourites dialog over Home
    assert screens.identify(source("settings")) is Screen.UNKNOWN


def test_current_package():
    assert screens.current_package(source("home")) == "au.com.fabtronics.halochlorgo"


def test_clean_strips_appium_nul_marker():
    assert screens.clean("Halo Chlor??????") == "Halo Chlor"
    assert screens.clean(None) == ""


def test_read_home_text_and_selection():
    state = screens.read_home(source("home"), home_png(pump="Auto", valve="Spa"))
    assert state == {"orp": "654", "ph": "7.5", "unit_status": "Standby", "pump_mode": "Auto", "pool_spa": "Spa"}


def test_read_home_each_pump_button():
    for pump in ("Off", "Auto", "On"):
        assert screens.read_home(source("home"), home_png(pump=pump, valve="Pool"))["pump_mode"] == pump


def test_nothing_selected_is_left_out_not_guessed():
    state = screens.read_home(source("home"), home_png())
    assert "pump_mode" not in state and "pool_spa" not in state
    assert state["ph"] == "7.5"  # text still read


def test_read_lights():
    for light in ("Off", "Auto", "On"):
        assert screens.read_lights(source("lights"), lights_png(light)) == {"light_mode": light}


def test_orp_without_was_prefix():
    src = source("home").replace("ORP was 654", "ORP 701").replace("PH was 7.5", "PH 7.2")
    state = screens.read_home(src, home_png(pump="Auto", valve="Spa"))
    assert state["orp"] == "701" and state["ph"] == "7.2"


def test_speed_is_read_while_the_pump_is_on():
    for speed in ("Low", "Medium", "High"):
        state = screens.read_home(source("home_on"), home_png(pump="On", valve="Pool", speed=speed, fixture="home_on"))
        assert state["pump_speed"] == speed and state["pump_mode"] == "On"
    assert state["unit_status"] == "Sanitising"


def test_no_speed_reported_when_the_pump_is_not_on():
    # The speed buttons are not on screen at all, so there is nothing to read.
    assert "pump_speed" not in screens.read_home(source("home"), home_png(pump="Auto", valve="Spa"))
