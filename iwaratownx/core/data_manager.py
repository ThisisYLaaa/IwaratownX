"""数据管理器模块
统一管理页面抓取策略，自动在 CloudScraper 与浏览器引擎之间切换与冷却恢复。
"""

from __future__ import annotations

import threading
import time
from typing import Optional

import requests
from bs4 import BeautifulSoup

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger, singleton

logger = get_logger("DataManager")

try:
    import lxml  # noqa: F401
    _BS_PARSER = "lxml"
except ImportError:
    _BS_PARSER = "html.parser"

_FALLBACK_COOLDOWN_SECONDS = 300.0  # 5 分钟后允许重新尝试 CloudScraper


@singleton
class DataManager:
    """数据管理器（单例模式）。"""

    def __init__(self) -> None:
        from iwaratownx.core.browser_engine import get_browser_engine
        from iwaratownx.core.cloudscraper_engine import get_cloudscraper_engine

        self._lock = threading.RLock()
        self._cloudscraper = get_cloudscraper_engine()
        self._browser = get_browser_engine()
        self._use_cloudscraper: bool = True
        self._fallback_since: float = 0.0

    @property
    def is_using_cloudscraper(self) -> bool:
        """CloudScraper 当前是否处于启用状态（含冷却自动恢复检测）。"""
        with self._lock:
            if (
                not self._use_cloudscraper
                and self._fallback_since > 0
                and (time.monotonic() - self._fallback_since) >= _FALLBACK_COOLDOWN_SECONDS
            ):
                logger.info("CloudScraper 冷却期结束，重新尝试直连抓取")
                self._use_cloudscraper = True
                self._fallback_since = 0.0
            return self._use_cloudscraper

    def reset_cloudscraper(self) -> None:
        """手动恢复 CloudScraper 优先策略。"""
        with self._lock:
            self._use_cloudscraper = True
            self._fallback_since = 0.0

    def get_soup(
        self,
        url: str,
        wait_element: Optional[str] = None,
        timeout: int = 15,
    ) -> Optional[BeautifulSoup]:
        """获取目标 URL 的 BeautifulSoup 对象，必要时自动回退到浏览器引擎。"""
        if self.is_using_cloudscraper:
            try:
                response = self._cloudscraper.get_response(url, timeout=timeout)
                status_code = response.status_code
                if status_code in (403, 429):
                    logger.warning(
                        f"CloudScraper 被限流 (HTTP {status_code})，切换到浏览器引擎"
                    )
                    with self._lock:
                        self._use_cloudscraper = False
                        self._fallback_since = time.monotonic()
                elif status_code >= 400:
                    logger.warning(f"HTTP 请求失败 ({status_code}): {url}")
                    return None
                else:
                    return BeautifulSoup(response.text, _BS_PARSER)
            except requests.RequestException as e:
                logger.warning(f"CloudScraper 请求异常 ({url}): {e}")
                return None

        return self._browser.get_soup(
            url, wait_element=wait_element or ElementTags.SEARCH_RESULTS
        )


def get_data_manager() -> DataManager:
    """获取数据管理器单例实例。"""
    return DataManager()
