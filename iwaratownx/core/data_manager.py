"""数据管理器模块
统一管理数据获取策略，自动在CloudScraper和浏览器引擎之间切换。
"""

from typing import Optional

from bs4 import BeautifulSoup

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger, singleton

logger = get_logger("DataManager")


@singleton
class DataManager:
    """数据管理器（单例模式）
    
    封装数据获取策略：
    - 优先使用CloudScraper（快速）
    - 被限流（403/429）后自动切换到浏览器引擎
    """

    def __init__(self) -> None:
        """初始化数据管理器，延迟加载依赖引擎"""
        from iwaratownx.core.cloudscraper_engine import get_cloudscraper_engine
        from iwaratownx.core.browser_engine import get_browser_engine
        from iwaratownx.core.settings_manager import get_settings_manager
        from iwaratownx.core.cache_manager import get_cache_manager

        self._cloudscraper = get_cloudscraper_engine()
        self._browser = get_browser_engine()
        self._settings = get_settings_manager()
        self._cache = get_cache_manager()

        self._use_cloudscraper: bool = True  # CloudScraper是否可用

    @property
    def is_using_cloudscraper(self) -> bool:
        """CloudScraper当前是否可用"""
        return self._use_cloudscraper

    def get_soup(self, url: str, timeout: int = 10) -> Optional[BeautifulSoup]:
        """获取页面的BeautifulSoup对象
        
        自动选择最优的数据获取方式。
        
        :param url: 目标URL
        :param timeout: CloudScraper请求超时时间
        :return: BeautifulSoup对象，失败返回None
        """
        if self._use_cloudscraper:
            response = self._cloudscraper.get_response(url, timeout=timeout)
            status_code = response.status_code

            if status_code in (403, 429):
                logger.error(
                    f"CloudScraper被限流（HTTP {status_code}），已切换到浏览器引擎"
                )
                self._use_cloudscraper = False
            else:
                return BeautifulSoup(response.text, "html.parser")

        # 回退到浏览器引擎
        return self._browser.get_soup(url, ElementTags.SEARCH_RESULTS)


def get_data_manager() -> DataManager:
    """获取数据管理器单例实例
    
    :return: DataManager实例
    """
    return DataManager()
