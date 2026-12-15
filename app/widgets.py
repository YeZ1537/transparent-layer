"""Reusable widgets for the main window and the colour pop-up."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QLocale, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QDoubleValidator,
    QGuiApplication,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .colors import (
    RGB,
    parse_hex,
    rgb_to_hex,
    text_color_for,
)
from .hex_style import HexStyle
from .theme import (
    CONTROL_HEIGHT,
    DELETE_ICON,
    DELETE_SIZE,
    GREY,
    IMAGE_BUTTON_WIDTH_PADDING,
    POPUP_BORDER,
    SWATCH_HEIGHT,
    default_font,
    mono_font,
    mixed_html,
)


class MixedLabel(QLabel):
    """A label which switches fonts between Chinese and ASCII runs."""

    def __init__(
        self,
        text: str,
        *,
        pixel_size: int,
        color: str = "#000000",
        mono_size: int | None = None,
        default_weight: int = 400,
        mono_weight: int = 700,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setText(
            mixed_html(
                text,
                pixel_size=pixel_size,
                color=color,
                mono_size=mono_size,
                default_weight=default_weight,
                mono_weight=mono_weight,
            )
        )
        self.setStyleSheet("background: transparent;")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_mixed_text(self, text: str, **kwargs) -> None:
        defaults = dict(pixel_size=22, color="#000000")
        defaults.update(kwargs)
        self.setText(mixed_html(text, **defaults))


class ColorSwatchButton(QPushButton):
    """A thick black-bordered colour chip showing its hexadecimal value."""

    def __init__(
        self,
        color: str = "#000000",
        *,
        width: int = 86,
        height: int = SWATCH_HEIGHT,
        clickable: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._clickable = clickable
        self._hex_style = HexStyle.UPPER_HASH
        self._rgb: RGB | None = None
        self._empty = True
        self.setFixedSize(width, height)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if clickable
            else Qt.CursorShape.ArrowCursor
        )
        self.setFocusPolicy(
            Qt.FocusPolicy.StrongFocus if clickable else Qt.FocusPolicy.NoFocus
        )
        self.setFont(mono_font(16))
        self.setStyleSheet("QPushButton { padding: 0; }")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(0)
        shadow.setOffset(2, 2)
        shadow.setColor(QColor(0, 0, 0, 135))
        self.setGraphicsEffect(shadow)
        self.set_color(color)

    @property
    def rgb(self) -> RGB | None:
        return self._rgb

    @property
    def hex_color(self) -> str | None:
        return rgb_to_hex(self._rgb) if self._rgb is not None else None

    def set_hex_style(self, style: HexStyle) -> None:
        """Change only how the value is written; the colour stays the same."""
        self._hex_style = style
        if self._rgb is None:
            self.setText(style.empty_text)
        else:
            self.setText(style.format(self._rgb))

    def set_color(self, value: str | RGB | None) -> None:
        if value is None:
            self._rgb = None
            self._empty = True
            self.setText(self._hex_style.empty_text)
            fg = GREY
            background = "#FFFFFF"
        else:
            if isinstance(value, str):
                parsed = parse_hex(value)
                if parsed is None:
                    return
                self._rgb = parsed
            else:
                self._rgb = tuple(int(c) for c in value)  # type: ignore[assignment]
            self._empty = False
            self.setText(self._hex_style.format(self._rgb))
            fg = text_color_for(self._rgb)
            background = rgb_to_hex(self._rgb)

        hover_rule = (
            "QPushButton:hover { border-color: #303030; }"
            if self._clickable
            else ""
        )
        self.setStyleSheet(
            f"""
            QPushButton {{
                background-color: {background};
                color: {fg};
                border: 2px solid #000000;
                border-radius: 2px;
                padding: 0px;
            }}
            {hover_rule}
            """
        )

    def clear(self) -> None:
        self.set_color(None)


class ThreeStateIconButton(QPushButton):
    """A square image button with normal, hover and pressed artwork."""

    def __init__(
        self,
        paths,
        *,
        size: int = 20,
        inset: int = 0,
        tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._pixmaps = [QPixmap(str(path)) for path in paths]
        self._inset = max(0, int(inset))
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._hovered = False
        self.pressed.connect(self.update)
        self.released.connect(self.update)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self.isEnabled():
            return
        if self.isDown():
            pixmap = self._pixmaps[2]
        elif self._hovered:
            pixmap = self._pixmaps[1]
        else:
            pixmap = self._pixmaps[0]
        if pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        target = self.rect().adjusted(
            self._inset, self._inset, -self._inset, -self._inset
        )
        painter.drawPixmap(target, pixmap)
        painter.end()


class ImageButton(QPushButton):
    """A borderless image button with a little extra width for its artwork.

    The width is the image's proportional width at the requested height plus
    ``IMAGE_BUTTON_WIDTH_PADDING``.  The image is centred and aspect-fitted,
    so its anti-aliased right edge is never clipped at fractional DPI.
    """

    def __init__(
        self,
        path: str | Path,
        *,
        height: int = CONTROL_HEIGHT,
        extra_width: int = IMAGE_BUTTON_WIDTH_PADDING,
        tooltip: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._pixmap = QPixmap(str(path))
        aspect_width = height
        if not self._pixmap.isNull() and self._pixmap.height() > 0:
            aspect_width = round(
                height * self._pixmap.width() / self._pixmap.height()
            )
        self.setFixedSize(aspect_width + max(0, int(extra_width)), height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFlat(True)
        self.setToolTip(tooltip)
        self.setStyleSheet(
            """
            QPushButton {
                background: transparent;
                border: none;
                padding: 0px;
            }
            """
        )

    def set_image(self, path: str | Path) -> None:
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            self._pixmap = pixmap
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        scaled = self._pixmap.size().scaled(
            self.rect().size(), Qt.AspectRatioMode.KeepAspectRatio
        )
        target = QRect(
            (self.width() - scaled.width()) // 2,
            (self.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )
        painter.drawPixmap(target, self._pixmap)
        painter.end()


class WeightEdit(QLineEdit):
    def __init__(self, value: float = 1.0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._last_value = value
        self.setFixedSize(47, CONTROL_HEIGHT)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(mono_font(24))
        self.setMaxLength(4)
        validator = QDoubleValidator(0.1, 9.9, 1, self)
        validator.setNotation(QDoubleValidator.Notation.StandardNotation)
        validator.setLocale(QLocale("C"))
        self.setValidator(validator)
        self.setStyleSheet(
            """
            QLineEdit {
                background-color: #FFFFFF;
                color: #000000;
                border: 2px solid #000000;
                border-radius: 2px;
                padding: 0px;
            }
            QLineEdit:focus {
                border-color: #006666;
            }
            """
        )
        self.editingFinished.connect(self._normalize)
        self.set_value(value)

    def set_value(self, value: float) -> None:
        value = max(0.1, min(9.9, round(float(value), 1)))
        self._last_value = value
        self.setText(f"{value:.1f}")

    def value(self) -> float:
        text = self.text().strip()
        try:
            value = round(float(text), 1)
        except ValueError:
            value = self._last_value
        value = max(0.1, min(9.9, value))
        self._last_value = value
        normalised = f"{value:.1f}"
        if self.text() != normalised:
            self.setText(normalised)
        return value

    def _normalize(self) -> None:
        self.set_value(self.value())


class ResultValue(QLineEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFixedSize(56, CONTROL_HEIGHT)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(mono_font(24))
        self.setStyleSheet(
            """
            QLineEdit {
                background-color: #FFFFFF;
                color: #000000;
                border: 2px solid #000000;
                border-radius: 2px;
                padding: 0px;
            }
            """
        )
        self._value: int | None = None
        self.set_transparency(None)

    def set_transparency(self, value: int | None) -> None:
        self._value = None if value is None else int(value)
        self.setText("--%" if self._value is None else f"{self._value}%")

    def transparency(self) -> int | None:
        return self._value


class DeleteButton(ThreeStateIconButton):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            (DELETE_ICON, DELETE_ICON, DELETE_ICON),
            size=DELETE_SIZE,
            parent=parent,
        )
        self.set_active(True)

    def set_active(self, active: bool) -> None:
        """Keep the slot in the layout even when the only group is undeletable."""
        self.setEnabled(active)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if active
            else Qt.CursorShape.ArrowCursor
        )


def tinted_icon(path: str | Path, color: str = "#FFFFFF", size: int = 64) -> QIcon:
    """Render an SVG and replace its fill with a solid colour."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(path))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), QColor(color))
    painter.end()
    return QIcon(pixmap)


