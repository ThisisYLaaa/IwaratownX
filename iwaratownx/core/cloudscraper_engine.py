"""CloudScraper引擎模块
提供基于cloudscraper的HTTP请求能力，绕过Cloudflare防护。
"""

import requests
import cloudscraper

from iwaratownx.utils import get_logger, singleton

logger = get_logger("CloudScraper")


@singleton
class CloudScraperEngine:
    """CloudScraper引擎（单例模式）
    
    封装cloudscraper库，提供带浏览器指纹的HTTP请求能力，
    用于绕过目标网站的Cloudflare反爬虫保护。
    """

    def __init__(self) -> None:
        """初始化CloudScraper实例"""
        self.scraper = cloudscraper.create_scraper(
            browser={
                "browser": "chrome",
                "platform": "windows",
                "desktop": True,
                "mobile": False,
                "version": "146.0.0.0",
            }
        )

    def get_response(self, url: str, timeout: int = 10) -> requests.Response:
        """发送GET请求获取页面响应
        
        :param url: 目标URL
        :param timeout: 请求超时时间（秒）
        :return: HTTP响应对象
        """
        logger.info(f"CloudScraper获取页面: {url}")
        return self.scraper.get(url, timeout=timeout)


def get_cloudscraper_engine() -> CloudScraperEngine:
    """获取CloudScraper引擎单例实例
    
    :return: CloudScraperEngine实例
    """
    return CloudScraperEngine()
