"""缓存管理器模块
负责管理视频元数据的本地缓存、v2 -> v3 自动迁移和异常日期修复。
"""

from __future__ import annotations

import json
import os
import re
import threading
from typing import Callable, Dict, List, Optional, Tuple

from iwaratownx.config.settings import CACHE_FILE, ElementTags, LEGACY_CACHE_FILE
from iwaratownx.models.video import is_valid_date
from iwaratownx.utils import atomic_write_json, get_logger, singleton

logger = get_logger("CacheManager")

_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DUPLICATE_DATE_PATTERN = re.compile(r"^\[(\d{4}-\d{2}-\d{2})\]\[\1\]")


@singleton
class CacheManager:
    """线程安全的视频元数据缓存管理器（单例模式）。"""

    def __init__(
        self,
        cache_file: Optional[str] = None,
        legacy_file: Optional[str] = None,
    ) -> None:
        self._lock = threading.RLock()
        self.cache_file: str = cache_file or CACHE_FILE
        self.legacy_file: str = (
            legacy_file if legacy_file is not None else LEGACY_CACHE_FILE
        )
        self.cache: Dict[str, dict] = {}
        self._dirty: bool = False
        self._load()

    def _load(self) -> None:
        """加载缓存；若新版缓存不存在且存在 v2 缓存则自动迁移。"""
        with self._lock:
            src = self.cache_file
            migrated = False
            if not os.path.exists(src) and self.legacy_file and os.path.exists(self.legacy_file):
                src = self.legacy_file
                migrated = True
                logger.info(f"检测到 v2 缓存文件，正在自动迁移: {src}")

            if os.path.exists(src):
                try:
                    with open(src, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        self.cache = data
                        logger.info(f"缓存加载成功，共 {len(self.cache)} 条记录")
                        if migrated:
                            self._dirty = True
                            self.save()
                        return
                except (json.JSONDecodeError, OSError) as e:
                    logger.error(f"缓存文件读取/解析失败: {e}")
                    if src == self.cache_file and os.path.exists(self.cache_file):
                        try:
                            os.remove(self.cache_file)
                        except OSError:
                            pass

            self.cache = {}
            self._dirty = False

    def save(self) -> None:
        """原子写入紧凑 JSON 缓存文件。"""
        with self._lock:
            try:
                atomic_write_json(self.cache_file, self.cache, compact=True)
                self._dirty = False
                logger.debug(f"缓存保存成功 ({len(self.cache)} 条)")
            except Exception as e:
                logger.error(f"保存缓存失败: {e}")

    def flush(self) -> None:
        """仅当缓存有变更时落盘。"""
        with self._lock:
            if self._dirty:
                self.save()

    @property
    def entry_count(self) -> int:
        with self._lock:
            return len(self.cache)

    def cache_file_size_bytes(self) -> int:
        """返回缓存文件大小（字节）。"""
        if os.path.exists(self.cache_file):
            try:
                return os.path.getsize(self.cache_file)
            except OSError:
                return 0
        return 0

    def get_cache(self, url: str) -> dict:
        """获取指定 URL 的缓存副本。"""
        with self._lock:
            entry = self.cache.get(url)
            return dict(entry) if entry else {}

    def set_cache(self, videos: list, auto_save: bool = True) -> None:
        """将视频元数据增量合并到缓存中。"""
        if not videos:
            return
        with self._lock:
            for video in videos:
                url = getattr(video, "direct_url", "")
                if not url:
                    continue
                entry = self.cache.setdefault(url, {})
                for key, value in video.__dict__.items():
                    if not value:
                        continue
                    # 防止无效 date 覆盖已有有效日期
                    if key == "date" and not is_valid_date(str(value)):
                        continue
                    entry[key] = value
                self._dirty = True

            if auto_save:
                self.save()

    def find_invalid_dates(self) -> List[Tuple[str, str, str]]:
        """查找缓存中日期或文件名有异常的条目。

        检测三种错误：
        1. ``bad_date``: date 非空但不符合 YYYY-MM-DD 格式
        2. ``duplicate_stitle``: stitle 含重复日期前缀 ``[date][date]``
        3. ``local_dup_file``: 缓存已正确，但本地目录下仍有重复日期文件
        """
        invalid: List[Tuple[str, str, str]] = []
        dir_cache: Dict[str, List[str]] = {}

        with self._lock:
            items = list(self.cache.items())

        for url, data in items:
            if not isinstance(data, dict):
                continue
            date = str(data.get("date", "") or "")
            stitle = str(data.get("stitle", "") or "")

            if date and not _DATE_PATTERN.match(date):
                invalid.append((url, "bad_date", date))
                continue

            if stitle:
                dup_match = _DUPLICATE_DATE_PATTERN.match(stitle)
                if dup_match:
                    invalid.append((url, "duplicate_stitle", dup_match.group(1)))
                    continue

            if date and _DATE_PATTERN.match(date) and stitle:
                download_path = str(data.get("download_path", "") or "")
                if download_path and os.path.isdir(download_path):
                    if download_path not in dir_cache:
                        try:
                            dir_cache[download_path] = os.listdir(download_path)
                        except OSError:
                            dir_cache[download_path] = []
                    dup_prefix = f"[{date}][{date}]"
                    for fname in dir_cache[download_path]:
                        if fname.startswith(dup_prefix) and fname.endswith(".mp4"):
                            invalid.append((url, "local_dup_file", date))
                            break

        return invalid

    def _rebuild_stitle(self, url: str, correct_date: str) -> Tuple[str, str]:
        """用正确日期重建 stitle 并重命名本地重复前缀文件。"""
        with self._lock:
            entry = self.cache[url]
            old_stitle = str(entry.get("stitle", "") or "")
            title = str(entry.get("title", "") or "")
            new_stitle = f"[{correct_date}]{title}.mp4" if title else ""

            if not new_stitle:
                return old_stitle, new_stitle

            if new_stitle != old_stitle:
                entry["stitle"] = new_stitle
                self._dirty = True

            download_path = str(entry.get("download_path", "") or "")

        if download_path and os.path.isdir(download_path):
            new_file = os.path.join(download_path, new_stitle)
            if not os.path.exists(new_file):
                dup_prefix = f"[{correct_date}][{correct_date}]"
                try:
                    for fname in os.listdir(download_path):
                        if fname.startswith(dup_prefix) and fname.endswith(".mp4"):
                            old_file = os.path.join(download_path, fname)
                            try:
                                os.rename(old_file, new_file)
                                logger.info(f"文件重命名: {fname} -> {new_stitle}")
                            except OSError as e:
                                logger.warning(f"文件重命名失败: {e}")
                            break
                except OSError as e:
                    logger.warning(f"扫描目录失败: {e}")

        return old_stitle, new_stitle

    def fix_invalid_dates(
        self,
        progress_callback: Optional[Callable[[int, int, str, bool], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Tuple[int, int]:
        """修复缓存中异常的日期和重复前缀文件。"""
        from iwaratownx.core.data_manager import get_data_manager

        invalid_entries = self.find_invalid_dates()
        total = len(invalid_entries)
        if total == 0:
            logger.info("缓存中未发现日期或文件名错误")
            return 0, 0

        logger.info(f"发现 {total} 条异常缓存记录，开始修复")
        success_count = 0
        fail_count = 0

        for idx, (url, error_type, error_value) in enumerate(invalid_entries, 1):
            if cancel_event and cancel_event.is_set():
                logger.info("缓存修复已取消")
                break

            with self._lock:
                title = str(self.cache.get(url, {}).get("title", "未知"))

            if error_type in ("duplicate_stitle", "local_dup_file"):
                try:
                    self._rebuild_stitle(url, error_value)
                    success_count += 1
                    ok = True
                except Exception as e:
                    logger.error(f"[{idx}/{total}] 重建 stitle 失败 ({title}): {e}")
                    fail_count += 1
                    ok = False
                if progress_callback:
                    progress_callback(idx, total, url, ok)
                continue

            # bad_date: 访问详情页提取正确日期
            ok = False
            try:
                soup = get_data_manager().get_soup(
                    url, wait_element=ElementTags.DESCRIPTION
                )
                if soup:
                    desc_div = soup.find("div", class_=ElementTags.DESCRIPTION)
                    if desc_div:
                        match = re.search(
                            r"\d{4}-\d{2}-\d{2}", desc_div.get_text(" ", strip=True)
                        )
                        if match and is_valid_date(match.group()):
                            correct_date = match.group()
                            with self._lock:
                                self.cache[url]["date"] = correct_date
                                self._dirty = True
                            self._rebuild_stitle(url, correct_date)
                            success_count += 1
                            ok = True
            except Exception as e:
                logger.error(f"[{idx}/{total}] 修复日期失败 ({title}): {e}")

            if not ok:
                fail_count += 1
            if progress_callback:
                progress_callback(idx, total, url, ok)

        self.flush()
        logger.info(f"缓存修复完成: 成功 {success_count}, 失败 {fail_count}")
        return success_count, fail_count


def get_cache_manager() -> CacheManager:
    """获取缓存管理器单例实例。"""
    return CacheManager()
