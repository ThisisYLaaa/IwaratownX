"""UI模块 - 导出所有窗口类和入口函数"""

from iwaratownx.ui.main_window import MainWindow, main
from iwaratownx.ui.settings_window import SettingsWindow
from iwaratownx.ui.favor_window import FavorWindow
from iwaratownx.ui.edit_favor_window import EditFavorWindow

__all__ = [
    "MainWindow",
    "SettingsWindow",
    "FavorWindow",
    "EditFavorWindow",
    "main",
]
