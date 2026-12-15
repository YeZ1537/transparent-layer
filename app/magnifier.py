"""Magnifier configuration, odd-number helpers and the settings dialog."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QIntValidator, QPainter, QPolygon
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .theme import (
    GREY,
    POPUP_BG,
    POPUP_BORDER,
    default_font,
    mono_font,
)

# ---------------------------------------------------------------------------
# User-facing limits.  Both values must be odd, and the lens side must be an
# odd multiple of the zoom, so the usable range is zoom 1-29 and an odd lens
# side from 1 to 299.  Change these four numbers if the limits should move.
# ---------------------------------------------------------------------------
MAGNIFIER_ZOOM_MIN = 0
MAGNIFIER_ZOOM_MAX = 30
MAGNIFIER_LENS_MIN = 0
MAGNIFIER_LENS_MAX = 300

MAGNIFIER_ZOOM_DEFAULT = 11
MAGNIFIER_LENS_DEFAULT = 121


def _odd_between(low: int, high: int, value: int) -> int:
    """Clamp ``value`` to the nearest odd number inside ``[low, high]``."""
    value = int(value)
    low = max(1, int(low))
    if low % 2 == 0:
        low += 1
    high = int(high)
    if high % 2 == 0:
        high -= 1
    if high < low:
        return low
    value = max(low, min(high, value))
    if value % 2 == 1:
        return value
    lower, upper = value - 1, value + 1
    if lower < low:
        return upper
    if upper > high:
        return lower
    # Equal distance: prefer the larger odd value (round half up).
    return upper


def clamp_zoom(value: int) -> int:
    """Return the nearest valid odd zoom inside the configured limits."""
    return _odd_between(MAGNIFIER_ZOOM_MIN, MAGNIFIER_ZOOM_MAX, value)


def _odd_multiple_bounds(zoom: int) -> tuple[int, int]:
    """Allowed odd multipliers for ``lens = zoom * multiplier``."""
    zoom = max(1, int(zoom))
    low = max(1, math.ceil(MAGNIFIER_LENS_MIN / zoom))
    if low % 2 == 0:
        low += 1
    high = math.floor(MAGNIFIER_LENS_MAX / zoom)
    if high % 2 == 0:
        high -= 1
    if high < low:
        high = low
    return low, high


def normalize_lens(value: int, zoom: int) -> int:
    """Snap a lens side to the nearest odd multiple of ``zoom``."""
    zoom = clamp_zoom(zoom)
    low, high = _odd_multiple_bounds(zoom)
    value = max(MAGNIFIER_LENS_MIN, min(MAGNIFIER_LENS_MAX, int(value)))
    ratio = value / zoom
    lower = math.floor(ratio)
    if lower % 2 == 0:
        lower -= 1
    candidates = [k for k in (lower, lower + 2) if low <= k <= high]
    if not candidates:
        k = low if ratio < low else high
        return zoom * k
    # Nearest side length; on a tie prefer the larger one.
    k = min(candidates, key=lambda item: (abs(zoom * item - value), -item))
    return zoom * k


@dataclass(frozen=True)
class MagnifierSettings:
    zoom: int = MAGNIFIER_ZOOM_DEFAULT
    lens: int = MAGNIFIER_LENS_DEFAULT

    @property
    def blocks(self) -> int:
        """Number of source pixels shown across the lens (always odd)."""
        return self.lens // self.zoom

    def normalized(self) -> "MagnifierSettings":
        zoom = clamp_zoom(self.zoom)
        return MagnifierSettings(zoom, normalize_lens(self.lens, zoom))

    def with_zoom(self, value: int) -> "MagnifierSettings":
        zoom = clamp_zoom(value)
        return MagnifierSettings(zoom, normalize_lens(self.lens, zoom))

    def step_zoom(self, direction: int) -> "MagnifierSettings":
        return self.with_zoom(self.zoom + (2 if direction > 0 else -2))

    def step_lens(self, direction: int) -> "MagnifierSettings":
        zoom = clamp_zoom(self.zoom)
        lens = normalize_lens(self.lens, zoom)
        low, high = _odd_multiple_bounds(zoom)
        multiplier = lens // zoom
        multiplier = max(
            low, min(high, multiplier + (2 if direction > 0 else -2))
        )
        return MagnifierSettings(zoom, zoom * multiplier)

    def to_dict(self) -> dict:
        return {"zoom": self.zoom, "lens": self.lens}

    @classmethod
    def from_dict(cls, raw) -> "MagnifierSettings":
        if not isinstance(raw, dict):
            return cls()
        try:
            zoom = int(raw.get("zoom", MAGNIFIER_ZOOM_DEFAULT))
            lens = int(raw.get("lens", MAGNIFIER_LENS_DEFAULT))
        except (TypeError, ValueError):
            return cls()
        return cls(zoom, lens).normalized()


class _ArrowButton(QPushButton):
    """A tiny triangle button; drawn instead of using a text glyph."""

    def __init__(self, up: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._up = up
        self.setFixedSize(16, 11)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("background: transparent; border: none;")

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        if self.isDown():
            color = "#004B4B"
        elif self.underMouse():
            color = "#008B8B"
        else:
            color = "#4D4D4D"
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        width, height = self.width(), self.height()
        center = width // 2
        if self._up:
            points = [
                QPoint(center, 2),
                QPoint(center - 4, 8),
                QPoint(center + 4, 8),
            ]
        else:
            points = [
                QPoint(center, height - 3),
                QPoint(center - 4, height - 9),
                QPoint(center + 4, height - 9),
            ]
        painter.drawPolygon(QPolygon(points))
        painter.end()


class SpinField(QFrame):
    """A numeric field with small up/down triangles on its right edge."""

    value_committed = Signal(int)
    step_up = Signal()
    step_down = Signal()

    def __init__(
        self,
        value: int,
        *,
        maximum: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SpinField")
        self.setFixedSize(72, 26)
        self.setStyleSheet(
            """
            QFrame#SpinField {
                background-color: #FFFFFF;
                border: 2px solid #7F7F7F;
                border-radius: 4px;
            }
            QFrame#SpinField QLineEdit {
                background: transparent;
                border: none;
                padding: 0px;
                color: #000000;
            }
            """
        )
        self._value = int(value)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.setSpacing(0)

        self.edit = QLineEdit(self)
        self.edit.setFixedHeight(22)
        self.edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.edit.setFont(mono_font(16))
        self.edit.setMaxLength(3)
        self.edit.setValidator(
            QIntValidator(MAGNIFIER_ZOOM_MIN, maximum, self)
        )
        layout.addWidget(self.edit, 1)

        arrows = QVBoxLayout()
        arrows.setContentsMargins(0, 0, 0, 0)
        arrows.setSpacing(0)
        self.up_button = _ArrowButton(True, self)
        self.down_button = _ArrowButton(False, self)
        arrows.addWidget(self.up_button)
        arrows.addWidget(self.down_button)
        layout.addLayout(arrows)

        self.set_value(value)
        self.edit.editingFinished.connect(self.commit)
        self.up_button.clicked.connect(self._clicked_up)
        self.down_button.clicked.connect(self._clicked_down)

    def set_value(self, value: int) -> None:
        self._value = int(value)
        text = str(self._value)
        if self.edit.text() != text:
            self.edit.setText(text)

    def value(self) -> int:
        return self._value

    def commit(self) -> None:
        text = self.edit.text().strip()
        try:
            value = int(text)
        except ValueError:
            self.set_value(self._value)
            return
        self.value_committed.emit(value)

    def _clicked_up(self) -> None:
        self.commit()
        self.step_up.emit()

    def _clicked_down(self) -> None:
        self.commit()
        self.step_down.emit()


class MagnifierSettingsDialog(QDialog):
    def __init__(
        self,
        settings: MagnifierSettings,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint,
        )
        self._settings = settings.normalized()
        self.setObjectName("MagnifierSettings")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("放大镜设置")
        self.setStyleSheet(
            f"""
            QDialog#MagnifierSettings {{
                background-color: {POPUP_BG};
                border: 1px solid {POPUP_BORDER};
            }}
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(10)

        title = QLabel("放大镜设置", self)
        title.setFont(default_font(18, bold=True))
        title.setStyleSheet("color: #141414; background: transparent;")
        outer.addWidget(title)

        self.zoom_field = SpinField(
            self._settings.zoom,
            maximum=MAGNIFIER_ZOOM_MAX,
            parent=self,
        )
        self.lens_field = SpinField(
            self._settings.lens,
            maximum=MAGNIFIER_LENS_MAX,
            parent=self,
        )
        outer.addLayout(self._row("放大倍率", self.zoom_field))
        outer.addLayout(self._row("镜头边长", self.lens_field))

        hint = QLabel("边长为倍率的奇数倍", self)
        hint.setFont(default_font(16))
        hint.setStyleSheet(f"color: {GREY}; background: transparent;")
        outer.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self.cancel_button = QPushButton("取消", self)
        self.cancel_button.setFixedSize(56, 26)
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.setFont(default_font(16))
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.setStyleSheet(
            """
            QPushButton {
                background-color: #FFFFFF;
                color: #303030;
                border: 2px solid #7F7F7F;
                border-radius: 4px;
            }
            QPushButton:hover { border-color: #505050; }
            QPushButton:pressed { background-color: #EDEDED; }
            """
        )
        self.confirm_button = QPushButton("确定", self)
        self.confirm_button.setFixedSize(56, 26)
        self.confirm_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.confirm_button.setFont(default_font(16))
        self.confirm_button.setAutoDefault(False)
        self.confirm_button.setStyleSheet(
            """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                            stop:0 #00AAAA, stop:1 #008181);
                color: #FFFFFF;
                border: 2px solid #007878;
                border-radius: 4px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                            stop:0 #11BABA, stop:1 #009090);
            }
            QPushButton:pressed { background: #007070; }
            """
        )
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.confirm_button)
        outer.addLayout(buttons)

        self.setFixedWidth(224)
        self.adjustSize()

        self.zoom_field.value_committed.connect(self._zoom_typed)
        self.lens_field.value_committed.connect(self._lens_typed)
        self.zoom_field.step_up.connect(lambda: self._step_zoom(1))
        self.zoom_field.step_down.connect(lambda: self._step_zoom(-1))
        self.lens_field.step_up.connect(lambda: self._step_lens(1))
        self.lens_field.step_down.connect(lambda: self._step_lens(-1))
        self.cancel_button.clicked.connect(self.reject)
        self.confirm_button.clicked.connect(self.accept)

    def _row(self, text: str, field: SpinField) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        label = QLabel(text, self)
        label.setFont(default_font(16))
        label.setStyleSheet(f"color: {GREY}; background: transparent;")
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(field)
        return row

    def _apply(self, settings: MagnifierSettings) -> None:
        self._settings = settings.normalized()
        self.zoom_field.set_value(self._settings.zoom)
        self.lens_field.set_value(self._settings.lens)

    def _zoom_typed(self, value: int) -> None:
        self._apply(self._settings.with_zoom(value))

    def _lens_typed(self, value: int) -> None:
        self._apply(
            MagnifierSettings(
                self._settings.zoom,
                normalize_lens(value, self._settings.zoom),
            )
        )

    def _step_zoom(self, direction: int) -> None:
        self._apply(self._settings.step_zoom(direction))

    def _step_lens(self, direction: int) -> None:
        self._apply(self._settings.step_lens(direction))

    def settings(self) -> MagnifierSettings:
        return self._settings

    def accept(self) -> None:
        self.zoom_field.commit()
        self.lens_field.commit()
        super().accept()
