"""Main application window."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .color_popup import ColorPopup
from .colors import parse_hex, rgb_to_hex
from .group_row import GroupRow
from .hex_style import HexStyle
from .magnifier import MagnifierSettings, MagnifierSettingsDialog
from .solver import solve_layer
from .storage import load_state, save_state
from .theme import (
    ADD_HEIGHT,
    BODY_TOP,
    CLOSE_ICONS,
    CONTROL_HEIGHT,
    DELETE_SIZE,
    FOOTER_HEIGHT,
    HEADER_HEIGHT,
    MAGNIFIER_ICONS,
    MINIMIZE_ICONS,
    ROW_HEIGHT,
    TITLE_BUTTON_INSET,
    TITLE_BUTTON_SIZE,
    TITLE_HEIGHT,
    default_font,
)
from .widgets import (
    ColorSwatchButton,
    ImageButton,
    ResultValue,
    ThreeStateIconButton,
    Toast,
)

WINDOW_WIDTH = 428
MAX_VISIBLE_ROWS = 4

# fixed vertical chrome: outer border + title + body margins + header +
# separator + gaps + add button + footer
FIXED_HEIGHT = (
    2
    + TITLE_HEIGHT
    + BODY_TOP
    + HEADER_HEIGHT
    + 2  # separator
    + 3  # breathing room below the separator
    + 2  # gap between the rows and the add button
    + ADD_HEIGHT
    + 4
    + FOOTER_HEIGHT
    + 8  # body bottom margin
    + 2  # outer border
)

FOOTER_BUTTON_STYLE = """
    QPushButton {
        color: #FFFFFF;
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                    stop:0 #00A2A2, stop:1 #007D7D);
        border: 2px solid #008C8C;
        border-radius: 4px;
        padding: 0px;
    }
    QPushButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                    stop:0 #10B0B0, stop:1 #008A8A);
    }
    QPushButton:pressed {
        background: #007373;
    }
    QPushButton:disabled {
        color: #E6F4F4;
        background: #9EC2C2;
        border-color: #9EC2C2;
    }