class Toast(QWidget):
    """A tiny non-interactive message that follows the lower-right of the mouse."""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._frame = QFrame(self)
        self._frame.setStyleSheet(
            """
            QFrame {
                background-color: rgba(28, 28, 28, 235);
                border-radius: 6px;
            }
            QLabel {
                color: #FFFFFF;
                background: transparent;
            }
            """
        )
        frame_layout = QHBoxLayout(self._frame)
        frame_layout.setContentsMargins(10, 6, 10, 6)
        self._label = QLabel("删除成功", self._frame)
        self._label.setFont(default_font(16))
        frame_layout.addWidget(self._label)
        outer.addWidget(self._frame)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, duration_ms: int = 1500) -> None:
        self._label.setText(text)
        self.adjustSize()
        pos = QCursor.pos() + QPoint(8, 10)
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            x = min(max(pos.x(), area.left()), area.right() - self.width() + 1)
            y = min(max(pos.y(), area.top()), area.bottom() - self.height() + 1)
            pos = QPoint(x, y)
        self.move(pos)
        self.show()
        self.raise_()
        self._timer.start(duration_ms)


class MagnifierLens(QWidget):
    """A frozen-screen magnifier with a hollow inverse-colour crosshair.

    ``blocks`` source pixels are shown across the square; each one is scaled
    to ``zoom`` logical pixels.  The crosshair arms are one logical pixel
    thick and use the complement of whatever lies beneath them, while the
    centre cell is left untouched so the picked pixel stays visible.
    """

    def __init__(
        self,
        image: QImage,
        zoom: int,
        blocks: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._image = image
        self._zoom = max(1, int(zoom))
        self._blocks = max(1, int(blocks))
        self._centre = (0, 0)
        self.setFixedSize(self._zoom * self._blocks, self._zoom * self._blocks)
        self.hide()

    def set_centre(self, x: int, y: int) -> None:
        width = max(1, self._image.width())
        height = max(1, self._image.height())
        self._centre = (
            max(0, min(width - 1, int(x))),
            max(0, min(height - 1, int(y))),
        )
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        image = self._image
        blocks = self._blocks
        half = blocks // 2
        centre_x, centre_y = self._centre
        left = centre_x - half
        top = centre_y - half
        if (
            left >= 0
            and top >= 0
            and left + blocks <= image.width()
            and top + blocks <= image.height()
        ):
            painter.drawImage(
                self.rect(), image, QRect(left, top, blocks, blocks)
            )
        else:
            # Near a screen edge, repeat the border pixels so the picked
            # pixel still sits exactly under the crosshair centre.
            padded = QImage(
                blocks, blocks, QImage.Format.Format_RGB32
            )
            last_x = max(0, image.width() - 1)
            last_y = max(0, image.height() - 1)
            for row in range(blocks):
                source_y = max(0, min(last_y, top + row))
                for column in range(blocks):
                    source_x = max(0, min(last_x, left + column))
                    padded.setPixel(
                        column, row, image.pixel(source_x, source_y)
                    )
            painter.drawImage(self.rect(), padded)

        side = self.width()
        centre = side // 2
        cell = self._zoom
        cell_left = centre - cell // 2
        cell_top = centre - cell // 2

        # Difference against white paints the inverse of the pixel below,
        # which keeps the arms readable on any background colour.
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_Difference
        )
        pen = QPen(QColor("#FFFFFF"), 1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        painter.setPen(pen)
        if cell_left > 0:
            painter.drawLine(0, centre, cell_left - 1, centre)
        right_start = cell_left + cell
        if right_start < side:
            painter.drawLine(right_start, centre, side - 1, centre)
        if cell_top > 0:
            painter.drawLine(centre, 0, centre, cell_top - 1)
        bottom_start = cell_top + cell
        if bottom_start < side:
            painter.drawLine(centre, bottom_start, centre, side - 1)

        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_SourceOver
        )
        painter.setPen(QPen(QColor(POPUP_BORDER), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()


class _PickerOverlay(QWidget):
    picked = Signal(QColor)
    canceled = Signal()

    LENS_OFFSET = 20

    def __init__(
        self,
        screen,
        pixmap: QPixmap,
        zoom: int = 11,
        blocks: int = 11,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._screen = screen
        self._pixmap = pixmap
        self._image: QImage = pixmap.toImage()
        self._dpr = pixmap.devicePixelRatio() or screen.devicePixelRatio() or 1.0
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._lens = MagnifierLens(self._image, zoom, blocks, self)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(), self._pixmap)

        hint = "点击取色，方向键/WASD 微调，右键或返回键取消"
        painter.setFont(default_font(16))
        metrics = painter.fontMetrics()
        text_rect = metrics.boundingRect(hint).adjusted(-10, -6, 10, 6)
        text_rect.moveCenter(QPoint(self.width() // 2, 28))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 20, 20, 195))
        painter.drawRoundedRect(text_rect, 6, 6)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, hint)
        painter.end()

    def _update_magnifier(self, x: float, y: float) -> None:
        image_x = int(round(x * self._dpr))
        image_y = int(round(y * self._dpr))
        self._lens.set_centre(image_x, image_y)

        side = self._lens.width()
        left = int(x) + self.LENS_OFFSET
        top = int(y) + self.LENS_OFFSET
        if left + side > self.width():
            left = int(x) - self.LENS_OFFSET - side
        if top + side > self.height():
            top = int(y) - self.LENS_OFFSET - side
        left = max(0, min(max(0, self.width() - side), left))
        top = max(0, min(max(0, self.height() - side), top))
        self._lens.move(left, top)
        self._lens.show()
        self._lens.raise_()

    def show_magnifier_at_global(self, position: QPoint) -> None:
        local = self.mapFromGlobal(position)
        if self.rect().contains(local):
            self._update_magnifier(local.x(), local.y())

    def hide_magnifier(self) -> None:
        self._lens.hide()

    def enterEvent(self, event) -> None:  # noqa: N802
        self.show_magnifier_at_global(QCursor.pos())
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._lens.hide()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        self._update_magnifier(pos.x(), pos.y())
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            self._update_magnifier(pos.x(), pos.y())
            x = int(round(pos.x() * self._dpr))
            y = int(round(pos.y() * self._dpr))
            x = max(0, min(self._image.width() - 1, x))
            y = max(0, min(self._image.height() - 1, y))
            self.picked.emit(QColor.fromRgb(self._image.pixel(x, y)))
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.canceled.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.canceled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.canceled.emit()
        super().closeEvent(event)


class ScreenPicker(QWidget):
    """Full-screen frozen-screenshot overlays used to sample any desktop pixel."""

    picked = Signal(QColor)
    canceled = Signal()

    MOVE_KEYS = {
        Qt.Key.Key_Left: (-1, 0),
        Qt.Key.Key_A: (-1, 0),
        Qt.Key.Key_Right: (1, 0),
        Qt.Key.Key_D: (1, 0),
        Qt.Key.Key_Up: (0, -1),
        Qt.Key.Key_W: (0, -1),
        Qt.Key.Key_Down: (0, 1),
        Qt.Key.Key_S: (0, 1),
    }

    def __init__(self, zoom: int = 11, blocks: int = 11) -> None:
        super().__init__(None, Qt.WindowType.Tool)
        self._zoom = zoom
        self._blocks = blocks
        self._overlays: list[_PickerOverlay] = []
        self._finished = False

    def start(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        cursor = QCursor.pos()
        for screen in QGuiApplication.screens():
            pixmap = screen.grabWindow(0)
            overlay = _PickerOverlay(
                screen, pixmap, self._zoom, self._blocks
            )
            overlay.picked.connect(self._handle_pick)
            overlay.canceled.connect(self._handle_cancel)
            self._overlays.append(overlay)
            overlay.show()
            overlay.raise_()
            if screen.geometry().contains(cursor):
                overlay.show_magnifier_at_global(cursor)
        if self._overlays:
            self._overlays[0].activateWindow()
            self._overlays[0].setFocus()

    def _cleanup(self) -> None:
        if self._finished:
            return
        self._finished = True
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        for overlay in self._overlays:
            overlay.hide()
            overlay.deleteLater()
        self._overlays.clear()
        self.deleteLater()

    def _handle_pick(self, color: QColor) -> None:
        self._cleanup()
        self.picked.emit(color)

    def _handle_cancel(self) -> None:
        self._cleanup()
        self.canceled.emit()

    def _move_cursor(self, dx: int, dy: int) -> None:
        """Nudge the real mouse cursor by one screen pixel."""
        QCursor.setPos(QCursor.pos() + QPoint(dx, dy))
        position = QCursor.pos()
        for overlay in self._overlays:
            if overlay.geometry().contains(position):
                overlay.show_magnifier_at_global(position)
            else:
                overlay.hide_magnifier()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._handle_cancel()
                return True
            delta = self.MOVE_KEYS.get(event.key())
            if delta is not None:
                self._move_cursor(*delta)
                event.accept()
                return True
        return super().eventFilter(watched, event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._cleanup()
        super().closeEvent(event)
