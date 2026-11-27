"""Reading the Halo Chlor GO app's screens. Pure functions, no Appium.

Input is what Appium gives us: the page source (XML text) and a screenshot
(PNG bytes). See docs/app-inventory.md for where each of these comes from.

Two facts shape this module:

* The app marks the *selected* Off/Auto/On or Pool/Spa button only by colour
  (selected = dark fill with an orange icon). The accessibility tree has no
  selected/checked flag, so selection is read from screenshot pixels.
* Appium renders the NUL characters the app puts in some strings as "?".
"""

from __future__ import annotations

import enum
import io
import re
import xml.etree.ElementTree as ET

Box = tuple[int, int, int, int]  # x0, y0, x1, y1 in screen pixels

# content-desc of each control, keyed by the value it sets.
PUMP_BUTTONS = {
    "Off": "Off Button. Tap to change to off",
    "Auto": "Auto Button. Tap to change to auto",
    "On": "On Button. Tap to change to on",
}
VALVE_BUTTONS = {
    "Pool": "Pool Mode Button. Tap to change to pool mode",
    "Spa": "Spa Mode Button. Tap to change to spa mode",
}
# Only on screen while the pump is On.
SPEED_BUTTONS = {
    "Low": "Low Speed Button. Tap to change pump speed to low",
    "Medium": "Medium Speed Button. Tap to change pump speed to medium",
    "High": "High Speed Button. Tap to change pump speed to high",
}
LIGHT_BUTTONS = {
    "Off": "Off Button. Tap to change light of this zone to off",
    "Auto": "Auto Button. Tap to change light of this zone to auto",
    "On": "On Button. Tap to change light of this zone to on",
}
# The display the readers were calibrated on: the app's own portrait window, so
# nothing is letterboxed. The density matters as much as the size: it sets how
# big the app lays itself out, and every pixel measurement here depends on it.
CALIBRATED_SIZE = "560x1080"
CALIBRATED_DENSITY = 240

COLOUR_BUTTON = "Light Colour Button. Tap to change light colour of this zone"

# The light colours that can be chosen from the colour menu. (The menu also has
# Custom Colour, Custom Pattern and Sync, which are not colours and are left out.)
LIGHT_COLOURS = ("Blue", "Magenta", "Red", "Orange", "Green", "Aqua", "White", "Rainbow", "Ocean", "Disco")

# What the Colour button's fill looks like for each choice, measured on the real
# app: the mean colour of each cell of a 3x3 grid over the button (row-major,
# R, G, B per cell = 27 numbers). The fills are static images: three frames two
# seconds apart were identical. The closest two (Blue and Ocean) differ by 38.8
# per value on average; a reading is accepted within COLOUR_TOLERANCE of one.
_COLOUR_GRIDS = {
    "Blue": (62, 62, 238, 45, 45, 255, 59, 59, 242, 27, 27, 255, 0, 0, 255, 18, 18, 255, 60, 60, 239, 43, 43, 255, 56, 57, 243),
    "Magenta": (237, 62, 238, 255, 45, 255, 242, 59, 242, 255, 27, 255, 255, 0, 255, 255, 18, 255, 238, 60, 239, 255, 43, 255, 243, 57, 243),
    "Red": (237, 62, 63, 255, 45, 45, 242, 59, 59, 255, 27, 27, 255, 0, 0, 255, 18, 18, 238, 60, 61, 255, 43, 43, 243, 57, 57),
    "Orange": (237, 176, 63, 255, 181, 45, 242, 178, 59, 255, 175, 27, 255, 165, 0, 255, 171, 18, 238, 176, 61, 255, 180, 43, 243, 177, 57),
    "Green": (161, 226, 162, 164, 241, 164, 162, 230, 163, 156, 240, 156, 144, 238, 144, 152, 239, 152, 161, 227, 161, 163, 241, 163, 162, 231, 162),
    "Aqua": (62, 237, 238, 45, 255, 255, 59, 242, 242, 27, 255, 255, 0, 255, 255, 18, 255, 255, 60, 238, 239, 43, 255, 255, 56, 243, 243),
    "White": (237, 237, 238, 255, 255, 255, 242, 242, 242, 255, 255, 255, 255, 255, 255, 255, 255, 255, 238, 238, 239, 255, 255, 255, 243, 243, 243),
    "Rainbow": (202, 62, 199, 255, 139, 46, 118, 244, 89, 201, 27, 206, 255, 114, 1, 90, 255, 62, 202, 60, 200, 255, 138, 43, 116, 245, 88),
    "Ocean": (71, 161, 235, 86, 139, 250, 60, 124, 240, 39, 151, 250, 50, 114, 249, 20, 105, 249, 69, 161, 236, 84, 137, 250, 58, 123, 241),
    "Disco": (144, 78, 73, 137, 142, 71, 86, 97, 122, 153, 95, 54, 59, 110, 62, 79, 63, 130, 141, 126, 79, 67, 110, 112, 108, 85, 142),
}
COLOUR_TOLERANCE = 15.0

