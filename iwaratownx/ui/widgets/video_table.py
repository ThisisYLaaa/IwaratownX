"""高性能视频列表模型、排序过滤代理与胶囊状态绘制委托"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QRectF,
    QSortFilterProxyModel,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem

from iwaratownx.core.download_manager import DownloadStatus, DownloadTask
from iwaratownx.models.video import (
    VideoHanime1,
    VideoIwara,
    check_downloaded_batch,
    format_duration,
    parse_duration_seconds,
)
from iwaratownx.ui.theme import DARK_PALETTE, ThemePalette

AnyVideo = Union[VideoHanime1, VideoIwara]

COLUMNS = ["日期", "标题", "作者", "状态", "时长", "热度"]
COL_DATE = 0
COL_TITLE = 1
COL_AUTHOR = 2
COL_STATUS = 3
COL_DURATION = 4
COL_POPULARITY = 5

ROLE_VIDEO = Qt.ItemDataRole.UserRole
ROLE_SORT = Qt.ItemDataRole.UserRole + 1
ROLE_DOWNLOADED = Qt.ItemDataRole.UserRole + 2
ROLE_TASK = Qt.ItemDataRole.UserRole + 3


class VideoTableModel(QAbstractTableModel):
    """支持 O(1) 单行刷新与批量目录扫描的视频表格模型。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._videos: List[AnyVideo] = []
        self._url_to_row: Dict[str, int] = {}
        self._downloaded_map: Dict[str, bool] = {}
        self._task_map: Dict[str, DownloadTask] = {}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(self._videos)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        return len(COLUMNS)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
            and 0 <= section < len(COLUMNS)
        ):
            return COLUMNS[section]
        return None

    def set_videos(
        self,
        videos: List[AnyVideo],
        task_map: Optional[Dict[str, DownloadTask]] = None,
    ) -> None:
        """整体替换列表并批量一次扫描磁盘状态。"""
        self.beginResetModel()
        self._videos = list(videos)
        self._url_to_row = {v.direct_url: idx for idx, v in enumerate(self._videos)}
        self._downloaded_map = check_downloaded_batch(self._videos)
        self._task_map = dict(task_map) if task_map else {}
        self.endResetModel()

    def refresh_downloaded_flags(self) -> None:
        """重新批量扫描磁盘下载状态（用于修改下载目录或外部删除文件后）。"""
        if not self._videos:
            return
        self._downloaded_map = check_downloaded_batch(self._videos)
        top_left = self.index(0, COL_STATUS)
        bottom_right = self.index(len(self._videos) - 1, COL_STATUS)
        self.dataChanged.emit(top_left, bottom_right)

    def update_video_status(
        self,
        direct_url: str,
        downloaded: Optional[bool] = None,
        task: Optional[DownloadTask] = None,
    ) -> None:
        """精确更新单行状态（含下载后回填的日期），不破坏滚动位置与当前选中。"""
        row = self._url_to_row.get(direct_url)
        if row is None:
            return
        if downloaded is not None:
            self._downloaded_map[direct_url] = downloaded
        if task is not None:
            self._task_map[direct_url] = task
            if task.status == DownloadStatus.COMPLETED:
                self._downloaded_map[direct_url] = True
        left = self.index(row, 0)
        right = self.index(row, len(COLUMNS) - 1)
        self.dataChanged.emit(left, right)

    def video_at(self, row: int) -> Optional[AnyVideo]:
        if 0 <= row < len(self._videos):
            return self._videos[row]
        return None

    def videos(self) -> List[AnyVideo]:
        return list(self._videos)

    def is_downloaded(self, direct_url: str) -> bool:
        return self._downloaded_map.get(direct_url, False)

    def undownloaded_videos(self) -> List[AnyVideo]:
        return [
            v for v in self._videos if not self._downloaded_map.get(v.direct_url, False)
        ]

    def counts_summary(self) -> tuple[int, int, int]:
        """返回 ``(总数, 未下载数, 已下载数)``。"""
        total = len(self._videos)
        downloaded = sum(1 for v in self._videos if self._downloaded_map.get(v.direct_url, False))
        return total, total - downloaded, downloaded

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row, col = index.row(), index.column()
        if not (0 <= row < len(self._videos)):
            return None

        video = self._videos[row]
        url = video.direct_url
        is_dl = self._downloaded_map.get(url, False)
        task = self._task_map.get(url)

        if role == ROLE_VIDEO:
            return video
        if role == ROLE_DOWNLOADED:
            return is_dl
        if role == ROLE_TASK:
            return task

        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (COL_DATE, COL_STATUS, COL_DURATION, COL_POPULARITY):
                return int(Qt.AlignmentFlag.AlignCenter)
            return int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

        if role == Qt.ItemDataRole.ToolTipRole:
            if col == COL_TITLE:
                return f"{video.title}\n作者: {video.author}\n链接: {url}"
            return None

        if role == ROLE_SORT:
            if col == COL_DATE:
                return video.date or "0000-00-00"
            if col == COL_TITLE:
                return video.title.casefold()
            if col == COL_AUTHOR:
                return video.author.casefold()
            if col == COL_STATUS:
                if task and task.status == DownloadStatus.DOWNLOADING:
                    return 2
                if task and task.status == DownloadStatus.QUEUED:
                    return 1
                return 0 if not is_dl else 3
            if col == COL_DURATION:
                return parse_duration_seconds(video.duration)
            if col == COL_POPULARITY:
                likes = getattr(video, "likes", 0) or 0
                return likes * 1000000 + int(video.view or 0)

        if role == Qt.ItemDataRole.DisplayRole:
            if col == COL_DATE:
                return video.date or "待获取"
            if col == COL_TITLE:
                return video.title
            if col == COL_AUTHOR:
                return video.author
            if col == COL_STATUS:
                if task:
                    if task.status == DownloadStatus.DOWNLOADING:
                        return f"{task.progress:.0f}%"
                    if task.status == DownloadStatus.QUEUED:
                        return "排队中"
                    if task.status == DownloadStatus.FAILED:
                        return "失败"
                    if task.status == DownloadStatus.CANCELLED:
                        return "已取消"
                return "已下载" if is_dl else "未下载"
            if col == COL_DURATION:
                return getattr(video, "duration_text", None) or format_duration(video.duration)
            if col == COL_POPULARITY:
                views = int(video.view or 0)
                view_txt = f"{views / 10000:.1f}万" if views >= 10000 else str(views)
                likes = getattr(video, "likes", 0)
                if likes:
                    return f"👍 {likes} · {view_txt}"
                return f"▶ {view_txt}" if views > 0 else "—"

        return None


