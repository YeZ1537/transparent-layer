"""Colour conversion helpers.

The picker exposes HSL components on a 0..255 scale, matching the mock-up:
hue 0..255 (maps to 0..360 degrees), saturation 0..255 and lightness 0..255.
"""

from __future__ import annotations

import colorsys
import re
from typing import Iterable

RGB = tuple[int, int, int]
HSL = tuple[int, int, int]

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def clamp(value: float, low: float = 0.0, high: float = 255.0) -> float:
    return max(low, min(high, value))


def clamp_byte(value: float) -> int:
    return int(round(clamp(value)))


def rgb_to_hex(rgb: Iterable[int]) -> str:
    r, g, b = (clamp_byte(v) for v in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def parse_hex(value: str) -> RGB | None:
    value = value.strip()
    match = _HEX_RE.match(value)
    if not match:
        return None
    raw = match.group(1)
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def normalize_hex(value: str) -> str | None:
    rgb = parse_hex(value)
    return rgb_to_hex(rgb) if rgb is not None else None


def rgb_to_hsl255(rgb: RGB) -> HSL:
    r, g, b = rgb
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return (
        int(round(h * 255.0)) % 256,
        int(round(s * 255.0)),
        int(round(l * 255.0)),
    )


def hsl255_to_rgb(hsl: HSL) -> RGB:
    h, s, l = hsl
    h_deg = (h % 256) / 255.0
    r, g, b = colorsys.hls_to_rgb(h_deg, clamp(l, 0, 255) / 255.0, clamp(s, 0, 255) / 255.0)
    return clamp_byte(r * 255), clamp_byte(g * 255), clamp_byte(b * 255)


def is_light(rgb: RGB) -> bool:
    """Whether black or white text should be used on top of *rgb*.

    The requirement's 0..255 brightness is the HSL lightness
    ``(max(r,g,b)+min(r,g,b))/2``.  A value up to 122 gets white text.
    """
    brightness = int(round((max(rgb) + min(rgb)) / 2.0))
    return brightness <= 122


def text_color_for(rgb: RGB) -> str:
    return "#FFFFFF" if is_light(rgb) else "#000000"


def qcolor_to_rgb(color) -> RGB:
    return int(color.red()), int(color.green()), int(color.blue())