# The colour menu's swatches are unlabelled images, so a choice is made by
# tapping above its text label. Tapping the label itself does nothing.
SWATCH_ABOVE_LABEL_PX = 40

NAV_HOME = "Home"
NAV_LIGHTS = "Lights"

# Measured on real screenshots: selected buttons are 2.6-12% orange pixels (the
# small speed buttons are at the low end),
# unselected buttons exactly 0%. 1% sits clear of both.
ORANGE_MIN_FRACTION = 0.01

_ORP = re.compile(r"^ORP(?: was)? (-?\d+)$")
_PH = re.compile(r"^PH(?: was)? (\d+(?:\.\d+)?)$")
_CLOCK = re.compile(r"^\d{1,2}:\d{2} ?[AP]M$")
_NOT_STATUS = {"Favourites", "Settings", "Disconnect", "Pool", "Spa", "Off", "Auto", "On", "Home", "Lights"}


class Screen(enum.Enum):
    DEVICE_LIST = "device list"
    HOME = "home"
    LIGHTS = "lights"
    MODAL = "modal"  # the Favourites dialog is open over Home
    UNKNOWN = "unknown"  # settings, a dialog we don't know, another app...


def clean(text: str | None) -> str:
    """Strip the "?" that Appium shows for the app's NUL padding."""
    return (text or "").rstrip("?\x00 ").strip()


def _box(bounds: str) -> Box:
    x0, y0, x1, y1 = (int(n) for n in re.findall(r"\d+", bounds))
    return x0, y0, x1, y1


def _nodes(source: str) -> list[ET.Element]:
    return [n for n in ET.fromstring(source.encode()).iter() if n.attrib]


def _descs(nodes: list[ET.Element]) -> list[str]:
    return [n.get("content-desc") or "" for n in nodes]


def identify(source: str) -> Screen:
    nodes = _nodes(source)
    descs = _descs(nodes)
    if any(n.get("class") == "android.widget.Button" and n.get("text") == "CLOSE" for n in nodes):
        return Screen.MODAL
    if any(d.startswith("Pool Mode Button") for d in descs):
        return Screen.HOME
    if any(d.startswith("Light Colour Button") for d in descs):
        return Screen.LIGHTS
    if any(d.startswith("Add Chlorinator Button") for d in descs):
        return Screen.DEVICE_LIST
    return Screen.UNKNOWN


def current_package(source: str) -> str | None:
    for n in _nodes(source):
        if n.get("package"):
            return n.get("package")
    return None


def button_boxes(source: str, descs: dict[str, str]) -> dict[str, Box]:
    """Bounds of the buttons in `descs` ({value: content-desc}) that are on screen."""
    by_desc = {n.get("content-desc"): _box(n.get("bounds", "")) for n in _nodes(source) if n.get("content-desc")}
    return {value: by_desc[desc] for value, desc in descs.items() if desc in by_desc}


