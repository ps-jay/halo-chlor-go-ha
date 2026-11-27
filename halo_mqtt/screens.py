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


def selected(png: bytes, boxes: dict[str, Box]) -> str | None:
    """Which of the buttons is drawn as selected, or None if not exactly one."""
    from PIL import Image  # imported here so the rest of the module works without Pillow

    image = Image.open(io.BytesIO(png)).convert("RGB")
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
    """light_mode from the Lights screen."""
    state: dict[str, str] = {}
    if (light := selected(png, button_boxes(source, LIGHT_BUTTONS))) is not None:
        state["light_mode"] = light
    return state
