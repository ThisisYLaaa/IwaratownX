"""视频数据模型模块
定义 VideoHanime1、VideoIwara 以及文件/时长/批量检测工具函数。
"""

from __future__ import annotations

import datetime
import os
import re
from typing import Dict, Iterable, Optional, Union

from bs4 import BeautifulSoup

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger

logger = get_logger("VideoModel")

# 日期格式校验：YYYY-MM-DD
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATE_IN_TEXT_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_ILLEGAL_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str, fallback: str = "Untitled") -> str:
    """清理 Windows 文件名/目录名中的非法字符。"""
    cleaned = _ILLEGAL_FILENAME_CHARS.sub("_", (name or "").strip())
    cleaned = cleaned.rstrip(". ")
    return cleaned or fallback


def is_valid_date(value: str) -> bool:
    """校验字符串是否为合法的 YYYY-MM-DD 日期。"""
    if not value or not DATE_PATTERN.match(value):
        return False
    try:
        datetime.datetime.strptime(value, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def parse_duration_seconds(duration: Union[int, float, str, None]) -> int:
    """将整数秒数或 ``MM:SS`` / ``HH:MM:SS`` 文本转换为秒数。"""
    if duration is None or duration == "":
        return 0
    if isinstance(duration, (int, float)):
        return max(0, int(duration))
    text = str(duration).strip()
    if text.isdigit():
        return max(0, int(text))
    parts = text.split(":")
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return 0
    if len(nums) == 2:
        return max(0, nums[0] * 60 + nums[1])
    if len(nums) == 3:
        return max(0, nums[0] * 3600 + nums[1] * 60 + nums[2])
    return 0


def format_duration(duration: Union[int, float, str, None]) -> str:
    """格式化时长为 ``MM:SS`` 或 ``H:MM:SS``。"""
    seconds = parse_duration_seconds(duration)
    if seconds <= 0:
        if isinstance(duration, str) and ":" in duration:
            return duration.strip()
        return "未知"
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def check_downloaded_batch(videos: Iterable[Union["VideoHanime1", "VideoIwara"]]) -> Dict[str, bool]:
    """按目录分组执行一次 ``os.scandir`` 批量检测下载状态，避免逐条 stat 卡顿。"""
    grouped: Dict[str, list] = {}
    result: Dict[str, bool] = {}

    for video in videos:
        url = video.direct_url
        if not video.stitle or video.stitle == "no_date":
            result[url] = False
            continue
        grouped.setdefault(video.download_path, []).append(video)

    for folder, items in grouped.items():
        if not folder or not os.path.isdir(folder):
            for v in items:
                result[v.direct_url] = False
            continue
        try:
            existing_names = {
                entry.name
                for entry in os.scandir(folder)
                if entry.is_file()
            }
        except OSError:
            existing_names = set()

        for v in items:
            result[v.direct_url] = v.stitle in existing_names

    return result


class VideoHanime1:
    """Hanime1 视频数据模型。"""

    def __init__(self, data: dict) -> None:
        try:
            from iwaratownx.core import get_cache_manager, get_settings_manager

            self.source: str = "hanime1"
            self.direct_url: str = data["direct_url"]
            self.parent_url: str = data["parent_url"]
            self.author: str = str(data["author"]).strip()
            self.title: str = sanitize_filename(str(data["title"]))

            self.duration: Union[int, str] = data.get("duration", 0)
            self.duration_seconds: int = parse_duration_seconds(self.duration)
            self.duration_text: str = format_duration(self.duration)
            self.view: int = int(data.get("view", 0) or 0)
            self.thumbnail_url: str = str(data.get("thumbnail_url", "") or "")
            self.relative_time: str = str(data.get("relative_time", "") or "")
            self.like_rate: str = str(data.get("like_rate", "") or "")

            raw_date = str(data.get("date", "") or "").strip()
            if not is_valid_date(raw_date):
                cached_date = str(
                    get_cache_manager().get_cache(self.direct_url).get("date", "")
                    or ""
                ).strip()
                raw_date = cached_date if is_valid_date(cached_date) else ""

            self.date: str = raw_date
            safe_author = sanitize_filename(self.author, fallback="Unknown")
            base_dir = get_settings_manager().settings.get("download_path", "")
            self.download_path: str = os.path.join(base_dir, safe_author)

            self.stitle: str = (
                f"[{self.date}]{self.title}.mp4"
                if is_valid_date(self.date)
                else "no_date"
            )
        except KeyError as e:
            logger.error(f"创建 VideoHanime1 失败，缺少必要字段: {e}")
            raise

    @property
    def local_file_path(self) -> str:
        """返回本地目标视频完整路径。"""
        return os.path.join(self.download_path, self.stitle)

    def is_downloaded(self) -> bool:
        """检查本地视频文件是否已存在。"""
        return self.stitle != "no_date" and os.path.exists(self.local_file_path)

    def get(self, key: str, default: str = "") -> str:
        """兼容旧字典式属性访问。"""
        return self.__dict__.get(key, default)

    def get_updated_at_timestamp(self) -> float:
        """获取上传日期的时间戳，无法解析时返回 0.0。"""
        if is_valid_date(self.date):
            try:
                return datetime.datetime.strptime(self.date, "%Y-%m-%d").timestamp()
            except ValueError:
                pass
        return 0.0

    def update_date_from_url(self) -> bool:
        """从视频详情页抓取上传日期并同步缓存。"""
        from iwaratownx.core import get_cache_manager, get_data_manager

        if is_valid_date(self.date):
            self.stitle = f"[{self.date}]{self.title}.mp4"
            return True

        soup: Optional[BeautifulSoup] = get_data_manager().get_soup(
            self.direct_url, wait_element=ElementTags.DESCRIPTION
        )
        if not soup:
            return False

        desc_div = soup.find("div", class_=ElementTags.DESCRIPTION)
        if not desc_div:
            return False

        match = _DATE_IN_TEXT_PATTERN.search(desc_div.get_text(" ", strip=True))
        if not match or not is_valid_date(match.group()):
            return False

        self.date = match.group()
        self.stitle = f"[{self.date}]{self.title}.mp4"
        get_cache_manager().set_cache([self])
        return True

    def update_date_from_title(self) -> bool:
        """仅当标题中明确包含 ``[YYYY-MM-DD]`` 时提取日期。"""
        from iwaratownx.core import get_cache_manager

        match = re.search(r"\[(\d{4}-\d{2}-\d{2})\]", self.title)
        if not match or not is_valid_date(match.group(1)):
            return False

        self.date = match.group(1)
        self.stitle = f"[{self.date}]{self.title}.mp4"
        get_cache_manager().set_cache([self])
        return True


class VideoIwara:
    """Iwara 视频数据模型，与 VideoHanime1 保持统一界面接口。"""

    def __init__(self, data: dict, download_path: str = "") -> None:
        from iwaratownx.core import get_settings_manager

        self.source: str = "iwara"
        self.id: str = str(data["id"])
        self.title: str = sanitize_filename(str(data.get("title", "") or ""))

        user_info = data.get("user") or {}
        self.author: str = str(user_info.get("name", "Unknown") or "Unknown").strip()
        self.author_id: str = str(user_info.get("id", "") or "")
        self.author_username: str = str(user_info.get("username", "") or "")

        file_info = data.get("file") or {}
        self.file_id: str = str(file_info.get("id", "") or "")
        self.duration: int = int(file_info.get("duration", 0) or 0)
        self.duration_seconds: int = self.duration
        self.duration_text: str = format_duration(self.duration)
        self.file_size: int = int(file_info.get("size", 0) or 0)
        self.file_width: int = int(file_info.get("width", 0) or 0)
        self.file_height: int = int(file_info.get("height", 0) or 0)

        self.view: int = int(data.get("numViews", 0) or 0)
        self.likes: int = int(data.get("numLikes", 0) or 0)
        self.comments: int = int(data.get("numComments", 0) or 0)
        self.rating: str = str(data.get("rating", "") or "")
        self.thumbnail: int = int(data.get("thumbnail", 0) or 0)
        self.slug: str = str(data.get("slug", "") or "")
        self.thumbnail_url: str = (
            f"https://files.iwara.tv/image/thumbnail/{self.file_id}/"
            f"thumbnail-{self.thumbnail:02d}.jpg"
            if self.file_id
            else ""
        )

        created_at: str = str(data.get("createdAt", "") or "")
        candidate_date = created_at[:10] if len(created_at) >= 10 else ""
        self.date: str = candidate_date if is_valid_date(candidate_date) else ""

        self.direct_url: str = f"https://www.iwara.tv/video/{self.id}"
        self.parent_url: str = (
            f"https://www.iwara.tv/profile/{self.author_username}"
            if self.author_username
            else "https://www.iwara.tv"
        )
        self.tags: list = [
            tag["id"] for tag in (data.get("tags") or []) if isinstance(tag, dict) and "id" in tag
        ]

        base_path = download_path or get_settings_manager().settings.get(
            "iwara_download_path",
            os.path.join(os.path.expanduser("~"), "Iwara_Downloads"),
        )
        safe_author = sanitize_filename(self.author, fallback="Unknown")
        self.download_path: str = os.path.join(base_path, safe_author)

        if self.date:
            self.stitle: str = f"[{self.date}]{self.title}.mp4"
        else:
            self.stitle = f"{self.title}.mp4"

    @property
    def local_file_path(self) -> str:
        """返回本地目标视频完整路径。"""
        return os.path.join(self.download_path, self.stitle)

    def is_downloaded(self) -> bool:
        """检查本地视频文件是否已存在。"""
        return os.path.exists(self.local_file_path)

    def get(self, key: str, default: str = "") -> str:
        """兼容旧字典式属性访问。"""
        return self.__dict__.get(key, default)