def _image(png):
    """A decoded RGB image, from PNG bytes or an already decoded image."""
    from PIL import Image  # imported here so the rest of the module works without Pillow

    return png.convert("RGB") if isinstance(png, Image.Image) else Image.open(io.BytesIO(png)).convert("RGB")


def selected(png, boxes: dict[str, Box]) -> str | None:
    """Which of the buttons is drawn as selected, or None if not exactly one."""
    image = _image(png)
    hits = []
    for value, box in boxes.items():
        data = image.crop(box).tobytes()
        pixels = len(data) // 3
        if not pixels:
            continue
        orange = sum(
            1
            for i in range(0, len(data), 3)
            if data[i] > 200 and 120 < data[i + 1] < 200 and data[i + 2] < 90
        )
        if orange / pixels >= ORANGE_MIN_FRACTION:
            hits.append(value)
    return hits[0] if len(hits) == 1 else None


def colour_grid(png, box: Box) -> tuple[int, ...]:
    """Mean colour of each cell of a 3x3 grid over `box`: 27 numbers."""
    from PIL import Image

    image = _image(png).crop(box)
    w, h = image.size
    out: list[int] = []
    for gy in range(3):
        for gx in range(3):
            cell = image.crop((gx * w // 3, gy * h // 3, (gx + 1) * w // 3, (gy + 1) * h // 3))
            out.extend(cell.resize((1, 1), Image.BOX).getpixel((0, 0)))
    return tuple(out)


def read_colour(png, box: Box) -> str | None:
    """Which light colour the Colour button's fill shows, or None if it matches none."""
    grid = colour_grid(png, box)
    best, best_distance = None, COLOUR_TOLERANCE
    for name, reference in _COLOUR_GRIDS.items():
        distance = sum(abs(a - b) for a, b in zip(grid, reference)) / len(grid)
        if distance < best_distance:
            best, best_distance = name, distance
    return best


def swatch_point(source: str, colour: str) -> tuple[int, int] | None:
    """Where to tap to choose `colour` in the open colour menu, or None if it is not listed."""
    for n in _nodes(source):
        if n.get("class") == "android.widget.TextView" and n.get("text") == colour:
            x0, y0, x1, _ = _box(n.get("bounds", ""))
            return (x0 + x1) // 2, y0 - SWATCH_ABOVE_LABEL_PX
    return None


def read_home(source: str, png: bytes) -> dict[str, str]:
    """pump_mode, pool_spa, pump_speed, unit_status, orp and ph from the Home screen.

    A value that can't be read is left out, not guessed.
    """
    state: dict[str, str] = {}
    texts = [clean(n.get("text")) for n in _nodes(source) if n.get("class") == "android.widget.TextView" and n.get("text")]
    for i, text in enumerate(texts):
        if m := _ORP.match(text):
            state["orp"] = m.group(1)
            if i and texts[i - 1] not in _NOT_STATUS and not _CLOCK.match(texts[i - 1]):
                state["unit_status"] = texts[i - 1]
        elif m := _PH.match(text):
            state["ph"] = m.group(1)
    if (pump := selected(png, button_boxes(source, PUMP_BUTTONS))) is not None:
        state["pump_mode"] = pump
    if (valve := selected(png, button_boxes(source, VALVE_BUTTONS))) is not None:
        state["pool_spa"] = valve
    # No speed buttons on screen (pump not On) means no speed to report.
    if (speed := selected(png, button_boxes(source, SPEED_BUTTONS))) is not None:
        state["pump_speed"] = speed
    return state


def read_lights(source: str, png: bytes) -> dict[str, str]:
    """light_mode and light_colour from the Lights screen."""
    state: dict[str, str] = {}
    image = _image(png)  # decode once for both reads below
    if (light := selected(image, button_boxes(source, LIGHT_BUTTONS))) is not None:
        state["light_mode"] = light
    if (box := button_boxes(source, {"colour": COLOUR_BUTTON}).get("colour")) is not None:
        if (colour := read_colour(image, box)) is not None:
            state["light_colour"] = colour
    return state
