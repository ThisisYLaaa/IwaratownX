"""探索与搜索页面（Antigravity 主工作台）"""

from __future__ import annotations

import threading
from typing import Dict, List, Optional, Union

from PySide6.QtCore import QStringListModel, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QCompleter,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QStackedWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from iwaratownx.core import get_search_engine, get_settings_manager
from iwaratownx.core.download_manager import DownloadManager, DownloadTask
from iwaratownx.models.video import VideoHanime1, VideoIwara
from iwaratownx.ui.animations import SegmentedSwitch, SmoothProgressBar, ToggleSwitch
from iwaratownx.ui.helpers import open_folder_in_explorer, open_url_in_browser
from iwaratownx.ui.theme import DARK_PALETTE, ThemePalette
from iwaratownx.ui.widgets.video_table import (
    COL_AUTHOR,
    COL_DATE,
    COL_DURATION,
    COL_POPULARITY,
    COL_STATUS,
    COL_TITLE,
    ROLE_VIDEO,
    VideoFilterProxyModel,
    VideoStatusDelegate,
    VideoTableModel,
)
from iwaratownx.utils import get_logger

logger = get_logger("ExplorePage")
AnyVideo = Union[VideoHanime1, VideoIwara]


class ExplorePage(QWidget):
    """视频搜索、本地筛选与一键入队页面。"""

    toast_requested = Signal(str, str)  # message, level
    author_counts_discovered = Signal(str, dict)  # source, {author: undownloaded_count}
    favorites_changed = Signal(str)  # source

    def __init__(
        self,
        download_manager: DownloadManager,
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._download_manager = download_manager
        self._palette = palette
        self._current_source: str = get_settings_manager().settings.get(
            "source", "hanime1"
        )
        self._platform_results: Dict[str, List[AnyVideo]] = {
            "hanime1": [],
            "iwara": [],
        }
        self._platform_queries: Dict[str, str] = {
            "hanime1": "",
            "iwara": "",
        }
        self._search_cancel_event: Optional[threading.Event] = None
        self._is_searching: bool = False
        self._syncing_sort: bool = False

        self._build_ui()
        self._connect_signals()
        self.set_source(self._current_source)

    # 内部跨线程信号
    _sig_search_progress = Signal(int, int, int)
    _sig_search_finished = Signal(str, list, bool, str)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(14)

        # 顶部标题与提示
        header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.lbl_title = QLabel("探索视频")
        self.lbl_title.setProperty("role", "title")
        self.lbl_subtitle = QLabel("输入作者名或关键词，跨平台检索并一键高速下载")
        self.lbl_subtitle.setProperty("role", "muted")
        title_col.addWidget(self.lbl_title)
        title_col.addWidget(self.lbl_subtitle)
        header_row.addLayout(title_col)
        header_row.addStretch()

        self.sort_combo = QComboBox()
        self.sort_combo.setMinimumWidth(176)
        self.sort_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sort_combo.setToolTip("选择列表排序方式，默认保持站点「最新上市」原始顺序")
        for key, label in (
            ("default", "默认排序（最新上市）"),
            ("date_desc", "发布日期（新→旧）"),
            ("date_asc", "发布日期（旧→新）"),
            ("status_asc", "状态（未下载优先）"),
            ("pop_desc", "热度（高→低）"),
            ("dur_desc", "时长（长→短）"),
        ):
            self.sort_combo.addItem(label, key)
        header_row.addWidget(self.sort_combo)

        self.lbl_result_badge = QLabel("0 个结果")
        self.lbl_result_badge.setProperty("role", "pill")
        header_row.addWidget(self.lbl_result_badge)
        root.addLayout(header_row)

        # 搜索胶囊卡片
        self.search_capsule = QFrame()
        self.search_capsule.setObjectName("SearchCapsule")
        cap_layout = QVBoxLayout(self.search_capsule)
        cap_layout.setContentsMargins(16, 10, 12, 10)
        cap_layout.setSpacing(8)

        search_row = QHBoxLayout()
        search_row.setSpacing(10)

        self.lbl_search_icon = QLabel("⌕")
        self.lbl_search_icon.setStyleSheet("font-size: 16px; font-weight: 600;")
        search_row.addWidget(self.lbl_search_icon)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("搜索作者名或视频关键词，按 Enter 开始...")
        self.search_input.setClearButtonEnabled(True)
        self._history_model = QStringListModel(
            get_settings_manager().settings.get("search_history", []), self
        )
        completer = QCompleter(self._history_model, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.search_input.setCompleter(completer)
        search_row.addWidget(self.search_input, 1)

        self.strict_toggle = ToggleSwitch("严格搜索", checked=True, palette=self._palette)
        self.strict_toggle.setToolTip(
            "Hanime1：将关键词包装为 [关键词] 精确匹配作者；Iwara：先匹配作者再拉取全部作品"
        )
        search_row.addWidget(self.strict_toggle)

        self.btn_search = QPushButton("搜索")
        self.btn_search.setProperty("variant", "primary")
        self.btn_search.setMinimumWidth(92)
        self.btn_search.setCursor(Qt.CursorShape.PointingHandCursor)
        search_row.addWidget(self.btn_search)

        cap_layout.addLayout(search_row)

        self.search_progress = SmoothProgressBar(palette=self._palette, height=4)
        self.search_progress.hide()
        cap_layout.addWidget(self.search_progress)

        root.addWidget(self.search_capsule)

        # 本地筛选 & 操作工具栏
        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("筛选标题/作者...")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.setMinimumWidth(145)
        self.filter_input.setMaximumWidth(220)
        action_row.addWidget(self.filter_input)

        self.status_filter = SegmentedSwitch(
            [("all", "全部"), ("undownloaded", "未下载"), ("downloaded", "已下载")],
            palette=self._palette,
        )
        self.status_filter.setFixedWidth(228)
        action_row.addWidget(self.status_filter)

        action_row.addStretch()

        self.btn_toggle_favor = QPushButton("☆ 收藏作者")
        self.btn_toggle_favor.setCursor(Qt.CursorShape.PointingHandCursor)
        action_row.addWidget(self.btn_toggle_favor)

        self.btn_author_page = QPushButton("作者主页")
        self.btn_author_page.setCursor(Qt.CursorShape.PointingHandCursor)
        action_row.addWidget(self.btn_author_page)

        self.btn_open_folder = QPushButton("本地目录")
        self.btn_open_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        action_row.addWidget(self.btn_open_folder)

        self.btn_download_undownloaded = QPushButton("下载未下载")
        self.btn_download_undownloaded.setCursor(Qt.CursorShape.PointingHandCursor)
        action_row.addWidget(self.btn_download_undownloaded)

        self.btn_download_selected = QPushButton("下载选中")
        self.btn_download_selected.setProperty("variant", "primary")
        self.btn_download_selected.setCursor(Qt.CursorShape.PointingHandCursor)
        action_row.addWidget(self.btn_download_selected)

        root.addLayout(action_row)

        # 内容区：空状态卡片 vs 视频表格
        self.content_stack = QStackedWidget()

        self.empty_card = QFrame()
        self.empty_card.setObjectName("Card")
        empty_layout = QVBoxLayout(self.empty_card)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(10)
        lbl_empty_icon = QLabel("✦")
        lbl_empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_empty_icon.setStyleSheet("font-size: 38px;")
        self.lbl_empty_title = QLabel("输入关键词开始探索")
        self.lbl_empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty_title.setProperty("role", "section")
        self.lbl_empty_desc = QLabel(
            "支持 Ctrl/Shift 多选下载、双击视频打开详情页、右键快捷操作\n"
            "也可以在左侧「收藏夹」双击常看作者一键检索"
        )
        self.lbl_empty_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty_desc.setProperty("role", "muted")
        empty_layout.addWidget(lbl_empty_icon)
        empty_layout.addWidget(self.lbl_empty_title)
        empty_layout.addWidget(self.lbl_empty_desc)
        self.content_stack.addWidget(self.empty_card)

        # 表格视图
        self.table_model = VideoTableModel(self)
        self.proxy_model = VideoFilterProxyModel(self)
        self.proxy_model.setSourceModel(self.table_model)
        self.status_delegate = VideoStatusDelegate(self._palette, self)

        self.table_view = QTableView()
        self.table_view.setModel(self.proxy_model)
        self.table_view.setItemDelegateForColumn(COL_STATUS, self.status_delegate)
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setSortingEnabled(True)
        self.table_view.setShowGrid(False)
        self.table_view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table_view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table_view.verticalHeader().setVisible(False)
        self.table_view.verticalHeader().setMinimumSectionSize(28)
        self.table_view.verticalHeader().setDefaultSectionSize(30)
        self.table_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        header = self.table_view.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        header.setSortIndicatorShown(False)
        self.proxy_model.sort(-1)
        header.setSectionResizeMode(COL_DATE, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_TITLE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_AUTHOR, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_DURATION, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_POPULARITY, QHeaderView.ResizeMode.Fixed)
        self.table_view.setColumnWidth(COL_DATE, 108)
        self.table_view.setColumnWidth(COL_AUTHOR, 155)
        self.table_view.setColumnWidth(COL_STATUS, 106)
        self.table_view.setColumnWidth(COL_DURATION, 76)
        self.table_view.setColumnWidth(COL_POPULARITY, 118)

        self.content_stack.addWidget(self.table_view)
        root.addWidget(self.content_stack, 1)

    def _connect_signals(self) -> None:
        self.btn_search.clicked.connect(self._on_search_button_clicked)
        self.search_input.returnPressed.connect(self.start_search)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_combo_changed)
        self.table_view.horizontalHeader().sortIndicatorChanged.connect(
            self._on_header_sort_changed
        )
        self.filter_input.textChanged.connect(self.proxy_model.set_filter_text)
        self.status_filter.current_changed.connect(
            lambda _idx, key: self.proxy_model.set_status_filter(key)
        )
        self.btn_download_selected.clicked.connect(self.download_selected)
        self.btn_download_undownloaded.clicked.connect(self.download_undownloaded)
        self.btn_toggle_favor.clicked.connect(self._on_toggle_favorite)
        self.btn_author_page.clicked.connect(self._on_open_author_page)
        self.btn_open_folder.clicked.connect(self._on_open_local_folder)

        self.table_view.doubleClicked.connect(self._on_row_double_clicked)
        self.table_view.customContextMenuRequested.connect(self._on_context_menu)
        self.table_view.selectionModel().selectionChanged.connect(
            self._update_selection_buttons
        )

        self._sig_search_progress.connect(self._on_search_progress)
        self._sig_search_finished.connect(self._on_search_finished)

        self._download_manager.task_added.connect(self._on_task_changed)
        self._download_manager.task_updated.connect(self._on_task_changed)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.strict_toggle.set_palette(palette)
        self.status_filter.set_palette(palette)
        self.search_progress.set_palette(palette)
        self.status_delegate.set_palette(palette)
        self.table_view.viewport().update()

    def set_source(self, source: str) -> None:
        """切换平台并无损恢复该平台在当前会话中的搜索结果。"""
        if self._current_source in self._platform_queries:
            self._platform_queries[self._current_source] = self.search_input.text()

        self._current_source = source
        is_iwara = source == "iwara"
        self.lbl_title.setText(
            "探索视频 · Iwara.tv" if is_iwara else "探索视频 · Hanime1.me"
        )
        self.strict_toggle.setText("作者搜索" if is_iwara else "严格搜索")
        self.search_input.setText(self._platform_queries.get(source, ""))

        videos = self._platform_results.get(source, [])
        self._populate_table(videos)
        self._update_favorite_button_state()

    def focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def search_author(self, author: str, source: Optional[str] = None) -> None:
        """供收藏夹双击跳转调用：聚焦目标平台并执行严格作者搜索。"""
        if source and source != self._current_source:
            self.set_source(source)
        self.search_input.setText(author)
        self.strict_toggle.setChecked(True)
        self.start_search()

    def _on_search_button_clicked(self) -> None:
        if self._is_searching:
            if self._search_cancel_event:
                self._search_cancel_event.set()
            self.btn_search.setEnabled(False)
            self.btn_search.setText("取消中...")
        else:
            self.start_search()

    def start_search(self) -> None:
        """触发异步搜索，绝不阻塞 UI 线程。"""
        if self._is_searching:
            return
        keyword = self.search_input.text().strip()
        if not keyword:
            self.toast_requested.emit("请输入搜索关键词", "warning")
            self.search_input.setFocus()
            return

        source = self._current_source
        strict = self.strict_toggle.isChecked()
        self._platform_queries[source] = keyword

        history = get_settings_manager().add_search_history(keyword)
        self._history_model.setStringList(history)

        self._is_searching = True
        self._search_cancel_event = threading.Event()
        self.btn_search.setText("取消")
        self.btn_search.setProperty("variant", "danger")
        self.btn_search.style().unpolish(self.btn_search)
        self.btn_search.style().polish(self.btn_search)

        self.search_progress.show()
        self.search_progress.setIndeterminate(True)
        self.lbl_subtitle.setText(f"正在检索「{keyword}」...")

        cancel_evt = self._search_cancel_event

        def _worker() -> None:
            try:
                engine = get_search_engine(source)
                results = engine.search_video(
                    keyword,
                    strict=strict,
                    progress_callback=lambda cur, mx, total: self._sig_search_progress.emit(
                        cur, mx, total
                    ),
                    cancel_event=cancel_evt,
                )
                self._sig_search_finished.emit(
                    source, results, cancel_evt.is_set(), ""
                )
            except Exception as e:
                logger.error(f"搜索异常: {e}")
                self._sig_search_finished.emit(source, [], False, str(e))

        threading.Thread(target=_worker, daemon=True, name="search-worker").start()

    def _on_search_progress(self, page: int, max_page: int, found: int) -> None:
        self.lbl_subtitle.setText(f"正在抓取第 {page}/{max_page} 页 · 已找到 {found} 个视频")

    def _on_search_finished(
        self, source: str, results: list, cancelled: bool, error: str
    ) -> None:
        self._is_searching = False
        self._search_cancel_event = None
        self.search_progress.setIndeterminate(False)
        self.search_progress.hide()

        self.btn_search.setEnabled(True)
        self.btn_search.setText("搜索")
        self.btn_search.setProperty("variant", "primary")
        self.btn_search.style().unpolish(self.btn_search)
        self.btn_search.style().polish(self.btn_search)

        if error:
            self.lbl_subtitle.setText("搜索出错，请查看日志或检查网络连接")
            self.toast_requested.emit(f"搜索失败: {error}", "error")
            return

        self._platform_results[source] = results
        if source == self._current_source:
            self._populate_table(results)

        if cancelled:
            self.lbl_subtitle.setText(f"搜索已中止 · 保留已获取的 {len(results)} 个结果")
            self.toast_requested.emit(f"搜索已取消（已保留 {len(results)} 条结果）", "info")
        elif not results:
            self.lbl_subtitle.setText("未找到匹配的视频结果")
            self.toast_requested.emit("未找到相关视频", "warning")
        else:
            self.lbl_subtitle.setText(f"搜索完成 · 共找到 {len(results)} 个视频")
            self.toast_requested.emit(f"找到 {len(results)} 个视频", "success")

        self._emit_favor_counts(source, results)

    def _populate_table(self, videos: List[AnyVideo]) -> None:
        task_map: Dict[str, DownloadTask] = {}
        for v in videos:
            t = self._download_manager.get_task_by_url(v.direct_url)
            if t is not None:
                task_map[v.direct_url] = t

        self.table_model.set_videos(videos, task_map=task_map)
        self._apply_sort_mode(self.sort_combo.currentData() or "default")
        self.content_stack.setCurrentIndex(1 if videos else 0)
        self._refresh_summary_pills()
        self._update_selection_buttons()
        self._update_favorite_button_state()

    def _on_sort_combo_changed(self, _index: int) -> None:
        if self._syncing_sort:
            return
        self._apply_sort_mode(self.sort_combo.currentData() or "default")

    def _on_header_sort_changed(self, logical_index: int, order: Qt.SortOrder) -> None:
        if self._syncing_sort or logical_index < 0:
            return
        self._syncing_sort = True
        try:
            self.table_view.horizontalHeader().setSortIndicatorShown(True)
            preset_map = {
                (COL_DATE, Qt.SortOrder.DescendingOrder): "date_desc",
                (COL_DATE, Qt.SortOrder.AscendingOrder): "date_asc",
                (COL_STATUS, Qt.SortOrder.AscendingOrder): "status_asc",
                (COL_POPULARITY, Qt.SortOrder.DescendingOrder): "pop_desc",
                (COL_DURATION, Qt.SortOrder.DescendingOrder): "dur_desc",
            }
            matched = preset_map.get((logical_index, order))
            if matched:
                idx = self.sort_combo.findData(matched)
                if idx >= 0:
                    self.sort_combo.setCurrentIndex(idx)
        finally:
            self._syncing_sort = False

    def _apply_sort_mode(self, mode_key: str) -> None:
        header = self.table_view.horizontalHeader()
        self._syncing_sort = True
        try:
            if mode_key == "default":
                header.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
                header.setSortIndicatorShown(False)
                self.proxy_model.sort(-1)
                return

            mode_map = {
                "date_desc": (COL_DATE, Qt.SortOrder.DescendingOrder),
                "date_asc": (COL_DATE, Qt.SortOrder.AscendingOrder),
                "status_asc": (COL_STATUS, Qt.SortOrder.AscendingOrder),
                "pop_desc": (COL_POPULARITY, Qt.SortOrder.DescendingOrder),
                "dur_desc": (COL_DURATION, Qt.SortOrder.DescendingOrder),
            }
            col, order = mode_map.get(
                mode_key, (COL_DATE, Qt.SortOrder.DescendingOrder)
            )
            header.setSortIndicatorShown(True)
            self.table_view.sortByColumn(col, order)
        finally:
            self._syncing_sort = False

    def _refresh_summary_pills(self) -> None:
        total, undownloaded, downloaded = self.table_model.counts_summary()
        self.lbl_result_badge.setText(f"{total} 个结果")
        self.status_filter.set_items(
            [
                ("all", f"全部 {total}"),
                ("undownloaded", f"未下载 {undownloaded}"),
                ("downloaded", f"已下载 {downloaded}"),
            ]
        )
        self.btn_download_undownloaded.setText(
            f"下载未下载 ({undownloaded})" if undownloaded > 0 else "下载未下载"
        )
        self.btn_download_undownloaded.setEnabled(undownloaded > 0)

    def _selected_videos(self) -> List[AnyVideo]:
        sel = self.table_view.selectionModel().selectedRows()
        videos: List[AnyVideo] = []
        for proxy_idx in sel:
            v = proxy_idx.data(ROLE_VIDEO)
            if v is not None:
                videos.append(v)
        return videos

    def _update_selection_buttons(self) -> None:
        count = len(self._selected_videos())
        self.btn_download_selected.setText(
            f"下载选中 ({count})" if count > 0 else "下载选中"
        )
        self.btn_download_selected.setEnabled(count > 0)
        self._update_favorite_button_state()

    def _primary_author(self) -> str:
        selected = self._selected_videos()
        if selected:
            return selected[0].author
        videos = self.table_model.videos()
        if videos:
            return videos[0].author
        return ""

    def _update_favorite_button_state(self) -> None:
        author = self._primary_author()
        if not author:
            self.btn_toggle_favor.setText("☆ 收藏作者")
            self.btn_toggle_favor.setToolTip("")
            self.btn_toggle_favor.setEnabled(False)
            return
        self.btn_toggle_favor.setEnabled(True)
        is_fav = get_settings_manager().is_favorite(self._current_source, author)
        self.btn_toggle_favor.setText("★ 已收藏" if is_fav else "☆ 收藏作者")
        self.btn_toggle_favor.setToolTip(f"当前作者: {author}")

    def _on_toggle_favorite(self) -> None:
        author = self._primary_author()
        if not author:
            return
        now_fav = get_settings_manager().toggle_favorite(self._current_source, author)
        self._update_favorite_button_state()
        self.favorites_changed.emit(self._current_source)
        self.toast_requested.emit(
            f"已收藏作者「{author}」" if now_fav else f"已取消收藏「{author}」",
            "success" if now_fav else "info",
        )

    def download_selected(self) -> None:
        videos = self._selected_videos()
        if not videos:
            self.toast_requested.emit("请先选中至少一个视频", "warning")
            return
        added = self._download_manager.enqueue(videos)
        if added:
            self.toast_requested.emit(f"已将 {len(added)} 个视频加入下载队列", "success")
        else:
            self.toast_requested.emit("选中的视频已在下载队列中", "info")

    def download_undownloaded(self) -> None:
        videos = self.table_model.undownloaded_videos()
        if not videos:
            self.toast_requested.emit("当前列表视频已全部下载", "info")
            return
        added = self._download_manager.enqueue(videos)
        self.toast_requested.emit(f"已将 {len(added)} 个未下载视频加入队列", "success")

    def _on_task_changed(self, task: DownloadTask) -> None:
        self.table_model.update_video_status(task.direct_url, task=task)
        self._refresh_summary_pills()

    def refresh_local_status(self) -> None:
        self.table_model.refresh_downloaded_flags()
        self._refresh_summary_pills()

    def _on_open_author_page(self) -> None:
        videos = self._selected_videos() or self.table_model.videos()
        if not videos:
            self.toast_requested.emit("请先搜索或选中视频", "warning")
            return
        ok, msg = open_url_in_browser(videos[0].parent_url)
        if not ok:
            self.toast_requested.emit(msg, "warning")

    def _on_open_local_folder(self) -> None:
        videos = self._selected_videos() or self.table_model.videos()
        if not videos:
            self.toast_requested.emit("请先搜索或选中视频", "warning")
            return
        ok, msg = open_folder_in_explorer(videos[0].download_path)
        if not ok:
            self.toast_requested.emit(msg, "warning")

    def _on_row_double_clicked(self, proxy_index) -> None:
        video: Optional[AnyVideo] = proxy_index.data(ROLE_VIDEO)
        if video:
            ok, msg = open_url_in_browser(video.direct_url)
            if not ok:
                self.toast_requested.emit(msg, "warning")

    def _on_context_menu(self, pos) -> None:
        idx = self.table_view.indexAt(pos)
        if not idx.isValid():
            return
        video: Optional[AnyVideo] = idx.data(ROLE_VIDEO)
        if video is None:
            return

        selected = self._selected_videos() or [video]
        menu = QMenu(self)

        act_dl = QAction(f"下载选中 ({len(selected)})", menu)
        act_dl.triggered.connect(lambda: self._download_manager.enqueue(selected))
        menu.addAction(act_dl)

        act_open_video = QAction("在浏览器中打开视频页", menu)
        act_open_video.triggered.connect(lambda: open_url_in_browser(video.direct_url))
        menu.addAction(act_open_video)

        act_open_author = QAction(f"打开作者主页 ({video.author})", menu)
        act_open_author.triggered.connect(lambda: open_url_in_browser(video.parent_url))
        menu.addAction(act_open_author)

        act_folder = QAction("打开本地下载文件夹", menu)
        act_folder.triggered.connect(
            lambda: open_folder_in_explorer(video.download_path)
        )
        menu.addAction(act_folder)

        menu.addSeparator()

        is_fav = get_settings_manager().is_favorite(self._current_source, video.author)
        act_fav = QAction(
            f"取消收藏作者「{video.author}」" if is_fav else f"收藏作者「{video.author}」",
            menu,
        )

        def _toggle_row_fav() -> None:
            now_fav = get_settings_manager().toggle_favorite(
                self._current_source, video.author
            )
            self._update_favorite_button_state()
            self.favorites_changed.emit(self._current_source)
            self.toast_requested.emit(
                f"已收藏「{video.author}」" if now_fav else f"已取消收藏「{video.author}」",
                "success" if now_fav else "info",
            )

        act_fav.triggered.connect(_toggle_row_fav)
        menu.addAction(act_fav)

        menu.addSeparator()

        act_copy_url = QAction("复制视频链接", menu)
        act_copy_url.triggered.connect(
            lambda: (
                QApplication.clipboard().setText(video.direct_url),
                self.toast_requested.emit("已复制视频链接", "info"),
            )
        )
        menu.addAction(act_copy_url)

        act_copy_title = QAction("复制视频标题", menu)
        act_copy_title.triggered.connect(
            lambda: (
                QApplication.clipboard().setText(video.title),
                self.toast_requested.emit("已复制视频标题", "info"),
            )
        )
        menu.addAction(act_copy_title)

        menu.exec(self.table_view.viewport().mapToGlobal(pos))

    def _emit_favor_counts(self, source: str, videos: List[AnyVideo]) -> None:
        fav_authors = set(get_settings_manager().get_favorites(source))
        if not fav_authors or not videos:
            return
        from iwaratownx.models.video import check_downloaded_batch

        dl_map = check_downloaded_batch(videos)
        counts: Dict[str, int] = {}
        for v in videos:
            if v.author in fav_authors and not dl_map.get(v.direct_url, False):
                counts[v.author] = counts.get(v.author, 0) + 1
        if counts:
            self.author_counts_discovered.emit(source, counts)
