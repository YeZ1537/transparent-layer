"""Display styles for hexadecimal colour codes."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

from .colors import RGB, rgb_to_hex
from .theme import ASSETS_DIR


class HexStyle(Enum):
    UPPER_HASH = "upper_hash"
    LOWER_HASH = "lower_hash"
    UPPER_PLAIN = "upper_plain"
    LOWER_PLAIN = "lower_plain"

    @property
    def with_hash(self) -> bool:
        return self in (HexStyle.UPPER_HASH, HexStyle.LOWER_HASH)

    @property
    def uppercase(self) -> bool:
        return self in (HexStyle.UPPER_HASH, HexStyle.UPPER_PLAIN)

    @property
    def label(self) -> str:
        return {
            HexStyle.UPPER_HASH: "大写带井号",
            HexStyle.LOWER_HASH: "小写带井号",
            HexStyle.UPPER_PLAIN: "大写无井号",
            HexStyle.LOWER_PLAIN: "小写无井号",
        }[self]

    @property
    def empty_text(self) -> str:
        return "#------" if self.with_hash else "------"

    @property
    def next(self) -> "HexStyle":
        return _ORDER[(_ORDER.index(self) + 1) % len(_ORDER)]

    @property
    def icon_path(self) -> Path:
        return ASSETS_DIR / _ICONS[self]

    def format(self, rgb: RGB) -> str:
        body = rgb_to_hex(rgb)[1:]
        if not self.uppercase:
            body = body.lower()
        return f"#{body}" if self.with_hash else body

    @classmethod
    def from_value(cls, value) -> "HexStyle":
        if isinstance(value, str):
            try:
                return cls(value)
            except ValueError:
                pass
        return cls.UPPER_HASH


_ORDER = (
    HexStyle.UPPER_HASH,
    HexStyle.LOWER_HASH,
    HexStyle.UPPER_PLAIN,
    HexStyle.LOWER_PLAIN,
)

_ICONS = {
    HexStyle.UPPER_HASH: "转换_大写带井号.png",
    HexStyle.LOWER_HASH: "转换_小写带井号.png",
    HexStyle.UPPER_PLAIN: "转换_大写无井号.png",
    HexStyle.LOWER_PLAIN: "转换_小写无井号.png",
}
