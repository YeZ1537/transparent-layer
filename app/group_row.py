"""One editable colour-group row."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .hex_style import HexStyle
from .theme import ROW_HEIGHT, mixed_html
from .widgets import ColorSwatchButton, DeleteButton, MixedLabel, WeightEdit


class GroupRow(QWidget):
    color_requested = Signal(object, str)
    delete_requested = Signal(object)

    def __init__(
        self,
        index: int,
        original: str,
        composite: str,
        weight: float = 1.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedHeight(ROW_HEIGHT)
        self.setStyleSheet("background: transparent;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 7, 0)
        layout.setSpacing(0)

        self.number_label = MixedLabel(
            f"色组{index}",
            pixel_size=20,
            color="#000000",
            mono_size=20,
            mono_weight=700,
        )
        self.number_label.setFixedWidth(60)
        self.number_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )

        self.original_swatch = ColorSwatchButton(original)
        self.original_swatch.setObjectName("OriginalSwatch")
        self.composite_swatch = ColorSwatchButton(composite)
        self.composite_swatch.setObjectName("CompositeSwatch")
        self.weight_edit = WeightEdit(weight)
        self.delete_button = DeleteButton()

        layout.addWidget(self.number_label)
        layout.addSpacing(20)
        layout.addWidget(self.original_swatch)
        layout.addSpacing(12)
        layout.addWidget(self.composite_swatch)
        layout.addStretch(65)
        layout.addWidget(self.weight_edit)
        layout.addStretch(52)
        layout.addWidget(self.delete_button)

        self.original_swatch.clicked.connect(
            lambda: self.color_requested.emit(self, "original")
        )
        self.composite_swatch.clicked.connect(
            lambda: self.color_requested.emit(self, "composite")
        )
        self.delete_button.clicked.connect(lambda: self.delete_requested.emit(self))
        self.set_index(index)

    def set_index(self, index: int) -> None:
        self.number_label.setText(
            mixed_html(
                f"色组{index}",
                pixel_size=20,
                color="#000000",
                mono_size=20,
                mono_weight=700,
            )
        )

    def set_deletable(self, deletable: bool) -> None:
        """Show the delete button only when another group would remain."""
        self.delete_button.set_active(deletable)

    def set_hex_style(self, style: HexStyle) -> None:
        self.original_swatch.set_hex_style(style)
        self.composite_swatch.set_hex_style(style)

    def swatch(self, kind: str) -> ColorSwatchButton:
        return self.original_swatch if kind == "original" else self.composite_swatch

    def values(self) -> tuple[str | None, str | None, float]:
        return (
            self.original_swatch.hex_color,
            self.composite_swatch.hex_color,
            self.weight_edit.value(),
        )
