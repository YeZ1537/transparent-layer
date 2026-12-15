"""Shared fonts, colours and small painting helpers."""

from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
FONT_PATH = ASSETS_DIR / "霞鹜文楷等宽GB-Bold.ttf"
EYEDROPPER_PATH = ASSETS_DIR / "取色器.svg"
DELETE_ICON = ASSETS_DIR / "删除.png"
MINIMIZE_ICONS = (
    ASSETS_DIR / "最小化_常态.png",
    ASSETS_DIR / "最小化_悬浮.png",
    ASSETS_DIR / "最小化_点击.png",
)
CLOSE_ICONS = (
    ASSETS_DIR / "关闭_常态.png",
    ASSETS_DIR / "关闭_悬浮.png",
    ASSETS_DIR / "关闭_点击.png",
)
MAGNIFIER_ICONS = (
    ASSETS_DIR / "放大镜_常态.png",
    ASSETS_DIR / "放大镜_悬浮.png",
    ASSETS_DIR / "放大镜_点击.png",
)

DEFAULT_FAMILY = "Microsoft YaHei UI"
MONO_FAMILY = "LXGW WenKai Mono GB"

# Palette taken from the supplied mock-ups.
TEAL = "#006666"
TEAL_BUTTON_TOP = "#00A2A2"
TEAL_BUTTON_BOTTOM = "#007F7F"
POPUP_BG = "#CDF3F2"
POPUP_BORDER = "#172C51"
POPUP_ACCENT = "#2DC1C1"
GREY = "#7F7F7F"
LIGHT_GREY = "#D9D9D9"

TITLE_HEIGHT = 40
BODY_TOP = 10
HEADER_HEIGHT = 35
ROW_HEIGHT = 43
ADD_HEIGHT = 36
FOOTER_HEIGHT = 36
SWATCH_HEIGHT = 36
CONTROL_HEIGHT = 34
DELETE_SIZE = 24
TITLE_BUTTON_SIZE = 24
TITLE_BUTTON_INSET = 1
# Image-only controls are this many pixels wider than the artwork's
# proportional width so the right edge is never clipped at fractional DPI.
IMAGE_BUTTON_WIDTH_PADDING = 6


def load_font() -> str:
    """Register the bundled font and return the family Qt knows it by."""
    global MONO_FAMILY
    if not FONT_PATH.exists():
        return MONO_FAMILY
    font_id = QFontDatabase.addApplicationFont(str(FONT_PATH))
    if font_id >= 0:
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            # Prefer the English family name; Qt exposes both names on Windows.
            preferred = next(
                (name for name in families if name.isascii()), families[0]
            )
            MONO_FAMILY = preferred
    return MONO_FAMILY


def mono_font(pixel_size: int, bold: bool = True) -> QFont:
    font = QFont(MONO_FAMILY)
    font.setPixelSize(pixel_size)
    if bold:
        font.setWeight(QFont.Weight.Bold)
    return font


def default_font(pixel_size: int, bold: bool = False) -> QFont:
    font = QFont(DEFAULT_FAMILY)
    font.setPixelSize(pixel_size)
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    return font


def _font_css(family: str) -> str:
    escaped = family.replace("\\", "\\\\").replace("'", "\\'")
    return f"font-family:'{escaped}'"


def mixed_html(
    text: str,
    *,
    pixel_size: int,
    color: str,
    mono_size: int | None = None,
    mono_color: str | None = None,
    default_weight: int = 400,
    mono_weight: int = 700,
) -> str:
    """Build rich text that uses the default face for Chinese and the bundled
    face for every ASCII run (digits, Latin letters and half-width punctuation).
    """

    runs: list[tuple[bool, str]] = []
    for char in text:
        is_mono = ord(char) < 128
        if runs and runs[-1][0] == is_mono:
            runs[-1] = (is_mono, runs[-1][1] + char)
        else:
            runs.append((is_mono, char))

    mono_px = mono_size if mono_size is not None else pixel_size
    mono_fg = mono_color if mono_color is not None else color

    pieces: list[str] = []
    for is_mono, run in runs:
        safe = html.escape(run).replace(" ", "&nbsp;")
        if is_mono:
            pieces.append(
                f"<span style=\"{_font_css(MONO_FAMILY)}; color:{mono_fg}; "
                f"font-size:{mono_px}px; font-weight:{mono_weight};\">{safe}</span>"
            )
        else:
            pieces.append(
                f"<span style=\"{_font_css(DEFAULT_FAMILY)}; color:{color}; "
                f"font-size:{pixel_size}px; font-weight:{default_weight};\">{safe}</span>"
            )
    return "".join(pieces)
