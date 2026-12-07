"""视频数据模型模块
定义 VideoHanime1、VideoIwara 以及统一的日期前缀命名、时长与磁盘优先批量检测工具。
"""

from __future__ import annotations

import datetime
import os
import re
from typing import Dict, Iterable, Optional, Tuple, Union

from bs4 import BeautifulSoup

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger

logger = get_logger("VideoModel")

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".ts"}

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATE_IN_TEXT_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_ILLEGAL_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_LEADING_DATE_PREFIX_RE = re.compile(r"^(?:\[\d{4}-\d{2}-\d{2}\]\s*)+")
_LOCAL_DATED_FILE_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2})\]\s*(.+)$")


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


def strip_leading_date(title: str) -> str:
    """剥离标题开头一个或多个 ``[YYYY-MM-DD]`` 前缀（保留 ``[作者名]`` 等其他方括号）。"""
    return _LEADING_DATE_PREFIX_RE.sub("", (title or "").strip()).strip()


def build_video_filename(
    title: str,
    date: str = "",
    ext: str = ".mp4",
    allow_undated: bool = False,
) -> str:
    """生成统一规范的本地视频文件名：``[YYYY-MM-DD]标题.mp4``。

    :param title: 视频标题（自动剥离重复日期前缀并清理非法字符）
    :param date: 上传日期 ``YYYY-MM-DD``
    :param ext: 扩展名，默认 ``.mp4``
    :param allow_undated: 为 False 且缺少合法日期时返回空字符串
    """
    clean_title = sanitize_filename(strip_leading_date(title))
    if is_valid_date(date):
        return f"[{date}]{clean_title}{ext}"
    if allow_undated:
        return f"{clean_title}{ext}"
    return ""


def parse_local_video_filename(filename: str) -> Optional[Tuple[str, str]]:
    """解析本地视频文件名，返回 ``(日期或空串, 纯标题)``；非视频文件（如 ``.part``）返回 None。"""
    stem, ext = os.path.splitext(filename)
    if ext.lower() not in VIDEO_EXTENSIONS:
        return None
    match = _LOCAL_DATED_FILE_RE.match(stem)
    if match and is_valid_date(match.group(1)):
        return match.group(1), strip_leading_date(match.group(2))
    return "", strip_leading_date(stem)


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


