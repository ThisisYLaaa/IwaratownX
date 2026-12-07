"""PySide6 应用入口模块"""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from iwaratownx.config.settings import APP_NAME, APP_VERSION
from iwaratownx.ui.animations import fade_in_window
from iwaratownx.ui.main_window import MainWindow


def main() -> int:
    """初始化 QApplication 并启动 Antigravity 主窗口。"""
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setFont(QFont("Microsoft YaHei UI", 10))

    window = MainWindow()
    window.show()
    fade_in_window(window)

    return app.exec()
