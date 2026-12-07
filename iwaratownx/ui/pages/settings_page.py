"""应用设置与系统维护页面"""

from __future__ import annotations

import threading
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from iwaratownx.config.settings import (
    APP_VERSION,
    BILI_URL,
    DOWNLOAD_PATH,
    GITHUB_URL,
    HOSTNAME,
    IWARA_DOWNLOAD_PATH,
    MAX_PAGE,
    MAX_THREAD,
    QQ_GROUP_URL,
)
from iwaratownx.core import get_cache_manager, get_settings_manager
from iwaratownx.core.download_manager import DownloadManager
from iwaratownx.core.iwara_client import IwaraApiClient
from iwaratownx.core.iwara_search_engine import (
    get_iwara_client,
    peek_iwara_client,
    set_iwara_client,
)
from iwaratownx.ui.animations import SegmentedSwitch, SmoothProgressBar
from iwaratownx.ui.helpers import open_folder_in_explorer, open_url_in_browser
from iwaratownx.ui.theme import DARK_PALETTE, ThemePalette
from iwaratownx.utils import get_logger

logger = get_logger("SettingsPage")


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


class SettingsPage(QWidget):
    """设置、Iwara 账号、缓存维护与关于页面。"""

    theme_change_requested = Signal(str)
    iwara_login_changed = Signal(bool)
    cache_fixed = Signal()
    toast_requested = Signal(str, str)

    _sig_login_done = Signal(bool, str, object)
    _sig_fix_progress = Signal(int, int, str, bool)
    _sig_fix_done = Signal(int, int, bool)

    def __init__(
        self,
        download_manager: DownloadManager,
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._download_manager = download_manager
        self._palette = palette
        self._fixing_cache = False
        self._fix_cancel_event: Optional[threading.Event] = None

        self._build_ui()
        self._connect_signals()
        self.load_from_settings()

    def _make_card(self, title: str, subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        lbl_t = QLabel(title)
        lbl_t.setProperty("role", "section")
        layout.addWidget(lbl_t)
        if subtitle:
            lbl_s = QLabel(subtitle)
            lbl_s.setProperty("role", "muted")
            layout.addWidget(lbl_s)
        return card, layout

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 16)
        outer.setSpacing(12)

        # 页头
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("设置与维护")
        lbl_title.setProperty("role", "title")
        lbl_sub = QLabel("自定义界面主题、下载引擎参数、Iwara 账号及缓存修复")
        lbl_sub.setProperty("role", "muted")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        header.addLayout(title_col)
        header.addStretch()

        self.btn_save = QPushButton("保存设置")
        self.btn_save.setProperty("variant", "primary")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.btn_save)
        outer.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 8, 8)
        body_layout.setSpacing(14)

        # 1. 外观与交互
        card_ui, ui_lay = self._make_card("外观与交互", "选择 Antigravity 主题色系与网页打开方式")
        ui_grid = QGridLayout()
        ui_grid.setColumnStretch(1, 1)
        ui_grid.setVerticalSpacing(10)
        ui_grid.setHorizontalSpacing(14)

        ui_grid.addWidget(QLabel("界面主题:"), 0, 0)
        self.theme_switch = SegmentedSwitch(
            [("dark", "深色 Obsidian"), ("light", "浅色 Pearl")],
            palette=self._palette,
        )
        self.theme_switch.setFixedWidth(250)
        ui_grid.addWidget(self.theme_switch, 0, 1, alignment=Qt.AlignmentFlag.AlignLeft)

        ui_grid.addWidget(QLabel("网页打开方式:"), 1, 0)
        self.browser_switch = SegmentedSwitch(
            [("inprivate", "Edge 隐私模式"), ("default", "系统默认浏览器")],
            palette=self._palette,
        )
        self.browser_switch.setFixedWidth(250)
        ui_grid.addWidget(self.browser_switch, 1, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        ui_lay.addLayout(ui_grid)
        body_layout.addWidget(card_ui)

        # 2. 下载与平台设置
        card_dl, dl_lay = self._make_card("平台与下载配置", "配置站点地址、本地保存目录与 Iwara 优先画质")
        dl_grid = QGridLayout()
        dl_grid.setColumnStretch(1, 1)
        dl_grid.setVerticalSpacing(10)
        dl_grid.setHorizontalSpacing(12)

        dl_grid.addWidget(QLabel("Hanime1 主机:"), 0, 0)
        self.hostname_input = QLineEdit()
        dl_grid.addWidget(self.hostname_input, 0, 1, 1, 3)

        dl_grid.addWidget(QLabel("Hanime1 目录:"), 1, 0)
        self.hanime_path_input = QLineEdit()
        self.btn_browse_hanime = QPushButton("浏览")
        self.btn_open_hanime = QPushButton("打开")
        dl_grid.addWidget(self.hanime_path_input, 1, 1)
        dl_grid.addWidget(self.btn_browse_hanime, 1, 2)
        dl_grid.addWidget(self.btn_open_hanime, 1, 3)

        dl_grid.addWidget(QLabel("Iwara 目录:"), 2, 0)
        self.iwara_path_input = QLineEdit()
        self.btn_browse_iwara = QPushButton("浏览")
        self.btn_open_iwara = QPushButton("打开")
        dl_grid.addWidget(self.iwara_path_input, 2, 1)
        dl_grid.addWidget(self.btn_browse_iwara, 2, 2)
        dl_grid.addWidget(self.btn_open_iwara, 2, 3)

        dl_grid.addWidget(QLabel("Iwara 优先画质:"), 3, 0)
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["Source", "1080", "720", "480", "360"])
        self.quality_combo.setMaximumWidth(180)
        dl_grid.addWidget(self.quality_combo, 3, 1, alignment=Qt.AlignmentFlag.AlignLeft)

        dl_lay.addLayout(dl_grid)
        body_layout.addWidget(card_dl)

        # 3. 并发与搜索性能
        card_perf, perf_lay = self._make_card("并发与搜索限制", "修改最大并发下载数后立即对当前队列生效")
        perf_grid = QGridLayout()
        perf_grid.setColumnStretch(1, 1)
        perf_grid.setVerticalSpacing(10)
        perf_grid.setHorizontalSpacing(12)

        perf_grid.addWidget(QLabel("最大下载线程数:"), 0, 0)
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, 32)
        self.threads_spin.setMaximumWidth(120)
        perf_grid.addWidget(self.threads_spin, 0, 1, alignment=Qt.AlignmentFlag.AlignLeft)

        perf_grid.addWidget(QLabel("单次最大搜索页数:"), 1, 0)
        self.max_page_spin = QSpinBox()
        self.max_page_spin.setRange(1, 100)
        self.max_page_spin.setMaximumWidth(120)
        perf_grid.addWidget(self.max_page_spin, 1, 1, alignment=Qt.AlignmentFlag.AlignLeft)

        perf_lay.addLayout(perf_grid)
        body_layout.addWidget(card_perf)

        # 4. Iwara 账号登录
        card_acc, acc_lay = self._make_card("Iwara 账号管理", "异步登录，凭据仅保存在本地 data/settings.json 中")
        acc_grid = QGridLayout()
        acc_grid.setColumnStretch(1, 1)
        acc_grid.setVerticalSpacing(10)
        acc_grid.setHorizontalSpacing(12)

        acc_grid.addWidget(QLabel("邮箱 / 用户名:"), 0, 0)
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("输入 Iwara 账号邮箱")
        acc_grid.addWidget(self.email_input, 0, 1, 1, 2)

        acc_grid.addWidget(QLabel("密码:"), 1, 0)
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("输入 Iwara 密码")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_toggle_pwd = QPushButton("显示")
        self.btn_toggle_pwd.setCheckable(True)
        acc_grid.addWidget(self.password_input, 1, 1)
        acc_grid.addWidget(self.btn_toggle_pwd, 1, 2)

        acc_btn_row = QHBoxLayout()
        self.lbl_login_status = QLabel("○ 未登录")
        self.lbl_login_status.setProperty("role", "muted")
        acc_btn_row.addWidget(self.lbl_login_status)
        acc_btn_row.addStretch()

        self.btn_iwara_logout = QPushButton("退出登录")
        self.btn_iwara_logout.setProperty("variant", "danger")
        self.btn_iwara_logout.setCursor(Qt.CursorShape.PointingHandCursor)
        acc_btn_row.addWidget(self.btn_iwara_logout)

        self.btn_iwara_login = QPushButton("登录")
        self.btn_iwara_login.setProperty("variant", "primary")
        self.btn_iwara_login.setCursor(Qt.CursorShape.PointingHandCursor)
        acc_btn_row.addWidget(self.btn_iwara_login)

        acc_lay.addLayout(acc_grid)
        acc_lay.addLayout(acc_btn_row)
        body_layout.addWidget(card_acc)

        # 5. 缓存与数据维护
        card_cache, cache_lay = self._make_card(
            "缓存与数据维护", "自动修复历史异常日期与重复前缀文件名（[YYYY-MM-DD][YYYY-MM-DD]）"
        )
        cache_row = QHBoxLayout()
        self.lbl_cache_stats = QLabel("")
        self.lbl_cache_stats.setProperty("role", "muted")
        cache_row.addWidget(self.lbl_cache_stats)
        cache_row.addStretch()

        self.btn_fix_cache = QPushButton("扫描并修复缓存")
        self.btn_fix_cache.setCursor(Qt.CursorShape.PointingHandCursor)
        cache_row.addWidget(self.btn_fix_cache)
        cache_lay.addLayout(cache_row)

        self.fix_progress = SmoothProgressBar(palette=self._palette, height=6)
        self.fix_progress.hide()
        cache_lay.addWidget(self.fix_progress)
        body_layout.addWidget(card_cache)

        # 6. 关于
        card_about, about_lay = self._make_card("关于 IwaratownX")
        about_row = QHBoxLayout()
        lbl_ver = QLabel(f"版本 v{APP_VERSION} · GPL-3.0 开源协议 · 作者 Leaked翼龙")
        lbl_ver.setProperty("role", "muted")
        about_row.addWidget(lbl_ver)
        about_row.addStretch()

        btn_bili = QPushButton("作者 Bilibili")
        btn_bili.clicked.connect(lambda: open_url_in_browser(BILI_URL))
        about_row.addWidget(btn_bili)

        btn_gh = QPushButton("GitHub 仓库")
        btn_gh.clicked.connect(lambda: open_url_in_browser(GITHUB_URL))
        about_row.addWidget(btn_gh)

        btn_qq = QPushButton("交流 QQ 群")
        btn_qq.clicked.connect(lambda: open_url_in_browser(QQ_GROUP_URL))
        about_row.addWidget(btn_qq)

        about_lay.addLayout(about_row)
        body_layout.addWidget(card_about)

        body_layout.addStretch()
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

    def _connect_signals(self) -> None:
        self.btn_save.clicked.connect(self.save_settings)
        self.theme_switch.current_changed.connect(
            lambda _idx, key: self.theme_change_requested.emit(key)
        )
        self.browser_switch.current_changed.connect(self._on_browser_mode_changed)

        self.btn_browse_hanime.clicked.connect(
            lambda: self._browse_dir(self.hanime_path_input, "选择 Hanime1 下载目录")
        )
        self.btn_open_hanime.clicked.connect(
            lambda: open_folder_in_explorer(self.hanime_path_input.text().strip())
        )
        self.btn_browse_iwara.clicked.connect(
            lambda: self._browse_dir(self.iwara_path_input, "选择 Iwara 下载目录")
        )
        self.btn_open_iwara.clicked.connect(
            lambda: open_folder_in_explorer(self.iwara_path_input.text().strip())
        )

        self.btn_toggle_pwd.toggled.connect(self._on_toggle_password_echo)
        self.btn_iwara_login.clicked.connect(self._on_iwara_login)
        self.btn_iwara_logout.clicked.connect(self._on_iwara_logout)
        self.btn_fix_cache.clicked.connect(self._on_fix_cache_clicked)

        self._sig_login_done.connect(self._on_iwara_login_done)
        self._sig_fix_progress.connect(self._on_fix_progress)
        self._sig_fix_done.connect(self._on_fix_done)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.theme_switch.set_palette(palette)
        self.browser_switch.set_palette(palette)
        self.fix_progress.set_palette(palette)
        self.theme_switch.set_current_key(palette.name)
        self.refresh_login_status()

    def load_from_settings(self) -> None:
        settings = get_settings_manager().settings
        self.theme_switch.set_current_key(settings.get("theme", "dark"))
        self.browser_switch.set_current_key(
            settings.get("browser_open_mode", "inprivate")
        )
        self.hostname_input.setText(str(settings.get("hostname", HOSTNAME)))
        self.hanime_path_input.setText(str(settings.get("download_path", DOWNLOAD_PATH)))
        self.iwara_path_input.setText(
            str(settings.get("iwara_download_path", IWARA_DOWNLOAD_PATH))
        )
        quality = str(settings.get("iwara_quality", "Source"))
        q_idx = self.quality_combo.findText(quality)
        if q_idx >= 0:
            self.quality_combo.setCurrentIndex(q_idx)

        self.threads_spin.setValue(int(settings.get("max_threads", MAX_THREAD)))
        self.max_page_spin.setValue(int(settings.get("max_page", MAX_PAGE)))
        self.email_input.setText(str(settings.get("iwara_email", "")))
        self.password_input.setText(str(settings.get("iwara_password", "")))

        self.refresh_cache_stats()
        self.refresh_login_status()

    def refresh_cache_stats(self) -> None:
        cm = get_cache_manager()
        self.lbl_cache_stats.setText(
            f"当前已缓存 {cm.entry_count} 条视频记录 · 占用 {_format_size(cm.cache_file_size_bytes())}"
        )

    def refresh_login_status(self) -> None:
        settings = get_settings_manager().settings
        has_creds = bool(settings.get("iwara_email") and settings.get("iwara_password"))
        client = peek_iwara_client()
        logged_in = bool(client and client.token)

        if logged_in:
            self.lbl_login_status.setText("● 已登录 Iwara")
            self.lbl_login_status.setStyleSheet(
                f"color: {self._palette.success}; font-weight: 600;"
            )
            self.btn_iwara_logout.setEnabled(True)
        elif has_creds:
            self.lbl_login_status.setText("◐ 已保存账号（待验证/自动登录）")
            self.lbl_login_status.setStyleSheet(f"color: {self._palette.warning};")
            self.btn_iwara_logout.setEnabled(True)
        else:
            self.lbl_login_status.setText("○ 未登录")
            self.lbl_login_status.setStyleSheet(f"color: {self._palette.text_muted};")
            self.btn_iwara_logout.setEnabled(False)

    def _on_browser_mode_changed(self, _idx: int, mode: str) -> None:
        mgr = get_settings_manager()
        mgr.settings["browser_open_mode"] = mode
        mgr.save()

    def _browse_dir(self, target_input: QLineEdit, title: str) -> None:
        directory = QFileDialog.getExistingDirectory(self, title, target_input.text())
        if directory:
            target_input.setText(directory)

    def _on_toggle_password_echo(self, checked: bool) -> None:
        self.password_input.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.btn_toggle_pwd.setText("隐藏" if checked else "显示")

    def save_settings(self) -> None:
        mgr = get_settings_manager()
        s = mgr.settings
        s["hostname"] = self.hostname_input.text().strip() or HOSTNAME
        s["download_path"] = self.hanime_path_input.text().strip() or DOWNLOAD_PATH
        s["iwara_download_path"] = (
            self.iwara_path_input.text().strip() or IWARA_DOWNLOAD_PATH
        )
        s["iwara_quality"] = self.quality_combo.currentText()
        s["max_threads"] = self.threads_spin.value()
        s["max_page"] = self.max_page_spin.value()
        s["browser_open_mode"] = self.browser_switch.current_key()
        s["theme"] = self.theme_switch.current_key()
        mgr.save()

        self._download_manager.set_max_threads(s["max_threads"])
        self.toast_requested.emit("设置已保存并立即生效", "success")

    def _on_iwara_login(self) -> None:
        email = self.email_input.text().strip()
        password = self.password_input.text()
        if not email or not password:
            self.toast_requested.emit("请填写 Iwara 邮箱和密码", "warning")
            return

        self.btn_iwara_login.setEnabled(False)
        self.btn_iwara_login.setText("登录中...")
        self.lbl_login_status.setText("◐ 正在连接 Iwara API...")

        def _login_worker() -> None:
            client = IwaraApiClient(email, password)
            ok, msg = client.login()
            self._sig_login_done.emit(ok, msg, client if ok else None)

        threading.Thread(target=_login_worker, daemon=True, name="iwara-login").start()

    def _on_iwara_login_done(self, ok: bool, msg: str, client_obj: object) -> None:
        self.btn_iwara_login.setEnabled(True)
        self.btn_iwara_login.setText("登录")

        if ok and isinstance(client_obj, IwaraApiClient):
            mgr = get_settings_manager()
            mgr.settings["iwara_email"] = self.email_input.text().strip()
            mgr.settings["iwara_password"] = self.password_input.text()
            mgr.save()
            set_iwara_client(client_obj)
            self.refresh_login_status()
            self.iwara_login_changed.emit(True)
            self.toast_requested.emit("Iwara 登录成功，凭据已保存", "success")
        else:
            self.refresh_login_status()
            self.toast_requested.emit(f"Iwara 登录失败: {msg}", "error")

    def _on_iwara_logout(self) -> None:
        mgr = get_settings_manager()
        mgr.settings["iwara_email"] = ""
        mgr.settings["iwara_password"] = ""
        mgr.save()

        client = get_iwara_client()
        client.logout()
        set_iwara_client(None)

        self.email_input.clear()
        self.password_input.clear()
        self.refresh_login_status()
        self.iwara_login_changed.emit(False)
        self.toast_requested.emit("已退出 Iwara 登录（立即生效）", "info")

    def _on_fix_cache_clicked(self) -> None:
        if self._fixing_cache:
            if self._fix_cancel_event:
                self._fix_cancel_event.set()
            self.btn_fix_cache.setEnabled(False)
            self.btn_fix_cache.setText("正在取消...")
            return

        cm = get_cache_manager()
        invalid = cm.find_invalid_dates()
        if not invalid:
            self.toast_requested.emit("缓存状态良好，未发现日期或文件名异常", "success")
            return

        self._fixing_cache = True
        self._fix_cancel_event = threading.Event()
        self.btn_fix_cache.setText(f"取消修复 (共 {len(invalid)} 条)")
        self.btn_fix_cache.setProperty("variant", "danger")
        self.btn_fix_cache.style().unpolish(self.btn_fix_cache)
        self.btn_fix_cache.style().polish(self.btn_fix_cache)

        self.fix_progress.show()
        self.fix_progress.setValue(0.0)

        cancel_evt = self._fix_cancel_event

        def _worker() -> None:
            ok_cnt, fail_cnt = cm.fix_invalid_dates(
                progress_callback=lambda cur, tot, url, ok: self._sig_fix_progress.emit(
                    cur, tot, url, ok
                ),
                cancel_event=cancel_evt,
            )
            self._sig_fix_done.emit(ok_cnt, fail_cnt, cancel_evt.is_set())

        threading.Thread(target=_worker, daemon=True, name="cache-fix").start()

    def _on_fix_progress(
        self, current: int, total: int, _url: str, _ok: bool
    ) -> None:
        pct = (current * 100.0 / total) if total > 0 else 100.0
        self.fix_progress.setValue(pct)
        self.lbl_cache_stats.setText(f"正在修复缓存 [{current}/{total}]...")

    def _on_fix_done(
        self, success_count: int, fail_count: int, cancelled: bool
    ) -> None:
        self._fixing_cache = False
        self._fix_cancel_event = None
        self.fix_progress.hide()

        self.btn_fix_cache.setEnabled(True)
        self.btn_fix_cache.setText("扫描并修复缓存")
        self.btn_fix_cache.setProperty("variant", "")
        self.btn_fix_cache.style().unpolish(self.btn_fix_cache)
        self.btn_fix_cache.style().polish(self.btn_fix_cache)

        self.refresh_cache_stats()
        self.cache_fixed.emit()

        if cancelled:
            self.toast_requested.emit(
                f"修复已取消（已修复 {success_count} 条）", "info"
            )
        else:
            self.toast_requested.emit(
                f"缓存修复完成：成功 {success_count}，失败 {fail_count}",
                "success" if fail_count == 0 else "warning",
            )
