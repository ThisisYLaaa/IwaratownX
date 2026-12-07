"""浏览器引擎模块
提供基于 DrissionPage 的线程安全浏览器自动化能力，作为 CloudScraper 被限流时的备用方案。
"""

from __future__ import annotations

import threading
from typing import Optional

from bs4 import BeautifulSoup
from DrissionPage import ChromiumOptions, ChromiumPage

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger, singleton

logger = get_logger("BrowserEngine")

try:
    import lxml  # noqa: F401
    _BS_PARSER = "lxml"
except ImportError:
    _BS_PARSER = "html.parser"


@singleton
class BrowserEngine:
    """线程安全的浏览器引擎（单例模式）。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.browser: Optional[ChromiumPage] = None

    def initialize(self) -> ChromiumPage:
        """初始化或重连浏览器实例。"""
        with self._lock:
            if self.browser:
                try:
                    self.browser.get_tabs()
                    return self.browser
                except Exception:
                    logger.warning("浏览器连接已断开，正在重新初始化")
                    self._safe_close()

            logger.info("正在初始化浏览器引擎")
            options = ChromiumOptions().auto_port()
            options.incognito(True)
            self.browser = ChromiumPage(options)
            self.browser.set.window.size(600, 300)
            return self.browser

    def close(self) -> bool:
        """安全关闭浏览器实例（幂等）。"""
        with self._lock:
            return self._safe_close()

    def _safe_close(self) -> bool:
        if self.browser is not None:
            try:
                self.browser.quit()
            except Exception:
                try:
                    self.browser.close()
                except Exception as e:
                    logger.error(f"关闭浏览器失败: {e}")
                    self.browser = None
                    return False
            self.browser = None
        return True

    def get_soup(
        self, url: str, wait_element: str = ElementTags.SEARCH_RESULTS
    ) -> Optional[BeautifulSoup]:
        """加载页面并等待指定元素出现后返回 BeautifulSoup 对象。"""
        with self._lock:
            self.initialize()
            if not self.browser:
                logger.error("浏览器不可用")
                return None

            new_tab = self.browser.new_tab(url)
            try:
                new_tab.get(url)
                if wait_element:
                    new_tab.wait.ele_displayed(f".{wait_element}", timeout=25)
                return BeautifulSoup(new_tab.html, _BS_PARSER)
            except Exception as e:
                logger.error(f"浏览器抓取页面失败 ({url}): {e}")
                return None
            finally:
                try:
                    tabs = self.browser.get_tabs()
                    if len(tabs) > 1:
                        new_tab.close()
                except Exception:
                    pass

    def get_download_link(
        self, video_url: str, video_title: str
    ) -> Optional[str]:
        """通过浏览器自动化点击下载引导页并提取下载直链。"""
        with self._lock:
            self.initialize()
            if not self.browser:
                logger.error("浏览器不可用")
                return None

            new_tab = self.browser.new_tab(video_url)
            download_link: Optional[str] = None
            try:
                new_tab.get(video_url)
                logger.info(f"[{video_title}] 等待下载引导按钮出现")
                new_tab.wait.ele_displayed(
                    f"#{ElementTags.DOWNLOAD_BUTTON}", timeout=20
                )
                guide_link = str(
                    new_tab.ele(f"#{ElementTags.DOWNLOAD_BUTTON}").attr("href")
                )

                new_tab.get(guide_link)
                logger.info(f"[{video_title}] 等待下载直链出现")
                new_tab.wait.ele_displayed(
                    f".{ElementTags.DOWNLOAD_LINK}", timeout=20
                )
                download_link = str(
                    new_tab.ele(f".{ElementTags.DOWNLOAD_LINK}").attr("data-url")
                )
                logger.info(f"[{video_title}] 成功获取下载链接")
            except Exception as e:
                logger.error(f"[{video_title}] 获取下载链接失败: {e}")
            finally:
                try:
                    tabs = self.browser.get_tabs()
                    if len(tabs) > 1:
                        new_tab.close()
                except Exception:
                    pass

            return download_link


def get_browser_engine() -> BrowserEngine:
    """获取浏览器引擎单例实例。"""
    return BrowserEngine()
