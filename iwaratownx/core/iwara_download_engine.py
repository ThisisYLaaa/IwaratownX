"""Iwara 下载引擎模块
负责 Iwara 视频的多线程并行下载与实时进度上报。
"""

from __future__ import annotations

import os
import threading
from typing import Callable, Optional

from iwaratownx.core.iwara_search_engine import get_iwara_client
from iwaratownx.models.video import VideoIwara
from iwaratownx.utils import get_logger, singleton

logger = get_logger("IwaraDownloadEngine")


@singleton
class IwaraDownloadEngine:
    """Iwara 下载引擎（单例模式，支持真并发下载）。"""

    @staticmethod
    def download(
        video: VideoIwara,
        progress_callback: Optional[Callable[[float, str, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> bool:
        """下载单个 Iwara 视频。"""
        if cancel_event and cancel_event.is_set():
            return False

        os.makedirs(video.download_path, exist_ok=True)
        save_path = os.path.join(video.download_path, video.stitle)

        if os.path.exists(save_path):
            logger.info(f"[{video.title}] 文件已存在，跳过下载")
            if progress_callback:
                progress_callback(100.0, "", "已存在")
            return True

        try:
            from iwaratownx.core import get_settings_manager

            settings = get_settings_manager().settings
            quality = str(settings.get("iwara_quality", "Source") or "Source")
            client = get_iwara_client()

            if not client.token:
                email = str(settings.get("iwara_email", "") or "").strip()
                password = str(settings.get("iwara_password", "") or "")
                if email and password:
                    ok, msg = client.login(email, password)
                    if not ok:
                        logger.warning(f"[{video.title}] 自动登录失败: {msg}，尝试匿名下载")

            return client.download_video(
                video_id=video.id,
                save_path=save_path,
                quality=quality,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
            )
        except Exception as e:
            logger.error(f"[{video.title}] 下载失败: {e}")
            return False


def get_iwara_download_engine() -> IwaraDownloadEngine:
    """获取 Iwara 下载引擎单例实例。"""
    return IwaraDownloadEngine()
