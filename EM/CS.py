import cloudscraper, requests

import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from util import get_logger
from util.singleton import singleton
logger = get_logger("Cloud Scraper")

@singleton
class CS:
    def __init__(self) -> None:
        self.scraper = cloudscraper.create_scraper(
            browser={
                'browser': 'chrome',
                'platform': 'windows',
                'desktop': True,
                'mobile': False,
                'version': '146.0.0.0'
            }
        )

    def get_response(self, url: str, timeout: int = 10) -> requests.Response:
        """获取页面的Response对象
        :param url: 目标URL
        :param timeout: 请求超时时间
        :return: 包含页面内容的Response对象
        """
        logger.info(f"获取页面: {url}")
        return self.scraper.get(url, timeout=timeout)

def get_CS() -> CS:
    return CS()
