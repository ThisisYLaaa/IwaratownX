"""统一并发下载管理器
支持动态线程池大小调整、去重入队、单任务/批量取消、失败重试与实时 Qt 信号通知。
"""

from __future__ import annotations

import threading
import uuid
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Deque, Dict, Iterable, List, Optional, Union

from PySide6.QtCore import QObject, Signal

from iwaratownx.config.settings import MAX_THREAD
from iwaratownx.models.video import VideoHanime1, VideoIwara
from iwaratownx.utils import get_logger

logger = get_logger("DownloadManager")

AnyVideo = Union[VideoHanime1, VideoIwara]


class DownloadStatus(str, Enum):
    QUEUED = "queued"
    DOWNLOADING = "downloading"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class DownloadTask:
    task_id: str
    video: AnyVideo
    status: DownloadStatus = DownloadStatus.QUEUED
    progress: float = 0.0
    speed: str = ""
    status_text: str = "排队中"
    error: str = ""
    cancel_event: threading.Event = field(default_factory=threading.Event)

    @property
    def direct_url(self) -> str:
        return self.video.direct_url

    @property
    def title(self) -> str:
        return self.video.title

    @property
    def author(self) -> str:
        return self.video.author

    @property
    def source(self) -> str:
        return getattr(self.video, "source", "hanime1")