def check_downloaded_batch(
    videos: Iterable[Union["VideoHanime1", "VideoIwara"]],
) -> Dict[str, bool]:
    """磁盘优先的批量下载状态检测（按目录一次 ``os.scandir``）。

    不仅比对标准命名 ``[YYYY-MM-DD]标题.mp4``，还能直接识别磁盘上已有日期前缀文件，
    当缓存缺失时自动把磁盘文件里的 ``YYYY-MM-DD`` 回填到 ``video.date``。
    """
    grouped: Dict[str, list] = {}
    result: Dict[str, bool] = {}

    for video in videos:
        grouped.setdefault(video.download_path, []).append(video)

    for folder, items in grouped.items():
        if not folder or not os.path.isdir(folder):
            for v in items:
                v._matched_local_filename = ""
                result[v.direct_url] = False
            continue

        exact_by_lower: Dict[str, str] = {}
        by_title: Dict[str, Tuple[str, str]] = {}

        try:
            for entry in os.scandir(folder):
                if not entry.is_file():
                    continue
                parsed = parse_local_video_filename(entry.name)
                if parsed is None:
                    continue
                exact_by_lower[entry.name.casefold()] = entry.name
                parsed_date, clean_title = parsed
                for key in (
                    clean_title.casefold(),
                    sanitize_filename(clean_title).casefold(),
                ):
                    existing = by_title.get(key)
                    if existing is None or (parsed_date and not existing[0]):
                        by_title[key] = (parsed_date, entry.name)
        except OSError:
            pass

        for v in items:
            v._matched_local_filename = ""
            expected_name = v.filename
            if expected_name and expected_name.casefold() in exact_by_lower:
                v._matched_local_filename = exact_by_lower[expected_name.casefold()]
                result[v.direct_url] = True
                continue

            title_key = sanitize_filename(strip_leading_date(v.title)).casefold()
            matched = by_title.get(title_key) or by_title.get(v.title.casefold())
            if matched:
                parsed_date, actual_name = matched
                v._matched_local_filename = actual_name
                if not is_valid_date(v.date) and is_valid_date(parsed_date):
                    v.date = parsed_date
                result[v.direct_url] = True
            else:
                result[v.direct_url] = False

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
            self.title: str = sanitize_filename(strip_leading_date(str(data["title"])))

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
            self._matched_local_filename: str = ""
        except KeyError as e:
            logger.error(f"创建 VideoHanime1 失败，缺少必要字段: {e}")
            raise

    @property
    def filename(self) -> str:
        """返回标准日期前缀文件名；无有效日期时返回空字符串。"""
        return build_video_filename(self.title, self.date, allow_undated=False)

    @property
    def stitle(self) -> str:
        """兼容旧属性名，始终根据当前 ``date`` 与 ``title`` 动态计算。"""
        return self.filename or "no_date"

    @property
    def local_file_path(self) -> str:
        """返回本地目标视频完整路径（优先使用磁盘已匹配文件名）。"""
        return os.path.join(
            self.download_path, self._matched_local_filename or self.stitle
        )

    def is_downloaded(self) -> bool:
        """检查本地视频文件是否已存在（支持无缓存时的磁盘标题匹配）。"""
        if self.filename and os.path.exists(
            os.path.join(self.download_path, self.filename)
        ):
            return True
        return check_downloaded_batch([self]).get(self.direct_url, False)

    def get(self, key: str, default: str = "") -> str:
        """兼容旧字典式属性访问。"""
        if key == "stitle":
            return self.stitle
        if key == "filename":
            return self.filename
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
        get_cache_manager().set_cache([self])
        return True

    def update_date_from_title(self) -> bool:
        """仅当标题中明确包含 ``[YYYY-MM-DD]`` 时提取日期。"""
        from iwaratownx.core import get_cache_manager

        match = re.search(r"\[(\d{4}-\d{2}-\d{2})\]", self.title)
        if not match or not is_valid_date(match.group(1)):
            return False

        self.date = match.group(1)
        get_cache_manager().set_cache([self])
        return True


class VideoIwara:
    """Iwara 视频数据模型，与 VideoHanime1 保持统一文件名与接口。"""

    def __init__(self, data: dict, download_path: str = "") -> None:
        from iwaratownx.core import get_settings_manager

        self.source: str = "iwara"
        self.id: str = str(data["id"])
        self.title: str = sanitize_filename(
            strip_leading_date(str(data.get("title", "") or ""))
        )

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
            tag["id"]
            for tag in (data.get("tags") or [])
            if isinstance(tag, dict) and "id" in tag
        ]

        base_path = download_path or get_settings_manager().settings.get(
            "iwara_download_path",
            os.path.join(os.path.expanduser("~"), "Iwara_Downloads"),
        )
        safe_author = sanitize_filename(self.author, fallback="Unknown")
        self.download_path: str = os.path.join(base_path, safe_author)
        self._matched_local_filename: str = ""

    @property
    def filename(self) -> str:
        """返回标准日期前缀文件名（Iwara 无日期时允许回退纯标题）。"""
        return build_video_filename(self.title, self.date, allow_undated=True)

    @property
    def stitle(self) -> str:
        return self.filename

    @property
    def local_file_path(self) -> str:
        return os.path.join(
            self.download_path, self._matched_local_filename or self.filename
        )

    def is_downloaded(self) -> bool:
        if os.path.exists(os.path.join(self.download_path, self.filename)):
            return True
        return check_downloaded_batch([self]).get(self.direct_url, False)

    def get(self, key: str, default: str = "") -> str:
        if key == "stitle":
            return self.stitle
        if key == "filename":
            return self.filename
        return self.__dict__.get(key, default)
