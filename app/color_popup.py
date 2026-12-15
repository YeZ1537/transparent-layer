"""The frameless HSL colour picker used by the colour chips."""

from __future__ import annotations

import colorsys

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QIntValidator,
    QPainter,
    QPen,
    QPolygon,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .colors import (
    HSL,
    RGB,
    hsl255_to_rgb,
    parse_hex,
    rgb_to_hsl255,
)
from .hex_style import HexStyle
from .magnifier import MagnifierSettings
from .theme import (
    EYEDROPPER_PATH,
    GREY,
    POPUP_BG,
    POPUP_BORDER,
    default_font,
    mono_font,
)
from .widgets import MixedLabel, ScreenPicker, tinted_icon


def _hsl_rgb_int(hue_deg: float, saturation: float, lightness: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb(
        (hue_deg % 360.0) / 360.0,
        max(0.0, min(1.0, lightness)),
        max(0.0, min(1.0, saturation)),
    )
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


class HueSaturationField(QWidget):
    """Hue horizontally, saturation vertically, at a fixed 50% lightness.

    The gradient is inset by ``PAD`` pixels so the crosshair centre can sit on
    the very edge of the colour area while its arms still have room to spill
    outside it.  Only the centre is kept inside the gradient.
    """

    hs_changed = Signal(float, float)
    PAD = 6
    ARM = 6

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(147, 106)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._hue = 0.0
        self._saturation = 1.0
        self._cache: QImage | None = None
        self._cache_key: tuple[int, int, float] | None = None

    def _gradient_size(self) -> tuple[int, int]:
        return self.width() - 2 * self.PAD, self.height() - 2 * self.PAD

    def set_hs(self, hue_deg: float, saturation: float) -> None:
        self._hue = max(0.0, min(360.0, float(hue_deg)))
        self._saturation = max(0.0, min(1.0, float(saturation)))
        self.update()

    def _ensure_cache(self) -> QImage:
        dpr = self.devicePixelRatioF() or 1.0
        gradient_width, gradient_height = self._gradient_size()
        key = (gradient_width, gradient_height, dpr)
        if self._cache is not None and self._cache_key == key:
            return self._cache

        width = max(1, int(round(gradient_width * dpr)))
        height = max(1, int(round(gradient_height * dpr)))
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(dpr)
        for y in range(height):
            saturation = 1.0 - y / max(1, height - 1)
            for x in range(width):
                hue = x / max(1, width - 1) * 360.0
                r, g, b = _hsl_rgb_int(hue, saturation, 0.5)
                image.setPixel(x, y, (255 << 24) | (r << 16) | (g << 8) | b)
        self._cache = image
        self._cache_key = key
        return image

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient_width, gradient_height = self._gradient_size()
        painter.drawImage(QPoint(self.PAD, self.PAD), self._ensure_cache())

        # Only the centre is clamped to the gradient: the arms are free to
        # extend past the colour area, exactly as in a real colour picker.
        centre_x = self.PAD + self._hue / 360.0 * (gradient_width - 1)
        centre_y = self.PAD + (1.0 - self._saturation) * (gradient_height - 1)
        centre_x = int(
            round(min(max(centre_x, self.PAD), self.PAD + gradient_width - 1))
        )
        centre_y = int(
            round(min(max(centre_y, self.PAD), self.PAD + gradient_height - 1))
        )
        centre = QPoint(centre_x, centre_y)
        arm = self.ARM

        shadow_pen = QPen(QColor(0, 0, 0, 165), 3.5)
        shadow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(shadow_pen)
        painter.drawLine(centre + QPoint(-arm + 1, 1), centre + QPoint(arm + 1, 1))
        painter.drawLine(centre + QPoint(1, -arm + 1), centre + QPoint(1, arm + 1))

        white_pen = QPen(QColor("#FFFFFF"), 2.0)
        white_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(white_pen)
        painter.drawLine(centre + QPoint(-arm, 0), centre + QPoint(arm, 0))
        painter.drawLine(centre + QPoint(0, -arm), centre + QPoint(0, arm))
        painter.end()

    def _update_from_pos(self, x: float, y: float) -> None:
        gradient_width, gradient_height = self._gradient_size()
        fraction_x = (x - self.PAD) / max(1, gradient_width - 1)
        fraction_y = (y - self.PAD) / max(1, gradient_height - 1)
        hue = max(0.0, min(1.0, fraction_x)) * 360.0
        saturation = 1.0 - max(0.0, min(1.0, fraction_y))
        self.set_hs(hue, saturation)
        self.hs_changed.emit(hue, saturation)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            pos = event.position()
            self._update_from_pos(pos.x(), pos.y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & Qt.MouseButton.LeftButton:
            pos = event.position()
            self._update_from_pos(pos.x(), pos.y())
            event.accept()
            return
        super().mouseMoveEvent(event)


class LightnessSlider(QWidget):
    """A white-to-hue-to-black vertical lightness strip.

    The strip is inset by ``PAD`` pixels vertically and the triangle marker
    may hang over its top and bottom edge; only the marker's centre line is
    tied to the lightness value.
    """

    lightness_changed = Signal(float)
    PAD = 6
    STRIP_X = 4
    STRIP_WIDTH = 9
    HALF_HEIGHT = 4

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(18, 106)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hue = 0.0
        self._saturation = 1.0
        self._lightness = 0.5
        self._cache: QImage | None = None
        self._cache_key: tuple[float, float, float] | None = None

    def _strip_height(self) -> int:
        return self.height() - 2 * self.PAD

    def set_hsl(self, hue_deg: float, saturation: float, lightness: float) -> None:
        self._hue = hue_deg
        self._saturation = max(0.0, min(1.0, saturation))
        self._lightness = max(0.0, min(1.0, lightness))
        key = (
            round(self._hue, 3),
            round(self._saturation, 5),
            round(self.devicePixelRatioF(), 3),
        )
        if key != self._cache_key:
            self._cache = None
            self._cache_key = key
        self.update()

    def _ensure_cache(self) -> QImage:
        dpr = self.devicePixelRatioF() or 1.0
        strip_height = self._strip_height()
        width = max(1, int(round(self.STRIP_WIDTH * dpr)))
        height = max(1, int(round(strip_height * dpr)))
        key = (round(self._hue, 3), round(self._saturation, 5), round(dpr, 3))
        if self._cache is not None and self._cache_key == key:
            return self._cache
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(dpr)
        for y in range(height):
            lightness = 1.0 - y / max(1, height - 1)
            r, g, b = _hsl_rgb_int(self._hue, self._saturation, lightness)
            color = (255 << 24) | (r << 16) | (g << 8) | b
            for x in range(width):
                image.setPixel(x, y, color)
        self._cache = image
        self._cache_key = key
        return image

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawImage(
            QPoint(self.STRIP_X, self.PAD), self._ensure_cache()
        )

        strip_height = self._strip_height()
        marker_y = self.PAD + (1.0 - self._lightness) * (strip_height - 1)
        marker_y = int(
            round(min(max(marker_y, self.PAD), self.PAD + strip_height - 1))
        )
        apex_x = self.STRIP_X + self.STRIP_WIDTH
        base_x = self.width() - 1
        half = self.HALF_HEIGHT
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(POPUP_BORDER))
        painter.drawPolygon(
            QPolygon(
                [
                    QPoint(apex_x, marker_y),
                    QPoint(base_x, marker_y - half),
                    QPoint(base_x, marker_y + half),
                ]
            )
        )
        painter.end()

    def _update_from_pos(self, y: float) -> None:
        strip_height = self._strip_height()
        fraction = (y - self.PAD) / max(1, strip_height - 1)
        lightness = 1.0 - max(0.0, min(1.0, fraction))
        self.set_hsl(self._hue, self._saturation, lightness)
        self.lightness_changed.emit(lightness)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._update_from_pos(event.position().y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._update_from_pos(event.position().y())
            event.accept()
            return
        super().mouseMoveEvent(event)


class _NumberEdit(QLineEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(44, 26)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(mono_font(16))
        self.setMaxLength(3)
        self.setValidator(QIntValidator(0, 255, self))
        self.setStyleSheet(
            """
            QLineEdit {
                background-color: #FFFFFF;
                color: #000000;
                border: 2px solid #7F7F7F;
                border-radius: 4px;
                padding: 0px;
            }
            QLineEdit:focus {
                border-color: #008B8B;
            }
            """
        )


class ColorPopup(QDialog):
    color_selected = Signal(QColor)

    WIDTH = 216
    HEIGHT = 288

    def __init__(
        self,
        anchor: QWidget,
        initial_color: str,
        parent: QWidget | None = None,
        *,
        magnifier_settings: MagnifierSettings | None = None,
        hex_style: HexStyle | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._anchor = anchor
        self._magnifier_settings = (
            magnifier_settings or MagnifierSettings()
        ).normalized()
        self._hex_style = hex_style or HexStyle.UPPER_HASH
        parsed = parse_hex(initial_color) or (0, 0, 0)
        # HSL is the source of truth: RGB / hex are derived from it so that
        # hue and saturation survive greys and pure black / white.
        self._rgb: RGB = parsed
        self._hsl: HSL = rgb_to_hsl255(parsed)
        self._mode = "hsl"
        self._picking = False
        self._picker: ScreenPicker | None = None
        self._app = QApplication.instance()
        self._detached = False

        self.setObjectName("ColorPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("选择颜色")
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setStyleSheet(
            f"""
            QDialog#ColorPopup {{
                background-color: {POPUP_BG};
                border: 1px solid {POPUP_BORDER};
            }}
            """
        )
        self._build_ui()
        self._refresh_views()
        self.place_near(anchor)
        if self._app is not None:
            self._app.installEventFilter(self)
        self.finished.connect(self._on_finished)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(0)

        picker_row = QHBoxLayout()
        picker_row.setContentsMargins(0, 0, 0, 0)
        picker_row.setSpacing(0)
        self.field = HueSaturationField()
        self.slider = LightnessSlider()
        picker_row.addWidget(self.field)
        picker_row.addSpacing(14)
        picker_row.addWidget(self.slider)
        picker_row.addStretch(1)
        outer.addLayout(picker_row)

        outer.addSpacing(14)

        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(0)
        self.rgb_tab = QPushButton("RGB")
        self.hsl_tab = QPushButton("HSL")
        for button in (self.rgb_tab, self.hsl_tab):
            button.setFixedSize(51, 22)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFont(mono_font(16))
            button.setAutoDefault(False)
            button.setFlat(True)
            tab_row.addWidget(button)
        tab_row.addStretch(1)

        self.eyedropper_button = QPushButton()
        self.eyedropper_button.setFixedSize(18, 18)
        self.eyedropper_button.setIcon(
            tinted_icon(EYEDROPPER_PATH, "#FFFFFF", 48)
        )
        self.eyedropper_button.setIconSize(QSize(12, 12))
        self.eyedropper_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.eyedropper_button.setToolTip("从屏幕取色")
        self.eyedropper_button.setAutoDefault(False)
        self.eyedropper_button.setStyleSheet(
            """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                            stop:0 #12B5B5, stop:1 #008C8C);
                border: 2px solid #F0FFFF;
                border-radius: 4px;
                padding: 0px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                            stop:0 #1FC7C7, stop:1 #009B9B);
            }
            """
        )
        tab_row.addWidget(
            self.eyedropper_button, 0, Qt.AlignmentFlag.AlignVCenter
        )
        outer.addLayout(tab_row)

        # The selected tab and the parameter panel must form one continuous
        # white surface, exactly as in the supplied mock-up.
        self.panel = QFrame()
        self.panel.setObjectName("ParamPanel")
        self.panel.setFixedHeight(64)
        self.panel.setStyleSheet(
            "QFrame#ParamPanel { background-color: #FFFFFF; border: none; }"
        )
        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(0)

        self.stack = QStackedWidget(self.panel)
        self.stack.setStyleSheet("background: transparent;")
        self.stack.addWidget(self._build_parameter_page("rgb"))
        self.stack.addWidget(self._build_parameter_page("hsl"))
        panel_layout.addWidget(self.stack)
        outer.addWidget(self.panel)

        outer.addSpacing(6)
        hex_label = MixedLabel(
            "十六进制码(H)", pixel_size=16, color=GREY, mono_size=16
        )
        hex_label.setFixedHeight(20)
        hex_label.setContentsMargins(8, 0, 0, 0)
        outer.addWidget(hex_label, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addSpacing(2)

        hex_row = QHBoxLayout()
        hex_row.setContentsMargins(0, 0, 0, 0)
        hex_row.setSpacing(8)
        self.hex_edit = QLineEdit()
        self.hex_edit.setFixedHeight(26)
        self.hex_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hex_edit.setFont(mono_font(16))
        self.hex_edit.setMaxLength(7)
        self.hex_edit.setStyleSheet(
            """
            QLineEdit {
                background-color: #FFFFFF;
                color: #000000;
                border: 2px solid #7F7F7F;
                border-radius: 4px;
                padding: 0px;
            }
            QLineEdit:focus {
                border-color: #008B8B;
            }
            """
        )
        self.confirm_button = QPushButton("确定")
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
            QPushButton:pressed {
                background: #007070;
            }
            """
        )
        hex_row.addWidget(self.hex_edit, 1)
        hex_row.addWidget(self.confirm_button, 0)
        outer.addLayout(hex_row)
        outer.addStretch(1)

        self.rgb_tab.clicked.connect(lambda: self._set_mode("rgb"))
        self.hsl_tab.clicked.connect(lambda: self._set_mode("hsl"))
        self.eyedropper_button.clicked.connect(self._start_picker)
        self.confirm_button.clicked.connect(self.accept)
        self.field.hs_changed.connect(self._on_field_changed)
        self.slider.lightness_changed.connect(self._on_lightness_changed)

        for editor, index in zip(self._rgb_edits, range(3)):
            editor.textEdited.connect(
                lambda text, i=index: self._on_components_edited("rgb", i, text)
            )
            editor.editingFinished.connect(self._refresh_views)
        for editor, index in zip(self._hsl_edits, range(3)):
            editor.textEdited.connect(
                lambda text, i=index: self._on_components_edited("hsl", i, text)
            )
            editor.editingFinished.connect(self._refresh_views)
        self.hex_edit.textEdited.connect(self._on_hex_edited)
        self.hex_edit.editingFinished.connect(self._refresh_views)

        self._set_mode(self._mode)

    def _build_parameter_page(self, mode: str) -> QWidget:
        page = QWidget()
        page.setStyleSheet("background: transparent;")
        grid = QGridLayout(page)
        grid.setContentsMargins(6, 7, 6, 7)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(3)

        if mode == "rgb":
            texts = ("红色(R)", "绿色(G)", "蓝色(B)")
        else:
            texts = ("色值(U)", "饱和(S)", "亮度(L)")

        editors: list[QLineEdit] = []
        for column, text in enumerate(texts):
            label = MixedLabel(text, pixel_size=16, color=GREY, mono_size=16)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setFixedHeight(20)
            editor = _NumberEdit()
            grid.addWidget(label, 0, column)
            grid.addWidget(
                editor, 1, column, Qt.AlignmentFlag.AlignHCenter
            )
            editors.append(editor)

        grid.setRowStretch(0, 0)
        grid.setRowStretch(1, 0)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        if mode == "rgb":
            self._rgb_edits = editors
        else:
            self._hsl_edits = editors
        return page

    # ------------------------------------------------------------ behaviour
    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self.stack.setCurrentIndex(0 if mode == "rgb" else 1)
        for button, selected in (
            (self.rgb_tab, mode == "rgb"),
            (self.hsl_tab, mode == "hsl"),
        ):
            button.setObjectName("TabSelected" if selected else "TabUnselected")
            button.setStyleSheet(
                """
                QPushButton#TabSelected {
                    background-color: #FFFFFF;
                    color: #141414;
                    border: none;
                    border-top-left-radius: 4px;
                    border-top-right-radius: 4px;
                    padding: 0px;
                }
                QPushButton#TabUnselected {
                    background-color: #2DC1C1;
                    color: #FFFFFF;
                    border: none;
                    border-top-left-radius: 4px;
                    border-top-right-radius: 4px;
                    padding: 0px;
                }
                """
            )
            button.style().unpolish(button)
            button.style().polish(button)

    def set_hex_style(self, style: HexStyle) -> None:
        self._hex_style = style
        self._refresh_views()

    def _refresh_views(self) -> None:
        hue_deg = self._hsl[0] / 255.0 * 360.0
        saturation = self._hsl[1] / 255.0
        lightness = self._hsl[2] / 255.0

        self.field.set_hs(hue_deg, saturation)
        self.slider.set_hsl(hue_deg, saturation, lightness)

        for editor, value in zip(self._rgb_edits, self._rgb):
            text = str(value)
            if editor.text() != text:
                editor.setText(text)
        for editor, value in zip(self._hsl_edits, self._hsl):
            text = str(value)
            if editor.text() != text:
                editor.setText(text)
        hex_text = self._hex_style.format(self._rgb)
        if self.hex_edit.text() != hex_text:
            self.hex_edit.setText(hex_text)

    def _on_components_edited(self, mode: str, index: int, text: str) -> None:
        editors = self._rgb_edits if mode == "rgb" else self._hsl_edits
        raw = [editor.text().strip() for editor in editors]
        if any(not value for value in raw):
            return
        try:
            values = tuple(max(0, min(255, int(value))) for value in raw)
        except ValueError:
            return
        if mode == "rgb":
            self._rgb = values  # type: ignore[assignment]
            self._hsl = rgb_to_hsl255(self._rgb)
        else:
            self._hsl = values  # type: ignore[assignment]
            self._rgb = hsl255_to_rgb(self._hsl)
        self._refresh_views()
        # Restore the user's in-progress text so the cursor does not jump.
        editors[index].setText(text)

    def _on_hex_edited(self, text: str) -> None:
        parsed = parse_hex(text)
        if parsed is None:
            return
        self._rgb = parsed
        self._hsl = rgb_to_hsl255(parsed)
        self._refresh_views()
        self.hex_edit.setText(text)

    def _on_field_changed(self, hue_deg: float, saturation: float) -> None:
        hue = int(round(hue_deg / 360.0 * 255.0)) % 256
        self._hsl = (hue, int(round(saturation * 255.0)), self._hsl[2])
        self._rgb = hsl255_to_rgb(self._hsl)
        self._refresh_views()

    def _on_lightness_changed(self, lightness: float) -> None:
        self._hsl = (
            self._hsl[0],
            self._hsl[1],
            int(round(lightness * 255.0)),
        )
        self._rgb = hsl255_to_rgb(self._hsl)
        self._refresh_views()

    def _start_picker(self) -> None:
        if self._picking:
            return
        self._picking = True
        self._picker = ScreenPicker(
            zoom=self._magnifier_settings.zoom,
            blocks=self._magnifier_settings.blocks,
        )
        self._picker.picked.connect(self._picked_from_screen)
        self._picker.canceled.connect(self._picker_canceled)
        self._picker.start()

    def _picked_from_screen(self, color: QColor) -> None:
        self._picking = False
        self._picker = None
        self._rgb = (color.red(), color.green(), color.blue())
        self._hsl = rgb_to_hsl255(self._rgb)
        self._refresh_views()
        self.raise_()
        self.activateWindow()

    def _picker_canceled(self) -> None:
        self._picking = False
        self._picker = None
        self.raise_()
        self.activateWindow()

    def accept(self) -> None:
        self.color_selected.emit(QColor(*self._rgb))
        super().accept()

    def place_near(self, anchor: QWidget) -> None:
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        anchor_rect = QRect(top_left, anchor.size())
        screen = QGuiApplication.screenAt(anchor_rect.center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        width, height = self.width(), self.height()

        x = min(max(anchor_rect.left(), area.left()), area.right() - width + 1)
        y = anchor_rect.bottom() + 1
        if y + height - 1 <= area.bottom():
            self.move(x, y)
            return

        above_y = anchor_rect.top() - height
        if above_y >= area.top():
            self.move(x, above_y)
            return

        right_x = anchor_rect.right() + 1
        right_y = min(
            max(anchor_rect.top(), area.top()), area.bottom() - height + 1
        )
        if right_x + width - 1 <= area.right():
            self.move(right_x, right_y)
            return

        left_x = anchor_rect.left() - width
        if left_x >= area.left():
            self.move(left_x, right_y)
            return

        # No fully adjacent position fits; keep it on screen.
        self.move(
            min(max(x, area.left()), area.right() - width + 1),
            min(max(y, area.top()), area.bottom() - height + 1),
        )

    # --------------------------------------------------------------- events
    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if self.isVisible():
            event_type = event.type()
            if (
                event_type == QEvent.Type.MouseButtonPress
                and not self._picking
            ):
                global_pos = event.globalPosition().toPoint()
                target = QApplication.widgetAt(global_pos)
                if target is None or not (
                    target is self or self.isAncestorOf(target)
                ):
                    self.close()
            elif (
                event_type == QEvent.Type.ApplicationDeactivate
                and not self._picking
            ):
                QTimer.singleShot(0, self.close)
            elif (
                event_type == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape
                and not self._picking
            ):
                self.close()
                return True
        return super().eventFilter(watched, event)

    def _detach_helpers(self) -> None:
        if self._detached:
            return
        self._detached = True
        if self._app is not None:
            self._app.removeEventFilter(self)
        if self._picker is not None:
            picker = self._picker
            self._picker = None
            try:
                picker.close()
            except RuntimeError:
                pass

    def _on_finished(self, _result: int) -> None:
        self._detach_helpers()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._detach_helpers()
        super().closeEvent(event)
