"""核心引擎模块
提供延迟导入的单例工厂函数。

所有get_xxx函数采用延迟导入模式，避免模块间的循环依赖。
这种设计使得各引擎模块可以相互引用而不会造成导入死锁。
"""


def get_cloudscraper_engine():
    """获取CloudScraper引擎单例"""
    from iwaratownx.core.cloudscraper_engine import (
        get_cloudscraper_engine as _get,
    )

    return _get()


def get_browser_engine():
    """获取浏览器引擎单例"""
    from iwaratownx.core.browser_engine import get_browser_engine as _get

    return _get()


def get_search_engine():
    """获取搜索引擎单例"""
    source = get_settings_manager().settings.get("source", "hanime1")
    if source == "iwara":
        from iwaratownx.core.iwara_search_engine import (
            get_iwara_search_engine as _get,
        )
        return _get()
    from iwaratownx.core.search_engine import get_search_engine as _get
    return _get()


def get_download_engine():
    """获取下载引擎单例"""
    source = get_settings_manager().settings.get("source", "hanime1")
    if source == "iwara":
        from iwaratownx.core.iwara_download_engine import (
            get_iwara_download_engine as _get,
        )
        return _get()
    from iwaratownx.core.download_engine import get_download_engine as _get
    return _get()


def get_data_manager():
    """获取数据管理器单例"""
    from iwaratownx.core.data_manager import get_data_manager as _get

    return _get()


def get_settings_manager():
    """获取设置管理器单例"""
    from iwaratownx.core.settings_manager import get_settings_manager as _get

    return _get()


def get_cache_manager():
    """获取缓存管理器单例"""
    from iwaratownx.core.cache_manager import get_cache_manager as _get

    return _get()
