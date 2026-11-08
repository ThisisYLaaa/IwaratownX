"""视频数据模型模块
定义VideoHanime1数据类，封装Hanime1视频的所有属性和行为。
"""

import re
import os
import datetime
from typing import Any, Dict, Optional

from bs4 import BeautifulSoup

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger

logger = get_logger("VideoModel")


class VideoHanime1:
    """Hanime1视频数据模型
    
    封装视频的元数据信息，包括标题、作者、URL、日期等，
    并提供日期更新和序列化功能。
    
    :param data: 视频数据字典，必须包含 direct_url, parent_url, author, title
    """

    def __init__(self, data: dict) -> None:
        """初始化视频对象
        
        :param data: 视频数据字典
            必须字段:
                - direct_url: 视频直链URL
                - parent_url: 父页面URL
                - author: 作者名称
                - title: 视频标题
            可选字段:
                - duration: 时长（秒）
                - view: 播放量
                - date: 上传日期 (YYYY-MM-DD)
        :raises KeyError: 缺少必要字段时抛出
        """
        try:
            from iwaratownx.core import get_settings_manager, get_cache_manager

            self.direct_url: str = data["direct_url"]
            self.parent_url: str = data["parent_url"]
            self.author: str = data["author"]
            self.title: str = data["title"]
            # 清理标题中的非法文件名字符
            self.title = re.sub(r'[\/*?:"<>|]', "_", self.title)

            self.duration: int = data.get("duration", 0)  # 单位：秒
            self.view: int = data.get("view", 0)  # 播放量
            self.date: str = data.get("date", "")  # 上传日期
            self.download_path: str = os.path.join(
                get_settings_manager().settings["download_path"], self.author
            )

            # 生成带日期的保存文件名
            self.stitle: str = "no_date"
            if not self.date:
                self.date = get_cache_manager().get_cache(self.direct_url).get("date", "")
            if self.date:
                self.stitle = f"[{self.date}]{self.title}.mp4"

        except KeyError as e:
            logger.error(f"创建视频对象失败，缺少必要字段: {e}")
            raise

    def get(self, key: str, default: str = "") -> str:
        """获取视频属性值
        
        :param key: 属性名
        :param default: 默认值
        :return: 属性值
        """
        return self.__dict__.get(key, default)

    def get_updated_at_timestamp(self) -> float:
        """获取上传日期的时间戳
        
        :return: Unix时间戳，无法解析时返回0.0
        """
        try:
            if self.date:
                return datetime.datetime.strptime(self.date, "%Y-%m-%d").timestamp()
        except ValueError:
            pass
        return 0.0

    def update_date_from_url(self) -> bool:
        """从视频详情页获取上传日期
        
        通过网络请求获取视频详情页，解析上传日期信息。
        
        :return: 是否成功获取日期
        """
        from iwaratownx.core import get_data_manager, get_cache_manager

        if self.date:
            return True

        soup: Optional[BeautifulSoup] = get_data_manager().get_soup(self.direct_url)
        if not soup:
            return False

        desc_div = soup.find("div", class_=ElementTags.DESCRIPTION)
        if not desc_div:
            return False

        match = re.search(r"\d{4}-\d{2}-\d{2}", desc_div.text)
        if match:
            self.date = match.group()

        self.stitle = f"[{self.date}]{self.title}.mp4"
        get_cache_manager().set_cache([self])
        return True

    def update_date_from_title(self) -> bool:
        """从视频标题中提取上传日期
        
        解析标题中 [YYYY-MM-DD] 格式的日期信息。
        非必要请勿使用此方法。
        
        :return: 是否成功提取日期
        """
        from iwaratownx.core import get_cache_manager

        match = re.search(r"\[(.*?)\]", self.title)
        if match:
            self.date = match.group(1)

        self.stitle = f"[{self.date}]{self.title}.mp4"
        get_cache_manager().set_cache([self])
        return True


class VideoIwara:
    """Iwara视频数据模型
    
    封装Iwara API返回的视频元数据，与VideoHanime1保持相同接口，
    以便在主界面中统一使用。
    
    :param data: Iwara API返回的视频数据字典
    :param download_path: 下载保存路径
    """

    def __init__(self, data: dict, download_path: str = "") -> None:
        self.source = "iwara"
        self.id: str = data["id"]
        self.title: str = data.get("title", "")
        # 清理标题中的非法文件名字符
        self.title = re.sub(r'[\/*?:"<>|]', "_", self.title)

        user_info = data.get("user", {})
        self.author: str = user_info.get("name", "Unknown")
        self.author_id: str = user_info.get("id", "")
        self.author_username: str = user_info.get("username", "")

        file_info = data.get("file", {})
        self.file_id: str = file_info.get("id", "")
        self.duration: int = file_info.get("duration", 0)  # seconds
        self.file_size: int = file_info.get("size", 0)
        self.file_width: int = file_info.get("width", 0)
        self.file_height: int = file_info.get("height", 0)

        self.view: int = data.get("numViews", 0)
        self.likes: int = data.get("numLikes", 0)
        self.comments: int = data.get("numComments", 0)
        self.rating: str = data.get("rating", "")
        self.thumbnail: int = data.get("thumbnail", 0)
        self.slug: str = data.get("slug", "")

        # 日期 (ISO格式 → YYYY-MM-DD)
        created_at: str = data.get("createdAt", "")
        self.date: str = created_at[:10] if created_at else ""

        # URL
        self.direct_url: str = f"https://www.iwara.tv/video/{self.id}"
        self.parent_url: str = f"https://www.iwara.tv/user/{self.author_username}"

        # 标签
        self.tags: list = [tag["id"] for tag in data.get("tags", [])]

        # 下载路径
        from iwaratownx.core import get_settings_manager
        base_path = download_path or get_settings_manager().settings.get(
            "iwara_download_path",
            os.path.join(os.path.expanduser("~"), "Iwara_Downloads")
        )
        self.download_path: str = os.path.join(base_path, self.author)

        # 保存文件名
        self.stitle: str = "no_date"
        if self.date:
            self.stitle = f"[{self.date}]{self.title}.mp4"
        else:
            self.stitle = f"{self.title}.mp4"

    def get(self, key: str, default: str = "") -> str:
        """获取视频属性值"""
        return self.__dict__.get(key, default)
