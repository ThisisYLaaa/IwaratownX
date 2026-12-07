"""核心引擎模块
提供线程安全的延迟导入单例工厂函数，避免模块间循环依赖。
"""

from __future__ import annotations


def get_cloudscraper_engine():
    """获取 CloudScraper 引擎单例。"""
    from iwaratownx.core.cloudscraper_engine import (
        get_cloudscraper_engine as _get,
    )

    return _get()


def get_browser_engine():
    """获取浏览器引擎单例。"""
    from iwaratownx.core.browser_engine import get_browser_engine as _get

    return _get()


def get_search_engine(source: str | None = None):
    """获取搜索引擎单例（支持显式指定或按配置切换平台）。"""
    active_source = source or get_settings_manager().settings.get(
        "source", "hanime1"
    )
    if active_source == "iwara":
        from iwaratownx.core.iwara_search_engine import (
            get_iwara_search_engine as _get,
        )

        return _get()
    from iwaratownx.core.search_engine import get_search_engine as _get

    return _get()


def get_download_engine(source: str | None = None):
    """获取下载引擎单例（支持显式指定或按配置切换平台）。"""
    active_source = source or get_settings_manager().settings.get(
        "source", "hanime1"
    )
    if active_source == "iwara":
        from iwaratownx.core.iwara_download_engine import (
            get_iwara_download_engine as _get,
        )

        return _get()
    from iwaratownx.core.download_engine import get_download_engine as _get

    return _get()


def get_data_manager():
    """获取数据管理器单例。"""
    from iwaratownx.core.data_manager import get_data_manager as _get

    return _get()


def get_settings_manager():
    """获取设置管理器单例。"""
    from iwaratownx.core.settings_manager import get_settings_manager as _get

    return _get()


def get_cache_manager():
    """获取缓存管理器单例。"""
    from iwaratownx.core.cache_manager import get_cache_manager as _get

    return _get()
