"""Entry point for the transparent-layer reverse-engineering tool."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.main_window import MainWindow
from app.theme import EYEDROPPER_PATH, default_font, load_font


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("透明图层逆推小工具")
    app.setStyle("Fusion")
    load_font()
    app.setFont(default_font(16))
    app.setWindowIcon(QIcon(str(EYEDROPPER_PATH)))

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
