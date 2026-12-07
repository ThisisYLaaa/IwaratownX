"""下载队列页面（实时进度、速度与任务控制）"""

from __future__ import annotations

from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from iwaratownx.core import get_settings_manager
from iwaratownx.core.download_manager import DownloadManager, DownloadStatus, DownloadTask
from iwaratownx.ui.animations import SmoothProgressBar
from iwaratownx.ui.helpers import open_folder_in_explorer
from iwaratownx.ui.theme import DARK_PALETTE, ThemePalette


class _StatCard(QFrame):
    """顶部数字统计卡片。"""

    def __init__(self, label: str, accent_color: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)

        self.lbl_value = QLabel("0")
        self.lbl_value.setStyleSheet(
            f"font-size: 22px; font-weight: 700; color: {accent_color};"
        )
        self.lbl_title = QLabel(label)
        self.lbl_title.setProperty("role", "muted")

        layout.addWidget(self.lbl_value)
        layout.addWidget(self.lbl_title)

    def set_value(self, value: int) -> None:
        self.lbl_value.setText(str(value))


class DownloadTaskCard(QFrame):
    """单个下载任务卡片。"""

    cancel_clicked = Signal(str)
    retry_clicked = Signal(str)

    def __init__(
        self,
        task: DownloadTask,
        palette: ThemePalette = DARK_PALETTE,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.task_id = task.task_id
        self._video_path = task.video.download_path
        self._palette = palette

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        # 第一行：标题 + 平台标签 + 操作按钮
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        source_tag = "Iwara" if task.source == "iwara" else "Hanime1"
        self.lbl_source = QLabel(source_tag)
        self.lbl_source.setProperty("role", "pill")
        top_row.addWidget(self.lbl_source)

        self.lbl_title = QLabel(task.title)
        self.lbl_title.setStyleSheet("font-size: 14px; font-weight: 600;")
        top_row.addWidget(self.lbl_title, 1)

        self.btn_folder = QPushButton("目录")
        self.btn_folder.setProperty("variant", "ghost")
        self.btn_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_folder.clicked.connect(
            lambda: open_folder_in_explorer(self._video_path)
        )
        top_row.addWidget(self.btn_folder)

        self.btn_action = QPushButton("取消")
        self.btn_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_action.clicked.connect(self._on_action_clicked)
        top_row.addWidget(self.btn_action)

        layout.addLayout(top_row)

        # 第二行：作者 + 实时状态 + 速率
        meta_row = QHBoxLayout()
        self.lbl_author = QLabel(f"作者: {task.author}")
        self.lbl_author.setProperty("role", "muted")
        meta_row.addWidget(self.lbl_author)
        meta_row.addStretch()

        self.lbl_status = QLabel(task.status_text)
        self.lbl_status.setProperty("role", "muted")
        meta_row.addWidget(self.lbl_status)
        layout.addLayout(meta_row)

        # 进度条
        self.progress_bar = SmoothProgressBar(palette=palette, height=7)
        layout.addWidget(self.progress_bar)

        self._current_status = task.status
        self.update_from_task(task)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.progress_bar.set_palette(palette)

    def _on_action_clicked(self) -> None:
        if self._current_status in (DownloadStatus.QUEUED, DownloadStatus.DOWNLOADING):
            self.cancel_clicked.emit(self.task_id)
        elif self._current_status in (DownloadStatus.FAILED, DownloadStatus.CANCELLED):
            self.retry_clicked.emit(self.task_id)

    def update_from_task(self, task: DownloadTask) -> None:
        self._current_status = task.status
        self.progress_bar.setValue(task.progress)

        if task.status == DownloadStatus.DOWNLOADING:
            speed_part = f" · {task.speed}" if task.speed else ""
            self.lbl_status.setText(
                f"{task.status_text} {task.progress:.1f}%{speed_part}"
            )
            self.lbl_status.setStyleSheet(f"color: {self._palette.accent}; font-weight: 600;")
            self.btn_action.setText("取消")
            self.btn_action.setEnabled(True)
            self.btn_action.show()
        elif task.status == DownloadStatus.QUEUED:
            self.lbl_status.setText("排队等待中...")
            self.lbl_status.setStyleSheet(f"color: {self._palette.warning};")
            self.btn_action.setText("取消")
            self.btn_action.setEnabled(True)
            self.btn_action.show()
        elif task.status == DownloadStatus.COMPLETED:
            self.lbl_status.setText("下载完成")
            self.lbl_status.setStyleSheet(f"color: {self._palette.success}; font-weight: 600;")
            self.btn_action.hide()
        elif task.status == DownloadStatus.CANCELLED:
            self.lbl_status.setText("已取消")
            self.lbl_status.setStyleSheet(f"color: {self._palette.text_muted};")
            self.btn_action.setText("重试")
            self.btn_action.setEnabled(True)
            self.btn_action.show()
        elif task.status == DownloadStatus.FAILED:
            err_tip = f" ({task.error})" if task.error else ""
            self.lbl_status.setText(f"下载失败{err_tip}")
            self.lbl_status.setStyleSheet(f"color: {self._palette.danger}; font-weight: 600;")
            self.btn_action.setText("重试")
            self.btn_action.setEnabled(True)
            self.btn_action.show()


class DownloadsPage(QWidget):
    """下载队列管理页面。"""

    toast_requested = Signal(str, str)

    def __init__(
        self,
        download_manager: DownloadManager,
        palette: ThemePalette = DARK_PALETTE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._download_manager = download_manager
        self._palette = palette
        self._cards: Dict[str, DownloadTaskCard] = {}

        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 16)
        root.setSpacing(14)

        # 标题与批量操作
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        lbl_title = QLabel("下载队列")
        lbl_title.setProperty("role", "title")
        lbl_sub = QLabel("实时追踪下载进度与速率，支持并发控制、单任务取消与失败重试")
        lbl_sub.setProperty("role", "muted")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        header.addLayout(title_col)
        header.addStretch()

        self.btn_open_root = QPushButton("打开下载目录")
        self.btn_open_root.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.btn_open_root)

        self.btn_retry_all = QPushButton("全部重试")
        self.btn_retry_all.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.btn_retry_all)

        self.btn_cancel_all = QPushButton("取消全部")
        self.btn_cancel_all.setProperty("variant", "danger")
        self.btn_cancel_all.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.btn_cancel_all)

        self.btn_clear_done = QPushButton("清理已结束")
        self.btn_clear_done.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.btn_clear_done)

        root.addLayout(header)

        # 4 个状态统计卡片
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        self.stat_active = _StatCard("下载中", self._palette.accent)
        self.stat_queued = _StatCard("排队中", self._palette.warning)
        self.stat_done = _StatCard("已完成", self._palette.success)
        self.stat_failed = _StatCard("失败 / 已取消", self._palette.danger)
        for card in (
            self.stat_active,
            self.stat_queued,
            self.stat_done,
            self.stat_failed,
        ):
            stats_row.addWidget(card, 1)
        root.addLayout(stats_row)

        # 内容堆叠：空状态 vs 卡片列表
        self.stack = QStackedWidget()

        empty_card = QFrame()
        empty_card.setObjectName("Card")
        empty_layout = QVBoxLayout(empty_card)
        empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.setSpacing(8)
        lbl_icon = QLabel("↓")
        lbl_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_icon.setStyleSheet("font-size: 36px;")
        lbl_empty = QLabel("当前下载队列为空")
        lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_empty.setProperty("role", "section")
        lbl_hint = QLabel("在「探索视频」页选中视频后点击下载，任务会出现在这里")
        lbl_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_hint.setProperty("role", "muted")
        empty_layout.addWidget(lbl_icon)
        empty_layout.addWidget(lbl_empty)
        empty_layout.addWidget(lbl_hint)
        self.stack.addWidget(empty_card)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(10)
        self.list_layout.addStretch()
        self.scroll.setWidget(self.list_container)
        self.stack.addWidget(self.scroll)

        root.addWidget(self.stack, 1)

    def _connect_signals(self) -> None:
        self._download_manager.task_added.connect(self._on_task_added)
        self._download_manager.task_updated.connect(self._on_task_updated)
        self._download_manager.queue_stats_changed.connect(self._on_stats_changed)

        self.btn_cancel_all.clicked.connect(self._download_manager.cancel_all)
        self.btn_retry_all.clicked.connect(self._on_retry_all)
        self.btn_clear_done.clicked.connect(self._on_clear_finished)
        self.btn_open_root.clicked.connect(self._on_open_root_dir)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        for card in self._cards.values():
            card.set_palette(palette)

    def _on_task_added(self, task: DownloadTask) -> None:
        if task.task_id in self._cards:
            return
        card = DownloadTaskCard(task, palette=self._palette)
        card.cancel_clicked.connect(self._download_manager.cancel_task)
        card.retry_clicked.connect(self._download_manager.retry_task)
        self._cards[task.task_id] = card
        # 插入到 stretch 之前
        self.list_layout.insertWidget(max(0, self.list_layout.count() - 1), card)
        self.stack.setCurrentIndex(1)

    def _on_task_updated(self, task: DownloadTask) -> None:
        card = self._cards.get(task.task_id)
        if card:
            card.update_from_task(task)

    def _on_stats_changed(
        self, active: int, queued: int, completed: int, failed: int
    ) -> None:
        self.stat_active.set_value(active)
        self.stat_queued.set_value(queued)
        self.stat_done.set_value(completed)
        self.stat_failed.set_value(failed)
        self.btn_cancel_all.setEnabled((active + queued) > 0)
        self.btn_retry_all.setEnabled(failed > 0)
        self.btn_clear_done.setEnabled((completed + failed) > 0)

    def _on_retry_all(self) -> None:
        cnt = self._download_manager.retry_all_failed()
        if cnt:
            self.toast_requested.emit(f"已重新排队 {cnt} 个任务", "info")

    def _on_clear_finished(self) -> None:
        removed_ids = self._download_manager.clear_finished()
        for tid in removed_ids:
            card = self._cards.pop(tid, None)
            if card:
                self.list_layout.removeWidget(card)
                card.deleteLater()
        if not self._cards:
            self.stack.setCurrentIndex(0)

    def _on_open_root_dir(self) -> None:
        settings = get_settings_manager().settings
        source = settings.get("source", "hanime1")
        path = (
            settings.get("iwara_download_path")
            if source == "iwara"
            else settings.get("download_path")
        )
        ok, msg = open_folder_in_explorer(str(path or ""))
        if not ok:
            self.toast_requested.emit(msg, "warning")
