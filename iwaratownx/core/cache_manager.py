"""缓存管理器模块
负责管理视频元数据的本地缓存，减少重复网络请求。
"""

import json
import os
import re
import sys

from iwaratownx.config.settings import CACHE_FILENAME
from iwaratownx.utils import get_logger, singleton

logger = get_logger("CacheManager")

# 日期格式正则：YYYY-MM-DD
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# stitle 中日期重复的模式：[YYYY-MM-DD][YYYY-MM-DD]
_DUPLICATE_DATE_PATTERN = re.compile(r"^\[(\d{4}-\d{2}-\d{2})\]\[\1\]")


@singleton
class CacheManager:
    """缓存管理器（单例模式）
    
    管理视频元数据的持久化缓存，以视频URL为键，
    存储视频的日期、标题等元数据。
    """

    def __init__(self) -> None:
        self.cache: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        """从文件加载缓存数据"""
        logger.info("开始加载缓存")
        try:
            with open(CACHE_FILENAME, "r", encoding="utf-8") as f:
                self.cache = json.load(f)
            logger.info("缓存加载成功")
            return
        except FileNotFoundError:
            logger.error("缓存文件不存在")
        except json.JSONDecodeError:
            logger.error("缓存文件格式错误")
        except Exception as e:
            logger.error(f"加载缓存时发生未知错误: {e}")

        # 缓存文件损坏时清理并重置
        if os.path.exists(CACHE_FILENAME):
            os.remove(CACHE_FILENAME)
            logger.info("已删除损坏的缓存文件")
        self.cache = {}

    def save(self) -> None:
        """保存缓存到文件"""
        logger.info("开始保存缓存")
        try:
            with open(CACHE_FILENAME, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=4)
            logger.info("缓存保存成功")
        except PermissionError as e:
            logger.error(f"保存缓存时权限错误: {e}")
        except IOError as e:
            logger.error(f"保存缓存时IO错误: {e}")
        except Exception as e:
            logger.error(f"保存缓存时发生未知错误: {e}")

    def get_cache(self, url: str) -> dict:
        """获取指定URL的缓存数据
        
        :param url: 视频URL
        :return: 缓存的视频数据字典，未找到时返回空字典
        """
        return self.cache.get(url, {})

    def set_cache(self, videos: list) -> None:
        """更新视频缓存
        
        将VideoHanime1对象列表的元数据合并到缓存中。
        只更新非空字段，保留已有的有效数据。
        
        :param videos: VideoHanime1对象列表
        """
        from iwaratownx.models.video import VideoHanime1

        for video in videos:
            url = video.direct_url
            if url not in self.cache:
                self.cache[url] = {}

            for key, value in video.__dict__.items():
                if value:  # 只缓存非空值
                    self.cache[url][key] = value

        self.save()

    def find_invalid_dates(self) -> list[tuple[str, str, str]]:
        """查找缓存中日期/stitle有问题的条目

        检测三种错误：
        1. date 值不符合 YYYY-MM-DD 格式（如作者名）
        2. stitle 中日期重复 [date][date]（上次错误修复导致的）
        3. 缓存 stitle 已正确，但本地文件名仍是重复日期格式

        :return: (url, 错误类型, 错误值) 列表
                 错误类型: "bad_date"、"duplicate_stitle" 或 "local_dup_file"
        """
        import os

        invalid = []
        for url, data in self.cache.items():
            date = data.get("date", "")
            stitle = data.get("stitle", "")

            # 检测1: date 值非空但不符合日期格式
            if date and not _DATE_PATTERN.match(date):
                invalid.append((url, "bad_date", date))
                continue

            # 检测2: stitle 中日期重复
            if stitle and _DUPLICATE_DATE_PATTERN.match(stitle):
                match = _DUPLICATE_DATE_PATTERN.match(stitle)
                invalid.append((url, "duplicate_stitle", match.group(1)))
                continue

            # 检测3: 缓存 stitle 已正确，但本地文件名仍是重复日期格式
            if date and _DATE_PATTERN.match(date) and stitle:
                download_path = data.get("download_path", "")
                if download_path and os.path.isdir(download_path):
                    dup_prefix = f"[{date}][{date}]"
                    try:
                        for fname in os.listdir(download_path):
                            if fname.startswith(dup_prefix) and fname.endswith(".mp4"):
                                invalid.append((url, "local_dup_file", date))
                                break
                    except OSError:
                        pass

        return invalid

    def _rebuild_stitle(self, url: str, correct_date: str) -> tuple[str, str]:
        """用 title 重新构建 stitle 并重命名本地文件

        :param url: 缓存键
        :param correct_date: 正确的日期
        :return: (old_stitle, new_stitle)
        """
        import os

        old_stitle = self.cache[url].get("stitle", "")
        title = self.cache[url].get("title", "")
        new_stitle = f"[{correct_date}]{title}.mp4" if title else ""

        if not new_stitle:
            return old_stitle, new_stitle

        if new_stitle != old_stitle:
            self.cache[url]["stitle"] = new_stitle

        # 修复本地文件：在 download_path 中查找以 [date][date] 开头的旧文件
        download_path = self.cache[url].get("download_path", "")
        if download_path and os.path.isdir(download_path):
            new_file = os.path.join(download_path, new_stitle)
            # 如果正确文件已存在，无需操作
            if not os.path.exists(new_file):
                # 扫描目录中以 [date][date] 开头的 mp4 文件
                dup_prefix = f"[{correct_date}][{correct_date}]"
                try:
                    for fname in os.listdir(download_path):
                        if fname.startswith(dup_prefix) and fname.endswith(".mp4"):
                            old_file = os.path.join(download_path, fname)
                            try:
                                os.rename(old_file, new_file)
                                logger.info(f"  文件重命名: {fname} → {new_stitle}")
                            except OSError as e:
                                logger.warning(f"  文件重命名失败: {e}")
                            break
                except OSError as e:
                    logger.warning(f"  扫描目录失败: {e}")

        return old_stitle, new_stitle

    def fix_invalid_dates(self, progress_callback=None) -> tuple[int, int]:
        """修复缓存中错误的日期值和 stitle

        对三种错误分别处理：
        1. date 非法: 访问视频页面获取正确日期，更新 date 并重建 stitle
        2. stitle 日期重复: date 已正确，用 title 重建 stitle（无需网络请求）
        3. 本地文件名重复: 缓存已正确，本地文件仍是旧格式，直接重命名

        :param progress_callback: 可选回调函数 callback(current, total, url, success)
        :return: (修复成功数, 修复失败数)
        """
        from iwaratownx.core.data_manager import get_data_manager
        from iwaratownx.config.settings import ElementTags

        invalid_entries = self.find_invalid_dates()
        total = len(invalid_entries)
        if total == 0:
            logger.info("缓存中未发现日期或 stitle 错误")
            return 0, 0

        logger.info(f"发现 {total} 条错误缓存记录，开始修复")

        success_count = 0
        fail_count = 0

        for idx, (url, error_type, error_value) in enumerate(invalid_entries, 1):
            title = self.cache[url].get("title", "未知")

            # 错误类型2/3: stitle 重复 或 本地文件名重复，date 已正确，只需重建 stitle
            if error_type in ("duplicate_stitle", "local_dup_file"):
                logger.info(f"[{idx}/{total}] 重建 stitle: {title} (日期: {error_value})")
                try:
                    self._rebuild_stitle(url, error_value)
                    logger.info(f"  修复成功")
                    success_count += 1
                    if progress_callback:
                        progress_callback(idx, total, url, True)
                except Exception as e:
                    logger.error(f"  修复失败: {e}")
                    fail_count += 1
                    if progress_callback:
                        progress_callback(idx, total, url, False)
                continue

            # 错误类型1: date 非法，需要访问页面获取正确日期
            logger.info(f"[{idx}/{total}] 修复日期: {title} (错误日期: {error_value})")

            try:
                soup = get_data_manager().get_soup(url)
                if not soup:
                    logger.error(f"  无法获取页面: {url}")
                    fail_count += 1
                    if progress_callback:
                        progress_callback(idx, total, url, False)
                    continue

                desc_div = soup.find("div", class_=ElementTags.DESCRIPTION)
                if not desc_div:
                    logger.error(f"  未找到描述区域: {url}")
                    fail_count += 1
                    if progress_callback:
                        progress_callback(idx, total, url, False)
                    continue

                match = re.search(r"\d{4}-\d{2}-\d{2}", desc_div.text)
                if not match:
                    logger.error(f"  未在页面中找到日期: {url}")
                    fail_count += 1
                    if progress_callback:
                        progress_callback(idx, total, url, False)
                    continue

                correct_date = match.group()
                self.cache[url]["date"] = correct_date
                self._rebuild_stitle(url, correct_date)

                logger.info(f"  修复成功: {error_value} → {correct_date}")
                success_count += 1
                if progress_callback:
                    progress_callback(idx, total, url, True)

            except Exception as e:
                logger.error(f"  修复失败: {e}")
                fail_count += 1
                if progress_callback:
                    progress_callback(idx, total, url, False)

        self.save()
        logger.info(f"修复完成: 成功 {success_count}, 失败 {fail_count}")
        return success_count, fail_count


def get_cache_manager() -> CacheManager:
    """获取缓存管理器单例实例
    
    :return: CacheManager实例
    """
    return CacheManager()
