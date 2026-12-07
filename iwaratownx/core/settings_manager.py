"""设置管理器模块
负责应用配置的加载、保存、v2 -> v3 自动迁移和收藏夹计数持久化。
"""

from __future__ import annotations

import copy
import json
import os
import threading
from typing import Dict, List, Optional

from iwaratownx.config.settings import (
    FAVOR_COUNTS_FILE,
    LEGACY_FAVOR_COUNTS_FILE,
    LEGACY_SETTINGS_FILE,
    SETTINGS_FILE,
    get_default_settings,
)
from iwaratownx.utils import atomic_write_json, get_logger, singleton

logger = get_logger("SettingsManager")


def _deep_merge_defaults(loaded: dict, defaults: dict) -> dict:
    """递归合并默认配置，保证新增字段和嵌套字典完整。"""
    result = copy.deepcopy(defaults)
    for key, value in loaded.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = _deep_merge_defaults(value, result[key])
        else:
            result[key] = value
    return result


@singleton
class SettingsManager:
    """线程安全的设置管理器（单例模式）。"""

    def __init__(
        self,
        settings_file: Optional[str] = None,
        legacy_file: Optional[str] = None,
        favor_counts_file: Optional[str] = None,
        legacy_favor_counts_file: Optional[str] = None,
    ) -> None:
        self._lock = threading.RLock()
        self.settings_file: str = settings_file or SETTINGS_FILE
        self.legacy_file: str = (
            legacy_file if legacy_file is not None else LEGACY_SETTINGS_FILE
        )
        self.favor_counts_file: str = favor_counts_file or FAVOR_COUNTS_FILE
        self.legacy_favor_counts_file: str = (
            legacy_favor_counts_file
            if legacy_favor_counts_file is not None
            else LEGACY_FAVOR_COUNTS_FILE
        )
        self.settings: dict = {}
        self.load()

    def load(self) -> None:
        """加载配置；若新版文件不存在且存在 v2 配置，则自动迁移。"""
        with self._lock:
            source_path = self.settings_file
            migrated = False

            if not os.path.exists(source_path) and self.legacy_file and os.path.exists(self.legacy_file):
                source_path = self.legacy_file
                migrated = True
                logger.info(f"检测到 v2 配置文件，正在自动迁移: {source_path}")

            if os.path.exists(source_path):
                try:
                    with open(source_path, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                    if not isinstance(loaded, dict):
                        raise ValueError("配置根节点必须为对象")
                    self.settings = _deep_merge_defaults(
                        loaded, get_default_settings()
                    )
                    # 保证 favor 结构完整
                    favor = self.settings.setdefault("favor", {})
                    favor.setdefault("hanime1", [])
                    favor.setdefault("iwara", [])
                    logger.info("配置加载成功")
                    if migrated:
                        self.save()
                    return
                except (json.JSONDecodeError, ValueError, OSError) as e:
                    logger.error(f"加载配置失败 ({source_path}): {e}")

            self.settings = get_default_settings()
            logger.info("已初始化默认配置")
            self.save()

    def save(self) -> None:
        """原子保存配置到 JSON 文件。"""
        with self._lock:
            try:
                hostname = str(self.settings.get("hostname", "")).strip().rstrip("/")
                if hostname:
                    self.settings["hostname"] = hostname
                atomic_write_json(self.settings_file, self.settings, indent=2)
                logger.info("配置保存成功")
            except Exception as e:
                logger.error(f"保存配置失败: {e}")

    # ================================================================
    # 搜索历史
    # ================================================================
    def add_search_history(self, keyword: str, limit: int = 20) -> List[str]:
        """记录搜索关键词并去重置顶。"""
        kw = keyword.strip()
        if not kw:
            return self.settings.get("search_history", [])
        with self._lock:
            history: List[str] = list(self.settings.get("search_history", []))
            if kw in history:
                history.remove(kw)
            history.insert(0, kw)
            history = history[:limit]
            self.settings["search_history"] = history
            self.save()
            return history

    # ================================================================
    # 收藏夹管理
    # ================================================================
    def get_favorites(self, source: str) -> List[str]:
        """获取指定平台的收藏作者列表。"""
        with self._lock:
            favor = self.settings.setdefault("favor", {})
            return list(favor.get(source, []))

    def set_favorites(self, source: str, authors: List[str]) -> List[str]:
        """设置指定平台的收藏作者列表（去重排序）。"""
        cleaned = sorted({a.strip() for a in authors if a and a.strip()}, key=str.casefold)
        with self._lock:
            favor = self.settings.setdefault("favor", {})
            favor[source] = cleaned
            self.save()
            return cleaned

    def toggle_favorite(self, source: str, author: str) -> bool:
        """切换作者收藏状态，返回操作后是否处于已收藏状态。"""
        name = author.strip()
        if not name:
            return False
        with self._lock:
            current = self.get_favorites(source)
            if name in current:
                current.remove(name)
                self.set_favorites(source, current)
                return False
            current.append(name)
            self.set_favorites(source, current)
            return True

    def is_favorite(self, source: str, author: str) -> bool:
        """判断作者是否已收藏。"""
        return author.strip() in self.get_favorites(source)

    # ================================================================
    # 收藏夹未下载数量缓存
    # ================================================================
    def load_favor_counts(self) -> Dict[str, int]:
        """加载收藏夹未下载数量缓存，必要时自动从 v2 迁移。"""
        with self._lock:
            src = self.favor_counts_file
            migrated = False
            if (
                not os.path.exists(src)
                and self.legacy_favor_counts_file
                and os.path.exists(self.legacy_favor_counts_file)
            ):
                src = self.legacy_favor_counts_file
                migrated = True
                logger.info(f"迁移 v2 收藏夹计数缓存: {src}")

            if os.path.exists(src):
                try:
                    with open(src, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if isinstance(data, dict):
                        counts = {str(k): int(v) for k, v in data.items()}
                        if migrated:
                            self.save_favor_counts(counts)
                        return counts
                except Exception as e:
                    logger.warning(f"读取收藏夹计数缓存失败: {e}")
            return {}

    def save_favor_counts(self, counts: Dict[str, int]) -> None:
        """原子保存收藏夹未下载数量缓存。"""
        with self._lock:
            try:
                atomic_write_json(self.favor_counts_file, counts, indent=2)
            except Exception as e:
                logger.error(f"保存收藏夹计数缓存失败: {e}")


def get_settings_manager() -> SettingsManager:
    """获取设置管理器单例实例。"""
    return SettingsManager()
