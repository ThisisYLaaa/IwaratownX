"""Antigravity 视觉主题引擎
提供 Obsidian Dark 与 Pearl Light 双主题调色板、全局 QSS 构建与 Windows 11 标题栏暗黑模式适配。
"""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, Signal


@dataclass(frozen=True)
class ThemePalette:
    name: str
    is_dark: bool
    bg_canvas: str
    bg_rail: str
    bg_card: str
    bg_card_alt: str
    bg_hover: str
    bg_input: str
    border: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_secondary: str
    accent_cyan: str
    accent_soft: str
    selection_bg: str
    success: str
    success_soft: str
    warning: str
    warning_soft: str
    danger: str
    danger_soft: str


DARK_PALETTE = ThemePalette(
    name="dark",
    is_dark=True,
    bg_canvas="#0D0F14",
    bg_rail="#11141B",
    bg_card="#161A23",
    bg_card_alt="#1A1F2B",
    bg_hover="#1E2431",
    bg_input="#121620",
    border="#252C3B",
    border_strong="#334155",
    text="#F1F5F9",
    text_secondary="#CBD5E1",
    text_muted="#94A3B8",
    accent="#4F8BFF",
    accent_secondary="#7C6BFF",
    accent_cyan="#38BDF8",
    accent_soft="rgba(79, 139, 255, 0.16)",
    selection_bg="rgba(79, 139, 255, 0.22)",
    success="#22C55E",
    success_soft="rgba(34, 197, 94, 0.16)",
    warning="#F59E0B",
    warning_soft="rgba(245, 158, 11, 0.16)",
    danger="#EF4444",
    danger_soft="rgba(239, 68, 68, 0.16)",
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    is_dark=False,
    bg_canvas="#F4F6FB",
    bg_rail="#FFFFFF",
    bg_card="#FFFFFF",
    bg_card_alt="#F8FAFC",
    bg_hover="#EEF2F9",
    bg_input="#F8FAFC",
    border="#E2E8F0",
    border_strong="#CBD5E1",
    text="#0F172A",
    text_secondary="#334155",
    text_muted="#64748B",
    accent="#3B82F6",
    accent_secondary="#6366F1",
    accent_cyan="#0EA5E9",
    accent_soft="rgba(59, 130, 246, 0.12)",
    selection_bg="rgba(59, 130, 246, 0.15)",
    success="#16A34A",
    success_soft="rgba(22, 163, 74, 0.12)",
    warning="#D97706",
    warning_soft="rgba(217, 119, 6, 0.12)",
    danger="#DC2626",
    danger_soft="rgba(220, 38, 38, 0.12)",
)


