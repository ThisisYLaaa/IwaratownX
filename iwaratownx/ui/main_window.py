"""Antigravity 主窗口外壳（左侧导航栏 + 动画多页工作区 + 底部状态栏）"""

from __future__ import annotations

import math
from typing import List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from iwaratownx.config.settings import APP_NAME, APP_VERSION, BILI_URL
from iwaratownx.core import (
    get_browser_engine,
    get_cache_manager,
    get_settings_manager,
)
from iwaratownx.core.download_manager import DownloadManager
from iwaratownx.ui.animations import (
    AnimatedStackedWidget,
    SegmentedSwitch,
    SmoothProgressBar,
    ToastManager,
)
from iwaratownx.ui.helpers import open_url_in_browser
from iwaratownx.ui.pages import (
    DownloadsPage,
    ExplorePage,
    FavoritesPage,
    SettingsPage,
)
from iwaratownx.ui.theme import (
    DARK_PALETTE,
    ThemeManager,
    ThemePalette,
    apply_win11_titlebar_theme,
    build_stylesheet,
)
from iwaratownx.utils import get_logger

logger = get_logger("MainWindow")


class _AntigravityEmblem(QWidget):
    """自定义绘制的 Antigravity 轨道棱镜图标。"""

    _sig_iwara_autologin_done = Signal()

    def __init__(self, palette: ThemePalette = DARK_PALETTE, parent=None) -> None:
        super().__init__(parent)
        self._palette = palette
        self.setFixedSize(34, 34)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        grad = QLinearGradient(0, 0, self.width(), self.height())
        grad.setColorAt(0.0, QColor(self._palette.accent))
        grad.setColorAt(0.55, QColor(self._palette.accent_secondary))
        grad.setColorAt(1.0, QColor(self._palette.accent_cyan))

        # 倾斜轨道环
        p.save()
        p.translate(cx, cy)
        p.rotate(-24.0)
        pen = QPen(grad, 2.0)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(-13.5, -6.5, 27.0, 13.0))
        p.restore()

        # 中心悬浮棱镜
        diamond = QPolygonF(
            [
                QPointF(cx, cy - 9.0),
                QPointF(cx + 7.5, cy),
                QPointF(cx, cy + 9.0),
                QPointF(cx - 7.5, cy),
            ]
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawPolygon(diamond)

        # 轨道卫星光点
        rad = math.radians(-24.0)
        sx = cx + 11.5 * math.cos(rad) - (-4.5) * math.sin(rad)
        sy = cy + 11.5 * math.sin(rad) + (-4.5) * math.cos(rad)
        p.setBrush(QColor(self._palette.accent_cyan))
        p.drawEllipse(QRectF(sx - 2.2, sy - 2.2, 4.4, 4.4))


class MainWindow(QMainWindow):
    """IwaratownX v3.0.0 主窗口。"""

    _sig_iwara_autologin_done = Signal()

    def __init__(
        self,
        theme_manager: Optional[ThemeManager] = None,
        download_manager: Optional[DownloadManager] = None,
    ) -> None:
        super().__init__()
        self._settings_mgr = get_settings_manager()
        saved_theme = str(self._settings_mgr.settings.get("theme", "dark"))

        self.theme_manager = theme_manager or ThemeManager(saved_theme, parent=self)
        self.download_manager = download_manager or DownloadManager(parent=self)

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setMinimumSize(1080, 680)
        self.resize(1280, 780)

        self._nav_buttons: List[QPushButton] = []
        self._build_ui()
        self._connect_signals()
        self._setup_shortcuts()
        self._apply_theme(self.theme_manager.palette)

        saved_source = str(self._settings_mgr.settings.get("source", "hanime1"))
        self.platform_switch.set_current_key(saved_source)
        self._sync_source(saved_source)
        self._update_nav_active(0)
        self._kickoff_iwara_autologin()

    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ------------------------------------------------------------
        # 左侧导航栏
        # ------------------------------------------------------------
        self.nav_rail = QWidget()
        self.nav_rail.setObjectName("NavRail")
        self.nav_rail.setFixedWidth(226)
        rail_layout = QVBoxLayout(self.nav_rail)
        rail_layout.setContentsMargins(14, 18, 14, 14)
        rail_layout.setSpacing(12)

        # 品牌标识区
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        self.emblem = _AntigravityEmblem(self.theme_manager.palette)
        brand_row.addWidget(self.emblem)

        brand_text_col = QVBoxLayout()
        brand_text_col.setSpacing(0)
        lbl_brand = QLabel(APP_NAME)
        lbl_brand.setStyleSheet("font-size: 16px; font-weight: 700; letter-spacing: 0.4px;")
        lbl_ver = QLabel(f"v{APP_VERSION} · Antigravity")
        lbl_ver.setProperty("role", "muted")
        brand_text_col.addWidget(lbl_brand)
        brand_text_col.addWidget(lbl_ver)
        brand_row.addLayout(brand_text_col, 1)
        rail_layout.addLayout(brand_row)

        # 平台切换 SegmentedSwitch
        self.platform_switch = SegmentedSwitch(
            [("hanime1", "Hanime1"), ("iwara", "Iwara")],
            palette=self.theme_manager.palette,
        )
        rail_layout.addWidget(self.platform_switch)

        rail_layout.addSpacing(4)

        # 4 个主导航项
        self.btn_nav_explore = self._make_nav_button("✦  探索视频", 0)
        self.btn_nav_downloads = self._make_nav_button("↓  下载队列", 1)
        self.btn_nav_favorites = self._make_nav_button("★  作者收藏", 2)
        self.btn_nav_settings = self._make_nav_button("⚙  设置维护", 3)

        for btn in self._nav_buttons:
            rail_layout.addWidget(btn)

        rail_layout.addStretch()

        # 底部快捷状态区
        self.btn_iwara_pill = QPushButton("Iwara 账号状态")
        self.btn_iwara_pill.setProperty("variant", "ghost")
        self.btn_iwara_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_iwara_pill.clicked.connect(lambda: self.switch_page(3))
        rail_layout.addWidget(self.btn_iwara_pill)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)
        self.btn_theme_toggle = QPushButton("☾ 深色")
        self.btn_theme_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        bottom_row.addWidget(self.btn_theme_toggle, 1)

        self.btn_bili = QPushButton("B站")
        self.btn_bili.setToolTip("打开作者 Bilibili 主页")
        self.btn_bili.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bili.clicked.connect(lambda: open_url_in_browser(BILI_URL))
        bottom_row.addWidget(self.btn_bili)
        rail_layout.addLayout(bottom_row)

        root_layout.addWidget(self.nav_rail)

        # ------------------------------------------------------------
        # 右侧主工作区 + 底部状态栏
        # ------------------------------------------------------------
        right_container = QWidget()
        right_container.setObjectName("MainContentArea")
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.pages_stack = AnimatedStackedWidget()
        self.explore_page = ExplorePage(
            self.download_manager, palette=self.theme_manager.palette
        )
        self.downloads_page = DownloadsPage(
            self.download_manager, palette=self.theme_manager.palette
        )
        self.favorites_page = FavoritesPage(palette=self.theme_manager.palette)
        self.settings_page = SettingsPage(
            self.download_manager, palette=self.theme_manager.palette
        )

        self.pages_stack.addWidget(self.explore_page)
        self.pages_stack.addWidget(self.downloads_page)
        self.pages_stack.addWidget(self.favorites_page)
        self.pages_stack.addWidget(self.settings_page)
        right_layout.addWidget(self.pages_stack, 1)

        # 底部状态栏
        self.status_footer = QWidget()
        self.status_footer.setObjectName("StatusFooter")
        self.status_footer.setFixedHeight(34)
        footer_lay = QHBoxLayout(self.status_footer)
        footer_lay.setContentsMargins(20, 0, 20, 0)
        footer_lay.setSpacing(14)

        self.lbl_footer_status = QLabel("就绪 · 按 Ctrl+F 快速搜索")
        self.lbl_footer_status.setProperty("role", "muted")
        footer_lay.addWidget(self.lbl_footer_status)

        footer_lay.addStretch()

        self.footer_progress = SmoothProgressBar(
            palette=self.theme_manager.palette, height=5
        )
        self.footer_progress.setFixedWidth(180)
        self.footer_progress.hide()
        footer_lay.addWidget(self.footer_progress)

        self.btn_footer_queue = QPushButton("队列空闲")
        self.btn_footer_queue.setProperty("variant", "ghost")
        self.btn_footer_queue.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_footer_queue.clicked.connect(lambda: self.switch_page(1))
        footer_lay.addWidget(self.btn_footer_queue)

        right_layout.addWidget(self.status_footer)
        root_layout.addWidget(right_container, 1)

        self.setCentralWidget(central)
        self.toast_manager = ToastManager(self, palette=self.theme_manager.palette)
        self._refresh_iwara_pill()

    def _make_nav_button(self, text: str, page_index: int) -> QPushButton:
        btn = QPushButton(text)
        btn.setProperty("nav", "true")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self.switch_page(page_index))
        self._nav_buttons.append(btn)
        return btn

    def _connect_signals(self) -> None:
        self.theme_manager.theme_changed.connect(self._apply_theme)
        self.btn_theme_toggle.clicked.connect(self._on_toggle_theme)
        self.platform_switch.current_changed.connect(
            lambda _idx, key: self._on_platform_changed(key)
        )

        # Toast 通知汇聚
        for page in (
            self.explore_page,
            self.downloads_page,
            self.favorites_page,
            self.settings_page,
        ):
            page.toast_requested.connect(self.toast_manager.show)

        # 跨页面联动
        self.explore_page.author_counts_discovered.connect(
            self.favorites_page.on_author_counts_from_explore
        )
        self.explore_page.favorites_changed.connect(
            lambda _src: self.favorites_page.refresh_list()
        )
        self.favorites_page.search_author_requested.connect(
            self._on_search_author_from_favorites
        )
        self.settings_page.theme_change_requested.connect(self._on_theme_requested)
        self.settings_page.iwara_login_changed.connect(
            lambda _ok: self._refresh_iwara_pill()
        )
        self.settings_page.cache_fixed.connect(
            self.explore_page.refresh_local_status
        )

        # 下载队列状态同步到导航徽标与底部栏
        self.download_manager.queue_stats_changed.connect(self._on_queue_stats)
        self.download_manager.task_updated.connect(self._on_task_updated_footer)
        self._sig_iwara_autologin_done.connect(self._on_iwara_autologin_done)

    def _kickoff_iwara_autologin(self) -> None:
        s = self._settings_mgr.settings
        if not (s.get("iwara_email") and s.get("iwara_password")):
            return
        import threading
        from iwaratownx.core.iwara_search_engine import get_iwara_client

        def _bg_login() -> None:
            try:
                get_iwara_client()
            except Exception:
                pass
            self._sig_iwara_autologin_done.emit()

        threading.Thread(target=_bg_login, daemon=True, name="iwara-autologin").start()

    def _on_iwara_autologin_done(self) -> None:
        self._refresh_iwara_pill()
        self.settings_page.refresh_login_status()

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(
            lambda: (self.switch_page(0), self.explore_page.focus_search())
        )
        QShortcut(QKeySequence("Ctrl+1"), self).activated.connect(
            lambda: self.switch_page(0)
        )
        QShortcut(QKeySequence("Ctrl+2"), self).activated.connect(
            lambda: self.switch_page(1)
        )
        QShortcut(QKeySequence("Ctrl+3"), self).activated.connect(
            lambda: self.switch_page(2)
        )
        QShortcut(QKeySequence("Ctrl+4"), self).activated.connect(
            lambda: self.switch_page(3)
        )
        QShortcut(QKeySequence("Ctrl+D"), self).activated.connect(
            lambda: self.explore_page.download_selected()
            if self.pages_stack.currentIndex() == 0
            else None
        )

    def switch_page(self, index: int) -> None:
        self.pages_stack.setCurrentIndex(index)
        self._update_nav_active(index)
        if index == 2:
            self.favorites_page.refresh_list()
        elif index == 3:
            self.settings_page.refresh_cache_stats()
            self.settings_page.refresh_login_status()

    def _update_nav_active(self, active_idx: int) -> None:
        for idx, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", "true" if idx == active_idx else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _on_platform_changed(self, source: str) -> None:
        self._settings_mgr.settings["source"] = source
        self._settings_mgr.save()
        self._sync_source(source)
        label = "Iwara.tv" if source == "iwara" else "Hanime1.me"
        self.lbl_footer_status.setText(f"当前平台: {label}")

    def _sync_source(self, source: str) -> None:
        self.explore_page.set_source(source)
        self.favorites_page.set_source(source)
        label = "Iwara.tv" if source == "iwara" else "Hanime1.me"
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION} · {label}")

    def _on_search_author_from_favorites(self, author: str, source: str) -> None:
        if source != self.platform_switch.current_key():
            self.platform_switch.set_current_key(source, emit_signal=True)
        self.switch_page(0)
        self.explore_page.search_author(author, source=source)

    def _on_toggle_theme(self) -> None:
        palette = self.theme_manager.toggle_theme()
        self._settings_mgr.settings["theme"] = palette.name
        self._settings_mgr.save()

    def _on_theme_requested(self, theme_name: str) -> None:
        palette = self.theme_manager.set_theme(theme_name)
        self._settings_mgr.settings["theme"] = palette.name
        self._settings_mgr.save()

    def _apply_theme(self, palette: ThemePalette) -> None:
        app = QApplication.instance()
        qss = build_stylesheet(palette)
        if app is not None:
            app.setStyleSheet(qss)  # type: ignore[union-attr]
        else:
            self.setStyleSheet(qss)

        apply_win11_titlebar_theme(int(self.winId()), palette.is_dark)

        self.emblem.set_palette(palette)
        self.platform_switch.set_palette(palette)
        self.footer_progress.set_palette(palette)
        self.toast_manager.set_palette(palette)
        self.explore_page.set_palette(palette)
        self.downloads_page.set_palette(palette)
        self.favorites_page.set_palette(palette)
        self.settings_page.set_palette(palette)

        self.btn_theme_toggle.setText("☾ 深色" if palette.is_dark else "☀ 浅色")
        self._refresh_iwara_pill()

    def _refresh_iwara_pill(self) -> None:
        s = self._settings_mgr.settings
        has_creds = bool(s.get("iwara_email") and s.get("iwara_password"))
        p = self.theme_manager.palette
        if has_creds:
            self.btn_iwara_pill.setText("● Iwara 账号已配置")
            self.btn_iwara_pill.setStyleSheet(f"color: {p.success}; text-align: left;")
        else:
            self.btn_iwara_pill.setText("○ Iwara 未配置账号")
            self.btn_iwara_pill.setStyleSheet(f"color: {p.text_muted}; text-align: left;")

    def _on_queue_stats(
        self, active: int, queued: int, completed: int, failed: int
    ) -> None:
        running = active + queued
        if running > 0:
            self.btn_nav_downloads.setText(f"↓  下载队列 ({running})")
            self.btn_footer_queue.setText(f"下载中 {active} · 排队 {queued}")
            self.footer_progress.show()
        else:
            self.btn_nav_downloads.setText("↓  下载队列")
            self.btn_footer_queue.setText(
                f"已完成 {completed}" if completed > 0 else "队列空闲"
            )
            self.footer_progress.hide()

    def _on_task_updated_footer(self, _task) -> None:
        tasks = self.download_manager.tasks()
        active_tasks = [t for t in tasks if t.status.value == "downloading"]
        if active_tasks:
            avg_pct = sum(t.progress for t in active_tasks) / len(active_tasks)
            self.footer_progress.setValue(avg_pct)
            first = active_tasks[0]
            speed_part = f" ({first.speed})" if first.speed else ""
            self.lbl_footer_status.setText(
                f"正在下载: {first.title}{speed_part}"
            )
        else:
            self.lbl_footer_status.setText("就绪 · 按 Ctrl+F 快速搜索")

    def closeEvent(self, event) -> None:  # noqa: N802
        active, queued, _, _ = self.download_manager.get_stats()
        if active + queued > 0:
            reply = QMessageBox.question(
                self,
                "确认退出",
                f"当前仍有 {active + queued} 个下载任务未完成，确定要取消并退出吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.download_manager.cancel_all()

        try:
            get_cache_manager().flush()
        except Exception:
            pass
        try:
            get_browser_engine().close()
        except Exception:
            pass

        event.accept()
