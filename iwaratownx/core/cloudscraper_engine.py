"""CloudScraper 引擎模块
提供线程安全的 CloudScraper HTTP 请求能力，用于绕过 Cloudflare 防护。
"""

from __future__ import annotations

import threading

import cloudscraper
import requests

from iwaratownx.utils import get_logger, singleton

logger = get_logger("CloudScraper")


@singleton
class CloudScraperEngine:
    """线程安全的 CloudScraper 引擎（单例 + 每线程独立 Session）。"""

    def __init__(self) -> None:
        self._local = threading.local()

    def _get_scraper(self):
        scraper = getattr(self._local, "scraper", None)
        if scraper is None:
            scraper = cloudscraper.create_scraper(
                browser={
                    "browser": "chrome",
                    "platform": "windows",
                    "desktop": True,
                    "mobile": False,
                }
            )
            self._local.scraper = scraper
        return scraper

    def get_response(self, url: str, timeout: int = 15) -> requests.Response:
        """发送 GET 请求获取页面响应。"""
        logger.debug(f"CloudScraper GET: {url}")
        return self._get_scraper().get(url, timeout=timeout)


def get_cloudscraper_engine() -> CloudScraperEngine:
    """获取 CloudScraper 引擎单例实例。"""
    return CloudScraperEngine()
