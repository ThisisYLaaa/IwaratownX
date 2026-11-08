"""搜索引擎模块
负责Hanime1视频搜索功能，支持分页和多关键词搜索。
"""

import re
from typing import List, Dict
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup

import urllib3

from iwaratownx.config.settings import HOSTNAME, MAX_PAGE, MAX_VIDEOS_PER_PAGE
from iwaratownx.models.video import VideoHanime1
from iwaratownx.utils import get_logger, singleton

# 禁用不安全的HTTPS请求警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = get_logger("SearchEngine")


@singleton
class SearchEngine:
    """搜索引擎（单例模式）
    
    提供Hanime1网站的视频搜索功能，支持：
    - 关键词搜索
    - 自动分页获取
    - 结果缓存
    """

    @staticmethod
    def search_video(keyword: str, strict: bool = False) -> List[VideoHanime1]:
        """搜索视频
        
        根据关键词搜索Hanime1视频，自动遍历所有结果页。
        
        :param keyword: 搜索关键词
        :param strict: 严格模式（Hanime1中将关键词包装为[关键词]）
        :return: VideoHanime1对象列表
        """
        from iwaratownx.core.data_manager import get_data_manager
        from iwaratownx.core.cache_manager import get_cache_manager

        if strict:
            keyword = f"[{keyword}]"

        search_url: str = urljoin(HOSTNAME, "/search")
        params: Dict[str, str] = {
            "query": keyword,
            "type": "",
            "genre": "",
            "sort": "最新上市",
            "date": "",
            "duration": "",
        }

        video_list: List[VideoHanime1] = []
        current_page: int = 1

        try:
            data_manager = get_data_manager()
            cache_manager = get_cache_manager()

            for _ in range(MAX_PAGE):
                params["page"] = str(current_page)
                full_url = f"{search_url}?{urlencode(params)}"
                logger.info(f"获取搜索结果：第 {current_page} 页")

                try:
                    soup = data_manager.get_soup(full_url)
                    if not soup:
                        continue

                    page_videos = SearchEngine._parse_search_results(
                        soup, full_url, params
                    )
                    video_list.extend(page_videos)
                    cache_manager.set_cache(page_videos)

                    # 单页结果不足时停止翻页
                    if len(page_videos) < MAX_VIDEOS_PER_PAGE:
                        break
                    current_page += 1

                except Exception as e:
                    logger.error(f"处理第 {current_page} 页时出错: {e}")
                    break
            else:
                logger.info(f"搜索达到最大页数限制 ({MAX_PAGE}页)，停止搜索")

            logger.info(f"共获取到 {len(video_list)} 个视频")
            return video_list

        except Exception as e:
            logger.error(f"搜索视频时出错: {e}")
            return []

    @staticmethod
    def _parse_search_results(
        soup: BeautifulSoup, request_url: str, params: Dict[str, str]
    ) -> List[VideoHanime1]:
        """解析搜索结果页面
        
        :param soup: 搜索结果页面的BeautifulSoup对象
        :param request_url: 请求URL
        :param params: 搜索参数
        :return: 解析出的视频对象列表
        """
        video_list: List[VideoHanime1] = []

        containers = soup.select("div.video-item-container")
        for container in containers:
            video = SearchEngine._parse_single_video(container, request_url, params)
            if video:
                video_list.append(video)

        return video_list

    @staticmethod
    def _parse_single_video(
        container: BeautifulSoup, request_url: str, params: Dict[str, str]
    ) -> VideoHanime1|None:
        """解析单个视频容器
        
        :param container: 视频容器的BeautifulSoup元素
        :param request_url: 请求URL
        :param params: 搜索参数
        :return: VideoHanime1对象，解析失败返回None
        """
        # 提取标题
        title = str(container.get("title", ""))

        # 提取作者（标题中 [作者名] 部分）
        author_match = re.search(r"\[(.*?)\]", title)
        if not author_match:
            return None  # 广告或无作者信息的条目
        author = author_match.group(1)

        # 提取直链URL
        link_tag = container.select_one("a[href]")
        if not link_tag:
            return None
        direct_url: str = str(link_tag["href"])
        parent_url: str = f"{request_url}?{urlencode(params)}"

        # 提取播放量
        view_count: int = 0
        stat_items = container.select("div.stat-item")
        for stat_item in stat_items:
            text = stat_item.get_text().strip()
            if "次" in text:
                match = re.search(r"\d+(\.\d+)?", text)
                if match:
                    num = float(match.group())
                    if "万" in text:
                        num *= 10000
                    view_count = int(num)
                break

        # 提取时长
        duration_elements = container.select("div.duration")
        if not duration_elements:
            return None
        duration_text: str = duration_elements[0].get_text().strip()

        return VideoHanime1(
            {
                "title": title,
                "author": author,
                "direct_url": direct_url,
                "parent_url": parent_url,
                "view": view_count,
                "duration": duration_text,
            }
        )


def get_search_engine():
    """获取搜索引擎单例实例
    
    :return: SearchEngine实例
    """
    return SearchEngine()
