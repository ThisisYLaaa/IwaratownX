"""Iwara 搜索引擎模块
负责 Iwara 视频的关键词搜索与作者精准搜索。
"""

from __future__ import annotations

import threading
from typing import Callable, List, Optional

from iwaratownx.config.settings import MAX_PAGE
from iwaratownx.core.iwara_client import IwaraApiClient
from iwaratownx.models.video import VideoIwara
from iwaratownx.utils import get_logger, singleton

logger = get_logger("IwaraSearchEngine")

_client_lock = threading.RLock()
_iwara_client: Optional[IwaraApiClient] = None


def peek_iwara_client() -> Optional[IwaraApiClient]:
    """仅查看当前内存中的 IwaraApiClient 实例，不触发网络登录。"""
    with _client_lock:
        return _iwara_client


def get_iwara_client() -> IwaraApiClient:
    """获取全局 IwaraApiClient 实例，如配置有账号凭据则自动登录。"""
    global _iwara_client
    with _client_lock:
        if _iwara_client is None:
            from iwaratownx.core import get_settings_manager

            settings = get_settings_manager().settings
            email = str(settings.get("iwara_email", "") or "").strip()
            password = str(settings.get("iwara_password", "") or "")
            _iwara_client = IwaraApiClient(email, password)
            if email and password:
                ok, msg = _iwara_client.login()
                if not ok:
                    logger.warning(f"Iwara 自动登录失败: {msg}")
        return _iwara_client


def set_iwara_client(client: Optional[IwaraApiClient]) -> None:
    """替换全局 IwaraApiClient 实例（用于登录/退登即时切换或测试）。"""
    global _iwara_client
    with _client_lock:
        _iwara_client = client


@singleton
class IwaraSearchEngine:
    """Iwara 搜索引擎（单例模式）。"""

    @staticmethod
    def search_video(
        keyword: str,
        strict: bool = False,
        progress_callback: Optional[Callable[[int, int, int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[VideoIwara]:
        """搜索 Iwara 视频（strict=True 时优先按作者精确检索）。"""
        query = keyword.strip()
        if not query:
            return []

        client = get_iwara_client()
        if strict:
            return IwaraSearchEngine._search_by_author(
                client, query, progress_callback, cancel_event
            )
        return IwaraSearchEngine._search_by_keyword(
            client, query, progress_callback, cancel_event
        )

    @staticmethod
    def _search_by_keyword(
        client: IwaraApiClient,
        keyword: str,
        progress_callback: Optional[Callable[[int, int, int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[VideoIwara]:
        from iwaratownx.core import get_settings_manager

        max_page = int(get_settings_manager().settings.get("max_page", MAX_PAGE) or MAX_PAGE)
        max_page = max(1, min(max_page, 100))

        video_list: List[VideoIwara] = []
        seen_ids: set[str] = set()
        logger.info(f"Iwara 关键词搜索: {keyword}")

        for page in range(max_page):
            if cancel_event and cancel_event.is_set():
                logger.info("Iwara 搜索已取消")
                break
            try:
                r = client.search_videos(keyword, page=page)
                if r.status_code != 200:
                    logger.error(f"Iwara 搜索失败: HTTP {r.status_code}")
                    break
                results = r.json().get("results", [])
                if not results:
                    break
                for item in results:
                    vid = str(item.get("id", ""))
                    if vid and vid not in seen_ids:
                        seen_ids.add(vid)
                        video_list.append(VideoIwara(item))
                if progress_callback:
                    progress_callback(page + 1, max_page, len(video_list))
                if len(results) < 32:
                    break
            except Exception as e:
                logger.error(f"Iwara 搜索第 {page + 1} 页出错: {e}")
                break

        logger.info(f"Iwara 关键词搜索完成，共 {len(video_list)} 个视频")
        return video_list

    @staticmethod
    def _search_by_author(
        client: IwaraApiClient,
        author_name: str,
        progress_callback: Optional[Callable[[int, int, int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[VideoIwara]:
        from iwaratownx.core import get_settings_manager

        max_page = int(get_settings_manager().settings.get("max_page", MAX_PAGE) or MAX_PAGE)
        max_page = max(1, min(max_page, 100))

        logger.info(f"Iwara 作者搜索: {author_name}")
        try:
            r = client.search_users(author_name)
            if r.status_code != 200:
                logger.error(f"Iwara 作者搜索失败: HTTP {r.status_code}")
                return []
            users = r.json().get("results", [])
            if not users:
                logger.warning(f"未找到作者: {author_name}")
                return []

            target_lower = author_name.casefold()
            matched_user = next(
                (
                    u
                    for u in users
                    if str(u.get("name", "")).casefold() == target_lower
                    or str(u.get("username", "")).casefold() == target_lower
                ),
                users[0],
            )
            user_id = matched_user["id"]
            user_display = matched_user.get("name", author_name)
            logger.info(f"锁定作者: {user_display} (ID: {user_id})")
        except Exception as e:
            logger.error(f"搜索 Iwara 作者出错: {e}")
            return []

        video_list: List[VideoIwara] = []
        seen_ids: set[str] = set()
        for page in range(max_page):
            if cancel_event and cancel_event.is_set():
                logger.info("Iwara 作者搜索已取消")
                break
            try:
                r = client.get_videos(user=user_id, page=page)
                if r.status_code != 200:
                    logger.error(f"获取作者视频失败: HTTP {r.status_code}")
                    break
                results = r.json().get("results", [])
                if not results:
                    break
                for item in results:
                    vid = str(item.get("id", ""))
                    if vid and vid not in seen_ids:
                        seen_ids.add(vid)
                        video_list.append(VideoIwara(item))
                if progress_callback:
                    progress_callback(page + 1, max_page, len(video_list))
                if len(results) < 32:
                    break
            except Exception as e:
                logger.error(f"获取作者第 {page + 1} 页出错: {e}")
                break

        logger.info(f"Iwara 作者搜索完成，共 {len(video_list)} 个视频")
        return video_list


def get_iwara_search_engine() -> IwaraSearchEngine:
    """获取 Iwara 搜索引擎单例实例。"""
    return IwaraSearchEngine()
