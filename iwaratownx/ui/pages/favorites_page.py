"""收藏夹管理页面（支持多平台收藏、并发检查未下载与批量编辑）"""

from __future__ import annotations

import threading
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from iwaratownx.core import (
    get_data_manager,
    get_search_engine,
    get_settings_manager,
)
from iwaratownx.models.video import check_downloaded_batch
from iwaratownx.ui.animations import SegmentedSwitch, SmoothProgressBar
from iwaratownx.ui.theme import DARK_PALETTE, ThemePalette
from iwaratownx.utils import get_logger

logger = get_logger("FavoritesPage")


class EditFavoritesDialog(QDialog):
    """批量文本编辑收藏作者弹窗。"""

    def __init__(
        self,
        authors: List[str],
        source: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        label = "Iwara.tv" if source == "iwara" else "Hanime1.me"
        self.setWindowTitle(f"批量编辑收藏夹 · {label}")
        self.resize(520, 560)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        lbl_hint = QLabel("每行输入一个作者名，保存时将自动去重并排序：")
        lbl_hint.setProperty("role", "muted")
        layout.addWidget(lbl_hint)

        self.editor = QTextEdit()
        self.editor.setPlainText("\n".join(authors))
        layout.addWidget(self.editor, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        btn_save = QPushButton("保存")
        btn_save.setProperty("variant", "primary")
        btn_save.clicked.connect(self.accept)
        btn_row.addWidget(btn_save)

        layout.addLayout(btn_row)

    def get_authors(self) -> List[str]:
        return [
            line.strip()
            for line in self.editor.toPlainText().splitlines()
            if line.strip()
        ]


class FavoritesPage(QWidget):
    """收藏作者管理与批量查新页面。"""

    search_author_requested = Signal(str, str)  # author, source
    toast_requested = Signal(str, str)

    _sig_batch_item = Signal(str, int, int, int)  # author, undownloaded, done, total
    _sig_batch_finished = Signal(bool)  # cancelled

    def __init__(
        self,
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._source: str = get_settings_manager().settings.get("source", "hanime1")
        self._favor_counts: Dict[str, int] = (
            get_settings_manager().load_favor_counts()
        )
        self._checking: bool = False
        self._cancel_event: Optional[threading.Event] = None

        self._build_ui()
        self._connect_signals()
        self.refresh_list()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(14)

        # 标题行
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("作者收藏夹")
        lbl_title.setProperty("role", "title")
        self.lbl_sub = QLabel("双击任意作者即可一键搜索，支持并发批量统计未下载数量")
        self.lbl_sub.setProperty("role", "muted")
        title_col.addWidget(lbl_title)
        title_col.addWidget(self.lbl_sub)
        header.addLayout(title_col)
        header.addStretch()

        self.source_switch = SegmentedSwitch(
            [("hanime1", "Hanime1"), ("iwara", "Iwara")],
            palette=self._palette,
        )
        self.source_switch.setFixedWidth(188)
        self.source_switch.set_current_key(self._source)
        header.addWidget(self.source_switch)
        root.addLayout(header)

        # 工具胶囊卡片
        toolbar_card = QFrame()
        toolbar_card.setObjectName("Card")
        tb_layout = QVBoxLayout(toolbar_card)
        tb_layout.setContentsMargins(14, 12, 14, 12)
        tb_layout.setSpacing(10)

        row = QHBoxLayout()
        row.setSpacing(8)

        self.add_input = QLineEdit()
        self.add_input.setPlaceholderText("输入作者名快速添加到收藏...")
        self.add_input.setClearButtonEnabled(True)
        row.addWidget(self.add_input, 1)

        self.btn_add = QPushButton("添加作者")
        self.btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.btn_add)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("筛选作者...")
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.setMaximumWidth(200)
        row.addWidget(self.filter_input)

        self.btn_edit = QPushButton("批量编辑")
        self.btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.btn_edit)

        self.btn_batch_check = QPushButton("批量检查未下载")
        self.btn_batch_check.setProperty("variant", "primary")
        self.btn_batch_check.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.btn_batch_check)

        tb_layout.addLayout(row)

        self.batch_progress = SmoothProgressBar(palette=self._palette, height=5)
        self.batch_progress.hide()
        tb_layout.addWidget(self.batch_progress)

        root.addWidget(toolbar_card)

        # 作者列表表格
        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["作者名称", "未下载数量", "操作"])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setMinimumSectionSize(28)
        self.table.verticalHeader().setDefaultSectionSize(30)

        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 144)

        root.addWidget(self.table, 1)

    def _connect_signals(self) -> None:
        self.source_switch.current_changed.connect(self._on_source_switched)
        self.btn_add.clicked.connect(self._on_add_author)
        self.add_input.returnPressed.connect(self._on_add_author)
        self.filter_input.textChanged.connect(lambda _t: self.refresh_list())
        self.btn_edit.clicked.connect(self._on_edit_batch)
        self.btn_batch_check.clicked.connect(self._on_batch_check_clicked)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)

        self._sig_batch_item.connect(self._on_batch_item)
        self._sig_batch_finished.connect(self._on_batch_finished)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.source_switch.set_palette(palette)
        self.batch_progress.set_palette(palette)
        self.refresh_list()

    def set_source(self, source: str) -> None:
        if source != self._source:
            self._source = source
            self.source_switch.set_current_key(source)
            self.refresh_list()

    def _on_source_switched(self, _idx: int, key: str) -> None:
        self._source = key
        self.refresh_list()

    def refresh_list(self) -> None:
        """重新渲染当前平台的收藏作者列表。"""
        authors = get_settings_manager().get_favorites(self._source)
        filter_txt = self.filter_input.text().strip().casefold()
        if filter_txt:
            authors = [a for a in authors if filter_txt in a.casefold()]

        self.table.setRowCount(len(authors))
        for row, author in enumerate(authors):
            name_item = QTableWidgetItem(author)
            name_item.setData(Qt.ItemDataRole.UserRole, author)
            self.table.setItem(row, 0, name_item)

            cnt = self._favor_counts.get(self._count_key(author))
            if cnt is None and self._source == "hanime1":
                cnt = self._favor_counts.get(author)

            cnt_item = QTableWidgetItem()
            cnt_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if cnt is None:
                cnt_item.setText("未检查")
                cnt_item.setForeground(QColor(self._palette.text_muted))
            elif cnt < 0:
                cnt_item.setText("检查失败")
                cnt_item.setForeground(QColor(self._palette.danger))
            elif cnt == 0:
                cnt_item.setText("已全清")
                cnt_item.setForeground(QColor(self._palette.success))
            else:
                cnt_item.setText(f"{cnt} 未下载")
                cnt_item.setForeground(QColor(self._palette.warning))
            self.table.setItem(row, 1, cnt_item)

            # 操作列按钮
            ops = QWidget()
            ops.setStyleSheet("background: transparent;")
            ops_layout = QHBoxLayout(ops)
            ops_layout.setContentsMargins(6, 2, 6, 2)
            ops_layout.setSpacing(6)
            ops_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            btn_search = QPushButton("搜索")
            btn_search.setProperty("variant", "ghost")
            btn_search.setProperty("compact", "true")
            btn_search.setFixedHeight(24)
            btn_search.setMinimumWidth(48)
            btn_search.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_search.clicked.connect(
                lambda _=False, a=author: self.search_author_requested.emit(
                    a, self._source
                )
            )
            ops_layout.addWidget(btn_search)

            btn_rm = QPushButton("移除")
            btn_rm.setProperty("variant", "ghost")
            btn_rm.setProperty("compact", "true")
            btn_rm.setFixedHeight(24)
            btn_rm.setMinimumWidth(48)
            btn_rm.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_rm.clicked.connect(
                lambda _=False, a=author: self._remove_author(a)
            )
            ops_layout.addWidget(btn_rm)

            self.table.setCellWidget(row, 2, ops)

        total_authors = len(get_settings_manager().get_favorites(self._source))
        if not self._checking:
            self.lbl_sub.setText(
                f"当前平台共收藏 {total_authors} 位作者 · 双击行可直接搜索"
            )

    def _count_key(self, author: str) -> str:
        return author if self._source == "hanime1" else f"{self._source}:{author}"

    def _on_add_author(self) -> None:
        name = self.add_input.text().strip()
        if not name:
            return
        mgr = get_settings_manager()
        current = mgr.get_favorites(self._source)
        if name in current:
            self.toast_requested.emit(f"「{name}」已在收藏夹中", "info")
            return
        current.append(name)
        mgr.set_favorites(self._source, current)
        self.add_input.clear()
        self.refresh_list()
        self.toast_requested.emit(f"已添加作者「{name}」", "success")

    def _remove_author(self, author: str) -> None:
        mgr = get_settings_manager()
        current = [a for a in mgr.get_favorites(self._source) if a != author]
        mgr.set_favorites(self._source, current)
        self._favor_counts.pop(self._count_key(author), None)
        mgr.save_favor_counts(self._favor_counts)
        self.refresh_list()
        self.toast_requested.emit(f"已移除「{author}」", "info")

    def _on_edit_batch(self) -> None:
        mgr = get_settings_manager()
        authors = mgr.get_favorites(self._source)
        dlg = EditFavoritesDialog(authors, self._source, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            updated = mgr.set_favorites(self._source, dlg.get_authors())
            # 清理被删除作者的旧计数
            keep_set = set(updated)
            for k in list(self._favor_counts.keys()):
                if self._source == "hanime1" and ":" not in k and k not in keep_set:
                    self._favor_counts.pop(k, None)
                elif self._source != "hanime1" and k.startswith(f"{self._source}:"):
                    raw_name = k.split(":", 1)[1]
                    if raw_name not in keep_set:
                        self._favor_counts.pop(k, None)
            mgr.save_favor_counts(self._favor_counts)
            self.refresh_list()
            self.toast_requested.emit(f"已保存 {len(updated)} 位收藏作者", "success")

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        item = self.table.item(row, 0)
        if item:
            author = item.data(Qt.ItemDataRole.UserRole) or item.text()
            self.search_author_requested.emit(author, self._source)

    def on_author_counts_from_explore(self, source: str, counts: Dict[str, int]) -> None:
        """同步来自探索页的作者未下载数量统计。"""
        favs = set(get_settings_manager().get_favorites(source))
        changed = False
        for author, count in counts.items():
            if author in favs:
                key = author if source == "hanime1" else f"{source}:{author}"
                self._favor_counts[key] = count
                changed = True
        if changed:
            get_settings_manager().save_favor_counts(self._favor_counts)
            if source == self._source:
                self.refresh_list()

    def _on_batch_check_clicked(self) -> None:
        if self._checking:
            if self._cancel_event:
                self._cancel_event.set()
            self.btn_batch_check.setEnabled(False)
            self.btn_batch_check.setText("正在取消...")
            return

        authors = get_settings_manager().get_favorites(self._source)
        if not authors:
            self.toast_requested.emit("当前平台收藏夹为空", "warning")
            return

        self._checking = True
        self._cancel_event = threading.Event()
        self.btn_batch_check.setText("取消检查")
        self.btn_batch_check.setProperty("variant", "danger")
        self.btn_batch_check.style().unpolish(self.btn_batch_check)
        self.btn_batch_check.style().polish(self.btn_batch_check)

        self.batch_progress.show()
        self.batch_progress.setValue(0.0)

        source = self._source
        cancel_evt = self._cancel_event
        workers = (
            1
            if (source == "hanime1" and not get_data_manager().is_using_cloudscraper)
            else 3
        )

        def _check_one(author: str) -> int:
            if cancel_evt.is_set():
                return -1
            engine = get_search_engine(source)
            videos = engine.search_video(
                author, strict=True, cancel_event=cancel_evt
            )
            dl_map = check_downloaded_batch(videos)
            return sum(1 for v in videos if not dl_map.get(v.direct_url, False))

        def _runner() -> None:
            total = len(authors)
            done = 0
            try:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    future_map = {
                        pool.submit(_check_one, a): a for a in authors
                    }
                    pending = set(future_map.keys())
                    while pending:
                        if cancel_evt.is_set():
                            for f in pending:
                                f.cancel()
                            break
                        finished, pending = wait(
                            pending, timeout=0.25, return_when=FIRST_COMPLETED
                        )
                        for fut in finished:
                            author = future_map[fut]
                            done += 1
                            try:
                                count = fut.result()
                            except Exception as e:
                                logger.error(f"检查作者 {author} 失败: {e}")
                                count = -1
                            self._sig_batch_item.emit(author, count, done, total)
            finally:
                self._sig_batch_finished.emit(cancel_evt.is_set())

        threading.Thread(target=_runner, daemon=True, name="favor-batch").start()

    def _on_batch_item(
        self, author: str, undownloaded: int, done: int, total: int
    ) -> None:
        if undownloaded >= -1:
            self._favor_counts[self._count_key(author)] = undownloaded
        pct = (done * 100.0 / total) if total > 0 else 100.0
        self.batch_progress.setValue(pct)
        self.lbl_sub.setText(f"正在批量检查 [{done}/{total}] · {author}")
        self.refresh_list()

    def _on_batch_finished(self, cancelled: bool) -> None:
        self._checking = False
        self._cancel_event = None
        self.batch_progress.hide()

        self.btn_batch_check.setEnabled(True)
        self.btn_batch_check.setText("批量检查未下载")
        self.btn_batch_check.setProperty("variant", "primary")
        self.btn_batch_check.style().unpolish(self.btn_batch_check)
        self.btn_batch_check.style().polish(self.btn_batch_check)

        get_settings_manager().save_favor_counts(self._favor_counts)
        self.refresh_list()

        if cancelled:
            self.toast_requested.emit("批量检查已中止，已完成部分已保存", "info")
        else:
            total_new = sum(
                v
                for k, v in self._favor_counts.items()
                if v > 0
                and (
                    (self._source == "hanime1" and ":" not in k)
                    or k.startswith(f"{self._source}:")
                )
            )
            self.toast_requested.emit(
                f"批量检查完成，共发现 {total_new} 个未下载视频", "success"
            )
