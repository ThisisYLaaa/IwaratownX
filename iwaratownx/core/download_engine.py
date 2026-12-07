"""Hanime1 下载引擎模块
负责 Hanime1 视频下载，支持实时进度回调、取消控制和正确的日期校验。
"""

from __future__ import annotations

import os
import threading
from typing import Callable, Optional

import yt_dlp

from iwaratownx.models.video import VideoHanime1, is_valid_date
from iwaratownx.utils import get_logger, singleton

logger = get_logger("DownloadEngine")


class _DownloadCancelled(Exception):
    """内部异常：用于从 yt-dlp 钩子安全中断下载。"""


def _format_speed(speed_bps: Optional[float]) -> str:
    if not speed_bps or speed_bps <= 0:
        return ""
    if speed_bps >= 1024 * 1024:
        return f"{speed_bps / (1024 * 1024):.1f} MB/s"
    if speed_bps >= 1024:
        return f"{speed_bps / 1024:.0f} KB/s"
    return f"{speed_bps:.0f} B/s"


@singleton
class DownloadEngine:
    """Hanime1 下载引擎（单例模式）。"""

    @staticmethod
    def download(
        video: VideoHanime1,
        progress_callback: Optional[Callable[[float, str, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> bool:
        """下载单个 Hanime1 视频。

        :param video: VideoHanime1 对象
        :param progress_callback: 进度回调 ``(percent, speed_str, status_text)``
        :param cancel_event: 可选取消事件
        """
        if cancel_event and cancel_event.is_set():
            return False

        # 修复核心 Bug：仅当缺少有效 YYYY-MM-DD 日期时才联网抓取详情页，绝不用 [Author] 覆盖日期
        if not is_valid_date(video.date):
            if progress_callback:
                progress_callback(0.0, "", "获取发布日期...")
            if not video.update_date_from_url():
                logger.error(f"[{video.title}] 无法获取上传日期")
                return False
        else:
            video.stitle = f"[{video.date}]{video.title}.mp4"

        os.makedirs(video.download_path, exist_ok=True)
        save_path = os.path.join(video.download_path, video.stitle)

        if os.path.exists(save_path):
            logger.info(f"[{video.title}] 文件已存在，跳过下载")
            if progress_callback:
                progress_callback(100.0, "", "已存在")
            return True

        if progress_callback:
            progress_callback(0.0, "", "解析直链...")

        download_url = DownloadEngine._resolve_download_url(video)
        if not download_url:
            return False

        if cancel_event and cancel_event.is_set():
            return False

        def _progress_hook(d: dict) -> None:
            if cancel_event and cancel_event.is_set():
                raise _DownloadCancelled()

            status = d.get("status")
            if status == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                pct = (downloaded * 100.0 / total) if total > 0 else 0.0
                speed_str = _format_speed(d.get("speed"))
                if progress_callback:
                    progress_callback(min(99.9, pct), speed_str, "下载中")
            elif status == "finished":
                if progress_callback:
                    progress_callback(100.0, "", "完成处理")

        ydl_options = {
            "outtmpl": save_path,
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "concurrent_fragment_downloads": 4,
            "retries": 5,
            "fragment_retries": 5,
            "progress_hooks": [_progress_hook],
        }

        try:
            with yt_dlp.YoutubeDL(ydl_options) as ydl:  # type: ignore[arg-type]
                ydl.download([download_url])
            logger.info(f"[{video.title}] 下载完成")
            return True
        except _DownloadCancelled:
            logger.info(f"[{video.title}] 下载已取消")
            for suffix in (".part", ".ytdl"):
                part = save_path + suffix
                if os.path.exists(part):
                    try:
                        os.remove(part)
                    except OSError:
                        pass
            return False
        except Exception as e:
            logger.error(f"[{video.title}] 下载失败: {e}")
            return False

    @staticmethod
    def _resolve_download_url(video: VideoHanime1) -> str:
        from iwaratownx.core.browser_engine import get_browser_engine
        from iwaratownx.core.data_manager import get_data_manager

        if get_data_manager().is_using_cloudscraper:
            return video.direct_url

        download_link = get_browser_engine().get_download_link(
            video.direct_url, video.stitle
        )
        if not download_link:
            logger.error(f"[{video.title}] 无法获取下载链接")
            return ""
        return download_link


def get_download_engine() -> DownloadEngine:
    """获取 Hanime1 下载引擎单例实例。"""
    return DownloadEngine()