class DownloadManager(QObject):
    """基于 Qt 信号的并发下载任务管理器。"""

    task_added = Signal(object)
    task_updated = Signal(object)
    queue_stats_changed = Signal(int, int, int, int)

    def __init__(
        self,
        max_threads: Optional[int] = None,
        downloader_resolver: Optional[Callable[[AnyVideo], Callable]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._lock = threading.RLock()
        self._tasks: Dict[str, DownloadTask] = {}
        self._order: List[str] = []
        self._pending: Deque[str] = deque()
        self._active_count: int = 0
        self._downloader_resolver = downloader_resolver

        if max_threads is None:
            from iwaratownx.core import get_settings_manager

            max_threads = int(
                get_settings_manager().settings.get("max_threads", MAX_THREAD)
                or MAX_THREAD
            )
        self._max_threads = max(1, min(int(max_threads), 32))

    @property
    def max_threads(self) -> int:
        with self._lock:
            return self._max_threads

    def set_max_threads(self, count: int) -> None:
        """动态更新最大并发下载数，并立即调度排队任务。"""
        with self._lock:
            self._max_threads = max(1, min(int(count), 32))
            self._dispatch_locked()

    def tasks(self) -> List[DownloadTask]:
        """按加入顺序返回所有任务。"""
        with self._lock:
            return [self._tasks[tid] for tid in self._order if tid in self._tasks]

    def get_task_by_url(self, direct_url: str) -> Optional[DownloadTask]:
        """按视频 URL 获取最近一次任务状态。"""
        with self._lock:
            for tid in reversed(self._order):
                task = self._tasks.get(tid)
                if task and task.direct_url == direct_url:
                    return task
            return None

    def get_stats(self) -> tuple[int, int, int, int]:
        """返回 ``(下载中, 排队中, 已完成, 失败/取消)`` 计数。"""
        with self._lock:
            downloading = 0
            queued = 0
            completed = 0
            failed = 0
            for t in self._tasks.values():
                if t.status == DownloadStatus.DOWNLOADING:
                    downloading += 1
                elif t.status == DownloadStatus.QUEUED:
                    queued += 1
                elif t.status == DownloadStatus.COMPLETED:
                    completed += 1
                elif t.status in (DownloadStatus.FAILED, DownloadStatus.CANCELLED):
                    failed += 1
            return downloading, queued, completed, failed

    def enqueue(self, videos: Iterable[AnyVideo]) -> List[DownloadTask]:
        """批量加入下载队列（自动跳过正在下载或排队中的重复视频）。"""
        added: List[DownloadTask] = []
        with self._lock:
            active_urls = {
                t.direct_url
                for t in self._tasks.values()
                if t.status in (DownloadStatus.QUEUED, DownloadStatus.DOWNLOADING)
            }
            for video in videos:
                if video.direct_url in active_urls:
                    continue
                active_urls.add(video.direct_url)
                task = DownloadTask(
                    task_id=uuid.uuid4().hex[:12],
                    video=video,
                )
                self._tasks[task.task_id] = task
                self._order.append(task.task_id)
                self._pending.append(task.task_id)
                added.append(task)

        for task in added:
            self.task_added.emit(task)

        with self._lock:
            self._dispatch_locked()

        self._emit_stats()
        return added

    def cancel_task(self, task_id: str) -> bool:
        """取消指定任务（排队中直接标记取消，下载中触发取消事件）。"""
        changed_task: Optional[DownloadTask] = None
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return False
            if task.status == DownloadStatus.QUEUED:
                task.cancel_event.set()
                task.status = DownloadStatus.CANCELLED
                task.status_text = "已取消"
                task.speed = ""
                try:
                    self._pending.remove(task_id)
                except ValueError:
                    pass
                changed_task = task
            elif task.status == DownloadStatus.DOWNLOADING:
                task.cancel_event.set()
                task.status_text = "正在取消..."
                changed_task = task
            else:
                return False

        if changed_task:
            self.task_updated.emit(changed_task)
            self._emit_stats()
        return True

    def cancel_all(self) -> None:
        """取消所有排队中或下载中的任务。"""
        with self._lock:
            target_ids = [
                tid
                for tid, t in self._tasks.items()
                if t.status in (DownloadStatus.QUEUED, DownloadStatus.DOWNLOADING)
            ]
        for tid in target_ids:
            self.cancel_task(tid)

    def retry_task(self, task_id: str) -> bool:
        """重试失败或已取消的任务。"""
        with self._lock:
            task = self._tasks.get(task_id)
            if not task or task.status not in (
                DownloadStatus.FAILED,
                DownloadStatus.CANCELLED,
            ):
                return False
            task.cancel_event = threading.Event()
            task.status = DownloadStatus.QUEUED
            task.progress = 0.0
            task.speed = ""
            task.error = ""
            task.status_text = "排队中"
            self._pending.append(task_id)
            self._dispatch_locked()

        self.task_updated.emit(task)
        self._emit_stats()
        return True

    def retry_all_failed(self) -> int:
        """重试所有失败/已取消的任务，返回重新入队数量。"""
        with self._lock:
            failed_ids = [
                tid
                for tid, t in self._tasks.items()
                if t.status in (DownloadStatus.FAILED, DownloadStatus.CANCELLED)
            ]
        count = 0
        for tid in failed_ids:
            if self.retry_task(tid):
                count += 1
        return count

    def clear_finished(self) -> List[str]:
        """清理已完成/已取消/失败的任务，返回被移除的任务 ID 列表。"""
        removed: List[str] = []
        with self._lock:
            keep_order: List[str] = []
            for tid in self._order:
                t = self._tasks.get(tid)
                if t and t.status in (
                    DownloadStatus.COMPLETED,
                    DownloadStatus.FAILED,
                    DownloadStatus.CANCELLED,
                ):
                    self._tasks.pop(tid, None)
                    removed.append(tid)
                else:
                    keep_order.append(tid)
            self._order = keep_order
        self._emit_stats()
        return removed

    def _dispatch_locked(self) -> None:
        """在持锁状态下尽可能拉起新工作线程。"""
        while self._active_count < self._max_threads and self._pending:
            tid = self._pending.popleft()
            task = self._tasks.get(tid)
            if not task or task.status != DownloadStatus.QUEUED:
                continue
            if task.cancel_event.is_set():
                task.status = DownloadStatus.CANCELLED
                task.status_text = "已取消"
                continue
            self._active_count += 1
            task.status = DownloadStatus.DOWNLOADING
            task.status_text = "准备下载..."
            thread = threading.Thread(
                target=self._run_worker,
                args=(task,),
                daemon=True,
                name=f"dl-worker-{task.task_id}",
            )
            thread.start()

    def _resolve_downloader(self, video: AnyVideo) -> Callable:
        if self._downloader_resolver is not None:
            return self._downloader_resolver(video)
        if getattr(video, "source", "hanime1") == "iwara":
            from iwaratownx.core.iwara_download_engine import get_iwara_download_engine

            return get_iwara_download_engine().download
        from iwaratownx.core.download_engine import get_download_engine

        return get_download_engine().download

    def _run_worker(self, task: DownloadTask) -> None:
        self.task_updated.emit(task)
        self._emit_stats()

        def _on_progress(pct: float, speed: str, status_text: str) -> None:
            with self._lock:
                if task.status != DownloadStatus.DOWNLOADING:
                    return
                task.progress = max(0.0, min(100.0, float(pct)))
                task.speed = speed
                if status_text:
                    task.status_text = status_text
            self.task_updated.emit(task)

        ok = False
        err_msg = ""
        try:
            download_fn = self._resolve_downloader(task.video)
            ok = bool(
                download_fn(
                    task.video,
                    progress_callback=_on_progress,
                    cancel_event=task.cancel_event,
                )
            )
        except Exception as e:
            err_msg = str(e)
            logger.error(f"下载任务异常 ({task.title}): {e}")
            ok = False

        with self._lock:
            self._active_count = max(0, self._active_count - 1)
            if task.cancel_event.is_set():
                task.status = DownloadStatus.CANCELLED
                task.status_text = "已取消"
                task.speed = ""
            elif ok:
                task.status = DownloadStatus.COMPLETED
                task.progress = 100.0
                task.speed = ""
                task.status_text = "已完成"
            else:
                task.status = DownloadStatus.FAILED
                task.speed = ""
                task.error = err_msg or "下载失败"
                task.status_text = "失败"

            self._dispatch_locked()

        self.task_updated.emit(task)
        self._emit_stats()

    def _emit_stats(self) -> None:
        self.queue_stats_changed.emit(*self.get_stats())
