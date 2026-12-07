"""测试 DownloadManager 并发调度、去重、取消、重试与动态线程数。"""

from __future__ import annotations

import threading
import time

from iwaratownx.core.download_manager import DownloadManager, DownloadStatus
from iwaratownx.models.video import VideoHanime1


def _make_video(idx: int) -> VideoHanime1:
    return VideoHanime1(
        {
            "direct_url": f"https://hanime1.me/watch?v={idx}",
            "parent_url": "https://hanime1.me/search",
            "author": "Tester",
            "title": f"Video_{idx}",
            "date": "2026-06-01",
        }
    )


def _wait_until(qapp, predicate, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_enqueue_dedup_complete_and_clear(qapp):
    def fake_dl(video, progress_callback=None, cancel_event=None):
        if progress_callback:
            progress_callback(50.0, "1.5 MB/s", "下载中")
        time.sleep(0.05)
        if progress_callback:
            progress_callback(100.0, "", "已完成")
        return True

    dm = DownloadManager(max_threads=2, downloader_resolver=lambda _v: fake_dl)
    v1, v2 = _make_video(1), _make_video(2)

    added = dm.enqueue([v1, v2, v1])  # v1 重复应自动去重
    assert len(added) == 2

    assert _wait_until(
        qapp,
        lambda: dm.get_stats()[2] == 2,
    )
    assert dm.get_task_by_url(v1.direct_url).status == DownloadStatus.COMPLETED
    removed = dm.clear_finished()
    assert len(removed) == 2
    assert dm.tasks() == []


def test_cancel_and_retry_task(qapp):
    gate = threading.Event()
    should_fail = {"flag": True}

    def fake_dl(video, progress_callback=None, cancel_event=None):
        if should_fail["flag"]:
            while not cancel_event.is_set():
                if gate.wait(0.02):
                    break
            return False
        return True

    dm = DownloadManager(max_threads=1, downloader_resolver=lambda _v: fake_dl)
    tasks = dm.enqueue([_make_video(10), _make_video(11)])
    t0, t1 = tasks[0], tasks[1]

    # 等第一个进入下载中
    assert _wait_until(qapp, lambda: t0.status == DownloadStatus.DOWNLOADING)

    # 取消排队中的第二个和正在下载的第一个
    assert dm.cancel_task(t1.task_id) is True
    assert t1.status == DownloadStatus.CANCELLED
    assert dm.cancel_task(t0.task_id) is True

    assert _wait_until(qapp, lambda: t0.status == DownloadStatus.CANCELLED)

    # 关闭失败标志，全部重试并完成
    should_fail["flag"] = False
    dm.set_max_threads(2)
    retried = dm.retry_all_failed()
    assert retried == 2
    assert _wait_until(qapp, lambda: dm.get_stats()[2] == 2)
