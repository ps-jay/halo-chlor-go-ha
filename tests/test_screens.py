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


def test_every_light_colour_is_read_back():
    for colour in screens.LIGHT_COLOURS:
        state = screens.read_lights(source("lights"), lights_png("On", colour))
        assert state == {"light_mode": "On", "light_colour": colour}


def test_unknown_fill_is_left_out_not_guessed():
    # A colour we don't know (e.g. a custom one) must not be reported as the nearest known colour.
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(lights_png("On", "Aqua")))
    box = screens.button_boxes(source("lights"), {"c": screens.COLOUR_BUTTON})["c"]
    img.paste((120, 0, 120), box)
    out = io.BytesIO(); img.save(out, "PNG")
    state = screens.read_lights(source("lights"), out.getvalue())
    assert "light_colour" not in state and state["light_mode"] == "On"


def test_the_colours_are_distinguishable():
    # The closest pair of signatures must be far apart compared with the match tolerance.
    names = list(screens._COLOUR_GRIDS)
    gaps = [
        sum(abs(a - b) for a, b in zip(screens._COLOUR_GRIDS[x], screens._COLOUR_GRIDS[y])) / 27
        for i, x in enumerate(names) for y in names[i + 1:]
    ]
    assert min(gaps) > 2 * screens.COLOUR_TOLERANCE


def test_swatch_point_is_above_the_label():
    assert screens.swatch_point(source("colour_menu"), "Blue") == (825, 329 - screens.SWATCH_ABOVE_LABEL_PX)
    assert screens.swatch_point(source("colour_menu"), "Purple") is None
