from bs4 import BeautifulSoup
from DrissionPage import ChromiumOptions, ChromiumPage

import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from util.initial_settings import *
from util import get_logger
from util.singleton import singleton
logger = get_logger("Drissionpage")

@singleton
class DP:
    def __init__(self) -> None:
        self.dp: ChromiumPage|None = None

    def init_dp(self) -> ChromiumPage:
        """初始化DrissionPage
        :return: 初始化后的DrissionPage实例
        """
        if self.dp:
            try: 
                self.dp.get_tabs()
                return self.dp
            except Exception as e:
                logger.warning(f"检测到DP连接断开")
                self.dp.close()
        # 初始化新的DrissionPage实例
        logger.info("初始化DP")
        co = ChromiumOptions().auto_port()
        co.incognito(True)
        self.dp = ChromiumPage(co)
        self.dp.set.window.size(600, 300)
        return self.dp

    def close(self) -> bool:
        """关闭DrissionPage
        :return: 是否成功关闭
        """
        if self.dp:
            try:
                self.dp.close()
                self.dp = None
                return True
            except Exception as e:
                logger.error(f"关闭DP失败: {e}")
                return False
        return True

    def get_soup(self, url: str, ele: str) -> BeautifulSoup|None:
        """获取URL的HTML内容
        :param url: 目标URL
        :param ele:的CSS选择器
        :return: 包含HTML内容的BeautifulSoup对象
        """
        self.init_dp()
        if not self.dp:
            logger.error("没有检测到可用的DP")
            return None
        new_tab = self.dp.new_tab(url)
        try:
            new_tab.get(url)
            new_tab.wait.ele_displayed(f".{ele}", timeout=30)
            soup = BeautifulSoup(new_tab.html, "html.parser")
            return soup
        finally:
            tabs = self.dp.get_tabs()
            if len(tabs) > 1: new_tab.close()
    
    def get_dl(self, url: str, stitle: str) -> str|None:
        """获取URL的下载链接
        :param url: 目标URL
        :return: 下载链接
        """
        self.init_dp()
        if not self.dp:
            logger.error("没有检测到可用的DP")
            return None
        new_tab = self.dp.new_tab(url)
        try:
            new_tab.get(url)
            logger.info(f"[{stitle}]等待下载引导页面出现")
            new_tab.wait.ele_displayed(f"#{ElementTags.DOWNLOAD_BUTTON}", timeout=20)
            download_guide_link: str = str(new_tab.ele(f"#{ElementTags.DOWNLOAD_BUTTON}").attr("href"))
            
            new_tab.get(download_guide_link)
            logger.info(f"[{stitle}]等待下载链接出现")
            new_tab.wait.ele_displayed(f".{ElementTags.DOWNLOAD_LINK}", timeout=20)
            download_link = str(new_tab.ele(f".{ElementTags.DOWNLOAD_LINK}").attr("data-url"))
            logger.info(f"[{stitle}]成功获取下载链接: {download_link}")
        finally:
            tabs = self.dp.get_tabs()
            if len(tabs) > 1: new_tab.close()
        return download_link

def get_DP() -> DP:
    return DP()