class VideoFilterProxyModel(QSortFilterProxyModel):
    """支持关键词即时过滤 + 下载状态过滤 + 自定义排序值排序的代理模型。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._filter_text: str = ""
        self._status_filter: str = "all"  # "all" | "undownloaded" | "downloaded"
        self.setSortRole(ROLE_SORT)

    def _refresh_filter(self) -> None:
        if hasattr(self, "beginFilterChange") and hasattr(self, "endFilterChange"):
            self.beginFilterChange()
            self.endFilterChange()
        else:
            self.invalidateFilter()

    def set_filter_text(self, text: str) -> None:
        normalized = text.strip().casefold()
        if normalized != self._filter_text:
            self._filter_text = normalized
            self._refresh_filter()

    def set_status_filter(self, status_filter: str) -> None:
        if status_filter != self._status_filter:
            self._status_filter = status_filter
            self._refresh_filter()

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:  # noqa: N802
        model = self.sourceModel()
        if not isinstance(model, VideoTableModel):
            return True
        video = model.video_at(source_row)
        if video is None:
            return False

        is_dl = model.is_downloaded(video.direct_url)
        if self._status_filter == "undownloaded" and is_dl:
            return False
        if self._status_filter == "downloaded" and not is_dl:
            return False

        if self._filter_text:
            haystack = f"{video.title} {video.author} {video.date}".casefold()
            if self._filter_text not in haystack:
                return False

        return True


class VideoStatusDelegate(QStyledItemDelegate):
    """自定义绘制状态胶囊标签与内嵌下载迷你进度条。"""

    def __init__(
        self, palette: ThemePalette = DARK_PALETTE, parent=None
    ) -> None:
        super().__init__(parent)
        self._palette = palette

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette

    def paint(  # noqa: N802
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex,
    ) -> None:
        if index.column() != COL_STATUS:
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 绘制选中或悬停行背景
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(self._palette.selection_bg))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(option.rect, QColor(self._palette.bg_hover))

        is_dl = bool(index.data(ROLE_DOWNLOADED))
        task: Optional[DownloadTask] = index.data(ROLE_TASK)

        r = option.rect
        pill_w = min(88.0, max(62.0, r.width() - 16.0))
        pill_h = 20.0
        pill_rect = QRectF(
            r.x() + (r.width() - pill_w) / 2.0,
            r.y() + (r.height() - pill_h) / 2.0,
            pill_w,
            pill_h,
        )

        font = QFont(option.font)
        font.setPointSize(8)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)

        if task and task.status == DownloadStatus.DOWNLOADING:
            # 下载中：胶囊底槽 + 渐变填充进度条 + 百分比文本
            painter.setBrush(QColor(self._palette.bg_input))
            painter.setPen(QPen(QColor(self._palette.accent), 1.0))
            painter.drawRoundedRect(pill_rect, pill_h / 2.0, pill_h / 2.0)

            pct = max(0.0, min(100.0, task.progress))
            if pct > 1.0:
                fill_w = max(pill_h, pill_rect.width() * (pct / 100.0))
                fill_rect = QRectF(
                    pill_rect.x(), pill_rect.y(), min(fill_w, pill_rect.width()), pill_h
                )
                grad = QLinearGradient(fill_rect.topLeft(), fill_rect.topRight())
                grad.setColorAt(0.0, QColor(self._palette.accent))
                grad.setColorAt(1.0, QColor(self._palette.accent_cyan))
                painter.setBrush(grad)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(fill_rect, pill_h / 2.0, pill_h / 2.0)

            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, f"{pct:.0f}%")
            painter.restore()
            return

        if task and task.status == DownloadStatus.QUEUED:
            bg, fg, label = self._palette.warning_soft, self._palette.warning, "排队中"
        elif task and task.status == DownloadStatus.FAILED:
            bg, fg, label = self._palette.danger_soft, self._palette.danger, "失败"
        elif task and task.status == DownloadStatus.CANCELLED and not is_dl:
            bg, fg, label = self._palette.bg_hover, self._palette.text_muted, "已取消"
        elif is_dl:
            bg, fg, label = self._palette.success_soft, self._palette.success, "已下载"
        else:
            bg, fg, label = self._palette.bg_hover, self._palette.text_muted, "未下载"

        painter.setBrush(QColor(bg))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(pill_rect, pill_h / 2.0, pill_h / 2.0)
        painter.setPen(QColor(fg))
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()
