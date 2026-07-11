"""浏览器引擎模块
提供基于DrissionPage的浏览器自动化能力，
作为CloudScraper被限流时的备用方案。
"""

from typing import Optional

from bs4 import BeautifulSoup
from DrissionPage import ChromiumOptions, ChromiumPage

from iwaratownx.config.settings import ElementTags
from iwaratownx.utils import get_logger, singleton

logger = get_logger("BrowserEngine")


@singleton
class BrowserEngine:
    """浏览器引擎（单例模式）
    
    封装DrissionPage库，提供无头浏览器自动化能力。
    用于获取CloudScraper无法处理的页面内容，
    以及获取视频下载直链。
    """

    def __init__(self) -> None:
        """初始化浏览器引擎"""
        self.browser: Optional[ChromiumPage] = None

    def initialize(self) -> ChromiumPage:
        """初始化或重连浏览器实例
        
        复用已有实例或创建新的ChromiumPage。
        自动检测连接断开并重新初始化。
        
        :return: 可用的ChromiumPage实例
        """
        if self.browser:
            try:
                self.browser.get_tabs()  # 验证连接是否有效
                return self.browser
            except Exception:
                logger.warning("浏览器连接已断开，正在重新初始化")
                self._safe_close()

        logger.info("正在初始化浏览器引擎")
        options = ChromiumOptions().auto_port()
        options.incognito(True)  # 无痕模式
        self.browser = ChromiumPage(options)
        self.browser.set.window.size(600, 300)
        return self.browser

    def close(self) -> bool:
        """安全关闭浏览器实例
        
        :return: 是否成功关闭
        """
        return self._safe_close()

    def _safe_close(self) -> bool:
        """安全关闭浏览器实例（内部方法）"""
        if self.browser:
            try:
                self.browser.close()
                self.browser = None
                return True
            except Exception as e:
                logger.error(f"关闭浏览器失败: {e}")
                self.browser = None
                return False
        return True

    def get_soup(self, url: str, wait_element: str) -> Optional[BeautifulSoup]:
        """获取页面的BeautifulSoup对象
        
        使用浏览器加载页面，等待指定元素出现后返回HTML。
        
        :param url: 目标URL
        :param wait_element: 等待显示的CSS类选择器
        :return: BeautifulSoup对象，失败返回None
        """
        self.initialize()
        if not self.browser:
            logger.error("浏览器不可用")
            return None

        new_tab = self.browser.new_tab(url)
        try:
            new_tab.get(url)
            new_tab.wait.ele_displayed(f".{wait_element}", timeout=30)
            soup = BeautifulSoup(new_tab.html, "html.parser")
            return soup
        finally:
            # 清理标签页
            tabs = self.browser.get_tabs()
            if len(tabs) > 1:
                new_tab.close()

    def get_download_link(
        self, video_url: str, video_title: str
    ) -> Optional[str]:
        """获取视频的直接下载链接
        
        通过浏览器自动化点击下载按钮并提取下载链接。
        
        :param video_url: 视频页面URL
        :param video_title: 视频标题（用于日志）
        :return: 下载直链URL，失败返回None
        """
        self.initialize()
        if not self.browser:
            logger.error("浏览器不可用")
            return None

        new_tab = self.browser.new_tab(video_url)
        download_link: Optional[str] = None
        try:
            new_tab.get(video_url)

            # 等待下载按钮出现并获取下载引导链接
            logger.info(f"[{video_title}]等待下载引导页面出现")
            new_tab.wait.ele_displayed(
                f"#{ElementTags.DOWNLOAD_BUTTON}", timeout=20
            )
            guide_link = str(
                new_tab.ele(f"#{ElementTags.DOWNLOAD_BUTTON}").attr("href")
            )

            # 访问下载引导页面获取直链
            new_tab.get(guide_link)
            logger.info(f"[{video_title}]等待下载链接出现")
            new_tab.wait.ele_displayed(
                f".{ElementTags.DOWNLOAD_LINK}", timeout=20
            )
            download_link = str(
                new_tab.ele(f".{ElementTags.DOWNLOAD_LINK}").attr("data-url")
            )
            logger.info(f"[{video_title}]成功获取下载链接: {download_link}")
        except Exception as e:
            logger.error(f"[{video_title}]获取下载链接失败: {e}")
        finally:
            # 清理标签页
            tabs = self.browser.get_tabs()
            if len(tabs) > 1:
                new_tab.close()

        return download_link


def get_browser_engine() -> BrowserEngine:
    """获取浏览器引擎单例实例
    
    :return: BrowserEngine实例
    """
    return BrowserEngine()
