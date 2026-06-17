import re
from bs4 import BeautifulSoup
from urllib.parse import urlencode, urljoin

import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from util.Iclass import Video_Hanime1
from util.initial_settings import *
from util import get_logger
from util.singleton import singleton
logger = get_logger("Search Engine")

# 禁用不安全的HTTPS请求警告
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

@singleton
class ES:
    @staticmethod
    def search_video(kw: str) -> list[Video_Hanime1]:
        """搜索视频
        :param kw: 搜索关键词
        :return: 视频列表
        """
        search_url: str = urljoin(HOSTNAME, f"/search")

        # query=keyword&type=&genre=&sort=&date=&duration=
        params: dict[str, str|int] = {"query": kw,"type": "","genre": "","sort": "最新上市","date": "","duration": "",}

        video_list: list[Video_Hanime1] = []
        current_page: int = 1
        try:
            # 延迟导入以避免循环依赖
            from EM import get_MD, get_MC
            for _ in range(MAX_PAGE):
                params["page"] = current_page
                logger.info(f"获取搜索结果页面 第{current_page}页")

                full_url = f"{search_url}?{urlencode(params)}"

                try:
                    soup = get_MD().get_soup(full_url)
                    if not soup: continue
                    cv = ES._parse_videoitems(soup, full_url, params)
                    video_list.extend(cv)
                    get_MC().set_cache(cv)

                    if len(cv) < THE_MAX_PAGE_IN_SEARCH: break
                    current_page += 1
                except Exception as e:
                    logger.error(f"处理第{current_page}页时出现问题: {e}")
                    break
            else:
                logger.info(f"搜索达到上限{MAX_PAGE}页, 暂停搜索")
            
            logger.info(f"共获取到{len(video_list)}个视频")
            return video_list
        
        except Exception as e:
            logger.error(f"搜索视频时出现问题: {e}")
            return []
    
    @staticmethod
    def _parse_videoitems(soup: BeautifulSoup, get_url: str, params: dict) -> list[Video_Hanime1]:
        """解析视频列表
        :param soup: 网页内容
        :param get_url: 获取视频详情的URL
        :param params: 搜索参数
        :return: 视频列表
        """
        video_list: list[Video_Hanime1] = []
        div_video_item_containers: list = soup.select("div.video-item-container")
        for div_v in div_video_item_containers:
            # 查找标题
            title = str(div_v.get("title", ""))
            
            # 查找作者
            author = re.search(r"\[(.*?)\]", title); author = author.group(1) if author else ""
            if not author: continue  # 广告

            # 查找链接
            a_tag = div_v.select_one("a[href]")
            if not a_tag: continue
            direct_url: str = str(a_tag["href"])
            parant_url: str = f"{get_url}?{urlencode(params)}"

            # 查找播放量
            div_stat_items: list = div_v.select("div.stat-item")
            for div_s in div_stat_items:
                text: str = div_s.get_text().strip()
                if "次" in text:
                    re_result = re.search(r"\d+(\.\d+)?", text)
                    if not re_result: continue
                    num = float(re_result.group())
                    if "万" in text: num = num * 10000
                    break
            
            # 查找时长
            div_duration: list = div_v.select("div.duration")
            if not div_duration: continue
            duration: str = div_duration[0].get_text().strip()

            video_list.append(Video_Hanime1({
                "title": title,
                "author": author,
                "direct_url": direct_url,
                "parent_url": parant_url,
                "num": num,
                "duration": duration,
            }))
        
        return video_list
               
def get_ES() -> ES:
    return ES()