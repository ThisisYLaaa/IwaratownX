"""Hanime1 搜索引擎模块
负责 Hanime1 视频搜索、结果解析、繁体/简体播放量解析与延迟批量缓存。
"""

from __future__ import annotations

import re
import threading
from typing import Callable, Dict, List, Optional
from urllib.parse import urlencode, urljoin

import urllib3
from bs4 import BeautifulSoup

from iwaratownx.config.settings import HOSTNAME, MAX_PAGE, MAX_VIDEOS_PER_PAGE
from iwaratownx.models.video import VideoHanime1
from iwaratownx.utils import get_logger, singleton

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = get_logger("SearchEngine")


@singleton
class SearchEngine:
    """Hanime1 搜索引擎（单例模式）。"""

    @staticmethod
    def search_video(
        keyword: str,
        strict: bool = False,
        progress_callback: Optional[Callable[[int, int, int], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> List[VideoHanime1]:
        """根据关键词搜索 Hanime1 视频并自动翻页。

        :param keyword: 搜索关键词
        :param strict: 严格模式（包装为 ``[关键词]``）
        :param progress_callback: 可选回调 ``callback(current_page, max_page, total_found)``
        :param cancel_event: 可选取消事件
        """
        from iwaratownx.core.cache_manager import get_cache_manager
        from iwaratownx.core.data_manager import get_data_manager
        from iwaratownx.core.settings_manager import get_settings_manager

        query = keyword.strip()
        if not query:
            return []
        if strict and not (query.startswith("[") and query.endswith("]")):
            query = f"[{query}]"

        settings = get_settings_manager().settings
        hostname = str(settings.get("hostname", HOSTNAME) or HOSTNAME).rstrip("/")
        max_page = int(settings.get("max_page", MAX_PAGE) or MAX_PAGE)
        max_page = max(1, min(max_page, 100))

        search_url: str = urljoin(hostname + "/", "search")
        params: Dict[str, str] = {
            "query": query,
            "type": "",
            "genre": "",
            "sort": "最新上市",
            "date": "",
            "duration": "",
        }

        video_list: List[VideoHanime1] = []
        seen_urls: set[str] = set()
        data_manager = get_data_manager()
        cache_manager = get_cache_manager()

        try:
            for current_page in range(1, max_page + 1):
                if cancel_event and cancel_event.is_set():
                    logger.info("Hanime1 搜索已取消")
                    break

                page_params = dict(params, page=str(current_page))
                full_url = f"{search_url}?{urlencode(page_params)}"
                logger.info(f"获取 Hanime1 搜索结果: 第 {current_page} 页")

                soup = data_manager.get_soup(full_url)
                if not soup:
                    break

                page_videos = SearchEngine._parse_search_results(soup, full_url)
                new_videos: List[VideoHanime1] = []
                for v in page_videos:
                    if v.direct_url not in seen_urls:
                        seen_urls.add(v.direct_url)
                        video_list.append(v)
                        new_videos.append(v)

                if new_videos:
                    cache_manager.set_cache(new_videos, auto_save=False)

                if progress_callback:
                    progress_callback(current_page, max_page, len(video_list))

                raw_cards = soup.select("div.video-item-container")
                if not raw_cards or len(raw_cards) < MAX_VIDEOS_PER_PAGE:
                    break
            else:
                logger.info(f"搜索达到最大页数限制 ({max_page} 页)")

        except Exception as e:
            logger.error(f"搜索视频时出错: {e}")
        finally:
            cache_manager.flush()

        logger.info(f"Hanime1 搜索完成，共获取到 {len(video_list)} 个视频")
        return video_list

    @staticmethod
    def _parse_search_results(
        soup: BeautifulSoup, request_url: str
    ) -> List[VideoHanime1]:
        """解析搜索结果页面中所有视频卡片。"""
        video_list: List[VideoHanime1] = []
        for container in soup.select("div.video-item-container"):
            video = SearchEngine._parse_single_video(container, request_url)
            if video:
                video_list.append(video)
        return video_list

    @staticmethod
    def _parse_single_video(
        container: BeautifulSoup, request_url: str
    ) -> Optional[VideoHanime1]:
        """解析单个视频容器节点，自动过滤赞助商/广告卡片。"""
        link_tag = container.select_one("a[href]")
        if not link_tag:
            return None
        direct_url = str(link_tag.get("href", "") or "").strip()
        if not direct_url or "/watch" not in direct_url:
            return None

        # 过滤赞助商广告
        stat_items = container.select("div.stat-item")
        for stat in stat_items:
            txt = stat.get_text(strip=True)
            if "贊助商" in txt or "赞助商" in txt:
                return None

        title = str(container.get("title", "") or "").strip()
        if not title:
            title_el = container.select_one("div.title")
            title = title_el.get_text(strip=True) if title_el else ""
        if not title:
            return None

        # 提取作者：优先匹配标题前缀 [Author]，其次读取副标题作者链接
        author = ""
        author_match = re.search(r"\[(.*?)\]", title)
        if author_match:
            author = author_match.group(1).strip()
        else:
            subtitle_link = container.select_one("div.subtitle a")
            if subtitle_link:
                author = subtitle_link.get_text(strip=True)
        if not author:
            return None

        # 播放量与好评率
        view_count = 0
        like_rate = ""
        for stat_item in stat_items:
            text = stat_item.get_text(" ", strip=True)
            if "%" in text and not like_rate:
                pct_match = re.search(r"\d+%", text)
                if pct_match:
                    like_rate = pct_match.group()
            if "次" in text:
                num_match = re.search(r"\d+(?:\.\d+)?", text)
                if num_match:
                    num = float(num_match.group())
                    if "万" in text or "萬" in text:
                        num *= 10000
                    elif "亿" in text or "億" in text:
                        num *= 100000000
                    view_count = int(num)

        # 时长
        duration_el = container.select_one("div.duration")
        if not duration_el:
            return None
        duration_text = duration_el.get_text(strip=True)

        # 缩略图与相对时间
        thumb_el = container.select_one("img.main-thumb")
        thumbnail_url = str(thumb_el.get("src", "") or "") if thumb_el else ""
        rel_el = container.select_one("span.subtitle-time")
        relative_time = (
            rel_el.get_text(strip=True).lstrip("•· ").strip() if rel_el else ""
        )

        return VideoHanime1(
            {
                "title": title,
                "author": author,
                "direct_url": direct_url,
                "parent_url": request_url,
                "view": view_count,
                "duration": duration_text,
                "thumbnail_url": thumbnail_url,
                "relative_time": relative_time,
                "like_rate": like_rate,
            }
        )


def get_search_engine() -> SearchEngine:
    """获取 Hanime1 搜索引擎单例实例。"""
    return SearchEngine()