def build_stylesheet(p: ThemePalette) -> str:
    """根据调色板生成 Antigravity 风格全局 QSS 样式表。"""
    return f"""
    QWidget {{
        color: {p.text};
        font-family: "Segoe UI Variable Text", "Microsoft YaHei UI", "Segoe UI", sans-serif;
        font-size: 13px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}

    QMainWindow, QDialog {{
        background-color: {p.bg_canvas};
    }}

    QWidget#NavRail {{
        background-color: {p.bg_rail};
        border-right: 1px solid {p.border};
    }}

    QWidget#MainContentArea {{
        background-color: {p.bg_canvas};
    }}

    QWidget#StatusFooter {{
        background-color: {p.bg_rail};
        border-top: 1px solid {p.border};
    }}

    QFrame#Card, QFrame[card="true"] {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}

    QFrame#SearchCapsule {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 16px;
    }}

    QFrame#StatCard {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}

    QLabel {{
        background-color: transparent;
    }}

    QLabel[role="title"] {{
        font-size: 20px;
        font-weight: 600;
        color: {p.text};
    }}

    QLabel[role="section"] {{
        font-size: 14px;
        font-weight: 600;
        color: {p.text};
    }}

    QLabel[role="muted"] {{
        color: {p.text_muted};
        font-size: 12px;
    }}

    QLabel[role="pill"] {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border-radius: 9px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 600;
    }}

    /* 导航按钮 */
    QPushButton[nav="true"] {{
        background-color: transparent;
        color: {p.text_muted};
        border: none;
        border-radius: 10px;
        padding: 10px 14px;
        text-align: left;
        font-weight: 500;
        font-size: 13px;
    }}
    QPushButton[nav="true"]:hover {{
        background-color: {p.bg_hover};
        color: {p.text};
    }}
    QPushButton[nav="true"][active="true"] {{
        background-color: {p.accent_soft};
        color: {p.accent};
        font-weight: 600;
    }}

    /* 通用按钮与变体 */
    QPushButton {{
        background-color: {p.bg_card_alt};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 9px;
        padding: 6px 12px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.border_strong};
    }}
    QPushButton:pressed {{
        background-color: {p.border};
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        background-color: {p.bg_input};
        border-color: {p.border};
    }}

    QPushButton[variant="primary"] {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:0,
            stop:0 {p.accent},
            stop:1 {p.accent_secondary}
        );
        color: #FFFFFF;
        border: none;
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{
        background: qlineargradient(
            x1:0, y1:0, x2:1, y2:0,
            stop:0 {p.accent_cyan},
            stop:1 {p.accent}
        );
    }}
    QPushButton[variant="primary"]:disabled {{
        background: {p.border};
        color: {p.text_muted};
    }}

    QPushButton[variant="ghost"] {{
        background-color: transparent;
        border: 1px solid transparent;
        color: {p.text_muted};
    }}
    QPushButton[variant="ghost"]:hover {{
        background-color: {p.bg_hover};
        color: {p.text};
    }}

    QPushButton[compact="true"] {{
        padding: 2px 10px;
        border-radius: 6px;
        font-size: 12px;
        min-height: 20px;
    }}

    QPushButton[variant="danger"] {{
        background-color: {p.danger_soft};
        color: {p.danger};
        border: 1px solid transparent;
        font-weight: 600;
    }}
    QPushButton[variant="danger"]:hover {{
        background-color: {p.danger};
        color: #FFFFFF;
    }}

    /* 输入框 */
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
        background-color: {p.bg_input};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 9px;
        padding: 7px 11px;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1px solid {p.accent};
    }}
    QLineEdit#SearchInput {{
        background-color: transparent;
        border: none;
        padding: 8px 6px;
        font-size: 14px;
    }}

    QComboBox {{
        padding-right: 28px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 24px;
        border: none;
        border-left: 1px solid {p.border};
    }}
    QComboBox::down-arrow {{
        width: 0px;
        height: 0px;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 5px solid {p.text_muted};
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 4px;
        outline: 0;
        selection-background-color: {p.accent_soft};
        selection-color: {p.text};
    }}

    /* 表格 */
    QTableView {{
        background-color: {p.bg_card};
        alternate-background-color: {p.bg_card_alt};
        border: 1px solid {p.border};
        border-radius: 12px;
        gridline-color: transparent;
        outline: 0;
    }}
    QTableView::item {{
        padding: 2px 10px;
        border-bottom: 1px solid {p.border};
    }}
    QTableView::item:selected {{
        background-color: {p.selection_bg};
        color: {p.text};
    }}
    QHeaderView::section {{
        background-color: {p.bg_card_alt};
        color: {p.text_muted};
        border: none;
        border-bottom: 1px solid {p.border};
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QHeaderView::up-arrow, QHeaderView::down-arrow {{
        subcontrol-origin: padding;
        subcontrol-position: right center;
        padding-right: 6px;
        width: 9px;
        height: 9px;
    }}

    /* 滚动区域与极简滚动条 */
    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border_strong};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.text_muted};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 2px 4px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.border_strong};
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.text_muted};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        width: 0px;
    }}

    /* 右键菜单与提示 */
    QMenu {{
        background-color: {p.bg_card};
        border: 1px solid {p.border_strong};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 7px 20px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background-color: {p.accent_soft};
        color: {p.accent};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 4px 8px;
    }}

    QToolTip {{
        background-color: {p.bg_card};
        color: {p.text};
        border: 1px solid {p.border_strong};
        border-radius: 6px;
        padding: 4px 8px;
    }}
    """


def apply_win11_titlebar_theme(hwnd: int, dark: bool) -> None:
    """在 Windows 10/11 上设置原生窗口标题栏深色/浅色属性。"""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(1 if dark else 0)
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win11 / Win10 20H1+)
        res = dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), 20, ctypes.byref(value), ctypes.sizeof(value)
        )
        if res != 0:
            # 旧版 Win10 回退属性号 19
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), 19, ctypes.byref(value), ctypes.sizeof(value)
            )
    except Exception:
        pass


class ThemeManager(QObject):
    """全局主题管理器。"""

    theme_changed = Signal(object)

    def __init__(self, initial_theme: str = "dark", parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._palette: ThemePalette = (
            DARK_PALETTE if initial_theme != "light" else LIGHT_PALETTE
        )

    @property
    def palette(self) -> ThemePalette:
        return self._palette

    @property
    def is_dark(self) -> bool:
        return self._palette.is_dark

    def set_theme(self, theme_name: str) -> ThemePalette:
        target = DARK_PALETTE if theme_name != "light" else LIGHT_PALETTE
        if target.name != self._palette.name:
            self._palette = target
            self.theme_changed.emit(self._palette)
        return self._palette

    def toggle_theme(self) -> ThemePalette:
        return self.set_theme("light" if self.is_dark else "dark")