"""


class TitleBar(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(TITLE_HEIGHT)
        self._drag_offset: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 8, 0)
        layout.setSpacing(4)

        title = QLabel("透明图层逆推小工具", self)
        title.setFont(default_font(20, bold=True))
        title.setStyleSheet("color: #FFFFFF; background: transparent;")
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title)
        layout.addStretch(1)

        self.magnifier_button = ThreeStateIconButton(
            MAGNIFIER_ICONS,
            size=TITLE_BUTTON_SIZE,
            inset=TITLE_BUTTON_INSET,
            tooltip="放大镜设置",
            parent=self,
        )
        self.minimise_button = ThreeStateIconButton(
            MINIMIZE_ICONS,
            size=TITLE_BUTTON_SIZE,
            inset=TITLE_BUTTON_INSET,
            tooltip="最小化",
            parent=self,
        )
        self.close_button = ThreeStateIconButton(
            CLOSE_ICONS,
            size=TITLE_BUTTON_SIZE,
            inset=TITLE_BUTTON_INSET,
            tooltip="关闭",
            parent=self,
        )
        layout.addWidget(self.magnifier_button)
        layout.addWidget(self.minimise_button)
        layout.addWidget(self.close_button)

        self.minimise_button.clicked.connect(self.window().showMinimized)
        self.close_button.clicked.connect(self.window().close)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint()
                - self.window().frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and (
            event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("透明图层逆推小工具")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setFixedWidth(WINDOW_WIDTH)

        self.rows: list[GroupRow] = []
        self._popup: ColorPopup | None = None
        self._toast = Toast()

        saved_state = load_state()
        self._magnifier_settings = MagnifierSettings.from_dict(
            saved_state.get("magnifier") if saved_state else None
        )
        self._hex_style = HexStyle.from_value(
            saved_state.get("hex_style") if saved_state else None
        )

        self._build_ui()
        self._populate_initial_rows(saved_state)
        self._sync_delete_buttons()
        self._update_window_height()
        self._center_on_screen()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.root = QFrame(self)
        self.root.setObjectName("Root")
        self.root.setStyleSheet(
            """
            QFrame#Root {
                background-color: #FFFFFF;
                border: 2px solid #7F7F7F;
                border-radius: 9px;
            }
            QFrame#TitleBar {
                background-color: #006666;
                border: none;
                border-top-left-radius: 7px;
                border-top-right-radius: 7px;
            }
            """
        )
        root_layout.addWidget(self.root)

        root_inner = QVBoxLayout(self.root)
        root_inner.setContentsMargins(0, 0, 0, 0)
        root_inner.setSpacing(0)
        self.title_bar = TitleBar(self.root)
        self.title_bar.magnifier_button.clicked.connect(
            self._open_magnifier_settings
        )
        root_inner.addWidget(self.title_bar)

        body = QWidget(self.root)
        body.setStyleSheet("background: transparent;")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(16, BODY_TOP, 16, 8)
        body_layout.setSpacing(0)
        root_inner.addWidget(body)

        # Column headings ---------------------------------------------------
        header = QWidget(body)
        header.setFixedHeight(HEADER_HEIGHT)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 0, 7, 0)
        header_layout.setSpacing(0)
        header_layout.addWidget(self._header_label("色组", 60))
        header_layout.addSpacing(20)
        header_layout.addWidget(self._header_label("原色", 86))
        header_layout.addSpacing(12)
        header_layout.addWidget(self._header_label("叠色", 86))
        header_layout.addStretch(65)
        header_layout.addWidget(self._header_label("权重", 47))
        header_layout.addStretch(52)
        header_layout.addSpacing(DELETE_SIZE)
        body_layout.addWidget(header)

        line_wrap = QWidget(body)
        line_layout = QHBoxLayout(line_wrap)
        line_layout.setContentsMargins(6, 0, 1, 0)
        line_layout.setSpacing(0)
        line = QFrame(line_wrap)
        line.setFixedHeight(2)
        line.setStyleSheet("background-color: #7F7F7F; border: none;")
        line_layout.addWidget(line)
        body_layout.addWidget(line_wrap)

        body_layout.addSpacing(3)

        # Scrollable group rows --------------------------------------------
        self.scroll = QScrollArea(body)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.scroll.setStyleSheet(
            """
            QScrollArea {
                background: transparent;
                border: none;
            }
            QScrollBar:vertical {
                background: #F1F1F1;
                width: 6px;
                margin: 1px 0px 1px 0px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: #B4B4B4;
                min-height: 24px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical:hover {
                background: #969696;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: transparent;
            }
            """
        )
        self.scroll.viewport().setAutoFillBackground(False)
        self.rows_page = QWidget()
        self.rows_page.setStyleSheet("background: transparent;")
        self.rows_layout = QVBoxLayout(self.rows_page)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        self.scroll.setWidget(self.rows_page)
        body_layout.addWidget(self.scroll)

        body_layout.addSpacing(2)

        self.add_button = QPushButton("+添加色组", body)
        self.add_button.setFixedHeight(ADD_HEIGHT)
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.setFont(default_font(20))
        self.add_button.setStyleSheet(
            """
            QPushButton {
                background-color: #D9D9D9;
                color: #7F7F7F;
                border: 2px dashed #7F7F7F;
                border-radius: 2px;
                padding: 0px;
            }
            QPushButton:hover {
                background-color: #CFCFCF;
            }
            QPushButton:pressed {
                background-color: #C4C4C4;
            }
            """
        )
        self.add_button.clicked.connect(self.add_group)
        body_layout.addWidget(self.add_button)

        body_layout.addSpacing(4)

        footer = QWidget(body)
        footer.setFixedHeight(FOOTER_HEIGHT)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(0)

        self.calculate_button = QPushButton("计算", footer)
        self.calculate_button.setFixedSize(80, CONTROL_HEIGHT)
        self.calculate_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.calculate_button.setFont(default_font(20, bold=True))
        self.calculate_button.setStyleSheet(FOOTER_BUTTON_STYLE)
        self.calculate_button.clicked.connect(self.calculate)
        footer_layout.addWidget(
            self.calculate_button, 0, Qt.AlignmentFlag.AlignVCenter
        )
        footer_layout.addSpacing(8)

        self.format_button = ImageButton(
            self._hex_style.icon_path,
            parent=footer,
        )
        self.format_button.clicked.connect(self._cycle_hex_style)
        footer_layout.addWidget(
            self.format_button, 0, Qt.AlignmentFlag.AlignVCenter
        )
        footer_layout.addStretch(1)

        self.copy_button = QPushButton("复制", footer)
        self.copy_button.setFixedSize(80, CONTROL_HEIGHT)
        self.copy_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_button.setFont(default_font(20, bold=True))
        self.copy_button.setStyleSheet(FOOTER_BUTTON_STYLE)
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self._copy_result)
        footer_layout.addWidget(
            self.copy_button, 0, Qt.AlignmentFlag.AlignVCenter
        )
        footer_layout.addSpacing(8)

        self.result_swatch = ColorSwatchButton(None, clickable=False)
        self.result_swatch.set_hex_style(self._hex_style)
        self.result_value = ResultValue()
        footer_layout.addWidget(
            self.result_swatch, 0, Qt.AlignmentFlag.AlignVCenter
        )
        footer_layout.addSpacing(12)
        footer_layout.addWidget(
            self.result_value, 0, Qt.AlignmentFlag.AlignVCenter
        )
        body_layout.addWidget(footer)

    def _header_label(self, text: str, width: int) -> QLabel:
        label = QLabel(text)
        label.setFixedWidth(width)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setFont(default_font(20))
        label.setStyleSheet("color: #7F7F7F; background: transparent;")
        return label

    # --------------------------------------------------------------- rows
    def _populate_initial_rows(self, state: dict | None) -> None:
        saved = self._clean_saved_groups(
            state.get("groups") if state else None
        )
        if saved:
            for original, composite, weight in saved:
                self._create_row(original, composite, weight)
            self._restore_result(state.get("result") if state else None)
            return

        samples = [
            ("#7E4548", "#543940", 1.0),
            ("#B38941", "#A18F69", 1.0),
        ]
        for original, composite, weight in samples:
            self._create_row(original, composite, weight)

    @staticmethod
    def _clean_saved_groups(raw) -> list[tuple[str, str, float]]:
        if not isinstance(raw, list):
            return []
        groups: list[tuple[str, str, float]] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            original = item.get("original")
            composite = item.get("composite")
            if not isinstance(original, str) or not isinstance(composite, str):
                continue
            original_rgb = parse_hex(original)
            composite_rgb = parse_hex(composite)
            if original_rgb is None or composite_rgb is None:
                continue
            try:
                weight = round(float(item.get("weight", 1.0)), 1)
            except (TypeError, ValueError):
                weight = 1.0
            weight = max(0.1, min(9.9, weight))
            groups.append(
                (rgb_to_hex(original_rgb), rgb_to_hex(composite_rgb), weight)
            )
        return groups

    def _restore_result(self, result) -> None:
        if not isinstance(result, dict):
            return
        color = result.get("color")
        transparency = result.get("transparency")
        if not isinstance(color, str):
            return
        rgb = parse_hex(color)
        if rgb is None:
            return
        if (
            isinstance(transparency, bool)
            or not isinstance(transparency, int)
            or not 0 <= transparency <= 100
        ):
            return
        self.result_swatch.set_color(rgb)
        self.result_value.set_transparency(transparency)
        self._sync_copy_button()

    def _create_row(self, original: str, composite: str, weight: float) -> GroupRow:
        row = GroupRow(len(self.rows) + 1, original, composite, weight)
        row.set_hex_style(self._hex_style)
        row.color_requested.connect(self._open_color_popup)
        row.delete_requested.connect(self.delete_group)
        row.weight_edit.editingFinished.connect(self._invalidate_result)
        self.rows.append(row)
        self.rows_layout.addWidget(row)
        return row

    def _sync_delete_buttons(self) -> None:
        """Every row is deletable once there are at least two groups."""
        deletable = len(self.rows) >= 2
        for row in self.rows:
            row.set_deletable(deletable)

    def add_group(self) -> None:
        self._create_row("#000000", "#000000", 1.0)
        self._sync_delete_buttons()
        self._invalidate_result()
        self._update_window_height()
        if len(self.rows) >= MAX_VISIBLE_ROWS + 1:
            QTimer.singleShot(0, self._scroll_to_bottom)

    def delete_group(self, row: GroupRow) -> None:
        if row not in self.rows or len(self.rows) <= 1:
            return
        self.rows.remove(row)
        self.rows_layout.removeWidget(row)
        row.setParent(None)
        row.deleteLater()
        for index, remaining in enumerate(self.rows, start=1):
            remaining.set_index(index)
        self._sync_delete_buttons()
        self._invalidate_result()
        self._update_window_height()
        self._toast.show_message("删除成功", 1500)

    def _update_window_height(self) -> None:
        count = len(self.rows)
        visible = min(count, MAX_VISIBLE_ROWS)
        self.scroll.setFixedHeight(visible * ROW_HEIGHT)
        self.rows_page.setFixedHeight(count * ROW_HEIGHT)
        height = FIXED_HEIGHT + visible * ROW_HEIGHT
        self.setFixedSize(WINDOW_WIDTH, height)
        self._keep_on_screen()

    def _scroll_to_bottom(self) -> None:
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _keep_on_screen(self) -> None:
        if not self.isVisible():
            return
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        x = min(max(self.x(), area.left()), area.right() - self.width() + 1)
        y = min(max(self.y(), area.top()), area.bottom() - self.height() + 1)
        if x != self.x() or y != self.y():
            self.move(x, y)

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(
            area.left() + (area.width() - self.width()) // 2,
            area.top() + (area.height() - self.height()) // 2,
        )

    # -------------------------------------------------------------- popup
    def _open_color_popup(self, row: GroupRow, kind: str) -> None:
        swatch = row.swatch(kind)
        color = swatch.hex_color or "#000000"
        if self._popup is not None:
            self._popup.close()
            self._popup = None

        popup = ColorPopup(
            swatch,
            color,
            self,
            magnifier_settings=self._magnifier_settings,
            hex_style=self._hex_style,
        )
        self._popup = popup

        def apply_color(selected: QColor) -> None:
            swatch.set_color(
                (selected.red(), selected.green(), selected.blue())
            )
            self._invalidate_result()

        popup.color_selected.connect(apply_color)
        popup.finished.connect(lambda _result, p=popup: self._popup_finished(p))
        popup.show()
        popup.raise_()
        popup.activateWindow()

    def _popup_finished(self, popup: ColorPopup) -> None:
        if self._popup is popup:
            self._popup = None

    # ----------------------------------------------------------- hex format
    def _cycle_hex_style(self) -> None:
        self._set_hex_style(self._hex_style.next)

    def _set_hex_style(self, style: HexStyle) -> None:
        self._hex_style = style
        for row in self.rows:
            row.set_hex_style(style)
        self.result_swatch.set_hex_style(style)
        self.format_button.set_image(style.icon_path)
        if self._popup is not None:
            self._popup.set_hex_style(style)

    def _copy_result(self) -> None:
        rgb = self.result_swatch.rgb
        if rgb is None:
            return
        QApplication.clipboard().setText(self._hex_style.format(rgb))
        self._toast.show_message("已复制", 1200)

    def _sync_copy_button(self) -> None:
        self.copy_button.setEnabled(self.result_swatch.rgb is not None)

    def _open_magnifier_settings(self) -> None:
        dialog = MagnifierSettingsDialog(self._magnifier_settings, self)
        dialog.adjustSize()
        centre = self.frameGeometry().center()
        x = centre.x() - dialog.width() // 2
        y = centre.y() - dialog.height() // 2
        screen = QGuiApplication.screenAt(centre)
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            x = min(max(x, area.left()), area.right() - dialog.width() + 1)
            y = min(max(y, area.top()), area.bottom() - dialog.height() + 1)
        dialog.move(x, y)
        if dialog.exec():
            self._magnifier_settings = dialog.settings()

    # ---------------------------------------------------------- calculation
    def _invalidate_result(self) -> None:
        self.result_swatch.clear()
        self.result_value.set_transparency(None)
        self._sync_copy_button()

    def calculate(self) -> None:
        samples = []
        for row in self.rows:
            original, composite, weight = row.values()
            if original is None or composite is None:
                continue
            original_rgb = parse_hex(original)
            composite_rgb = parse_hex(composite)
            if original_rgb is None or composite_rgb is None:
                continue
            samples.append((original_rgb, composite_rgb, weight))

        solution = solve_layer(samples)
        if solution is None:
            self._invalidate_result()
            return
        self.result_swatch.set_color(solution.rgb)
        self.result_value.set_transparency(solution.transparency)
        self._sync_copy_button()

    # --------------------------------------------------------------- events
    def _state_snapshot(self) -> dict:
        groups = []
        for row in self.rows:
            original, composite, weight = row.values()
            if original is None or composite is None:
                continue
            groups.append(
                {
                    "original": original,
                    "composite": composite,
                    "weight": weight,
                }
            )
        result = None
        transparency = self.result_value.transparency()
        if self.result_swatch.hex_color is not None and transparency is not None:
            result = {
                "color": self.result_swatch.hex_color,
                "transparency": transparency,
            }
        return {
            "groups": groups,
            "result": result,
            "magnifier": self._magnifier_settings.to_dict(),
            "hex_style": self._hex_style.value,
        }

    def closeEvent(self, event) -> None:  # noqa: N802
        save_state(self._state_snapshot())
        if self._popup is not None:
            self._popup.close()
            self._popup = None
        self._toast.close()
        super().closeEvent(event)
