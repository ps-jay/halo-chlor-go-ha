"""Shared test helpers: the captured screens, and screenshots drawn from them."""

import io
import pathlib

from PIL import Image, ImageDraw

from halo_mqtt import screens

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


def source(name: str) -> str:
    return (FIXTURES / f"{name}.xml").read_text(encoding="utf-8")


def screenshot(groups: list[tuple[str, dict[str, str], str | None]]) -> bytes:
    """Draw buttons the way the app does: the selected one dark with an orange
    icon, the others silver (colours measured on real screenshots).

    `groups` is a list of (xml fixture name, {value: content-desc}, selected value).
    """
    image = Image.new("RGB", (1920, 1080), (35, 38, 42))
    draw = ImageDraw.Draw(image)
    for fixture, descs, chosen in groups:
        for value, (x0, y0, x1, y1) in screens.button_boxes(source(fixture), descs).items():
            if value == chosen:
                draw.rectangle((x0, y0, x1, y1), fill=(65, 60, 60))
                cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
                draw.rectangle((cx - 20, cy - 20, cx + 20, cy + 20), fill=(255, 176, 32))
            else:
                draw.rectangle((x0, y0, x1, y1), fill=(170, 170, 170))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def home_png(pump=None, valve=None, speed=None, fixture="home") -> bytes:
    return screenshot([
        (fixture, screens.PUMP_BUTTONS, pump),
        (fixture, screens.VALVE_BUTTONS, valve),
        (fixture, screens.SPEED_BUTTONS, speed),
    ])


def lights_png(light=None, colour=None) -> bytes:
    """The Lights screen: selected light button, and the Colour button filled the
    way the app fills it (cell by cell, from the measured signatures)."""
    image = Image.open(io.BytesIO(screenshot([("lights", screens.LIGHT_BUTTONS, light)])))
    if colour is not None:
        x0, y0, x1, y1 = screens.button_boxes(source("lights"), {"c": screens.COLOUR_BUTTON})["c"]
        w, h = x1 - x0, y1 - y0
        grid = screens._COLOUR_GRIDS[colour]
        for i in range(9):
            gx, gy = i % 3, i // 3
            cell = (x0 + gx * w // 3, y0 + gy * h // 3, x0 + (gx + 1) * w // 3, y0 + (gy + 1) * h // 3)
            image.paste(tuple(grid[i * 3:i * 3 + 3]), cell)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()
