import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from bs4 import BeautifulSoup

from util.initial_settings import ElementTags
from util import get_logger
from util.singleton import singleton
logger = get_logger("Data Manager")

@singleton
class MD:
    def __init__(self) -> None:
        # 延迟导入以避免循环依赖
        from EM import get_CS, get_DP, get_MS, get_MC
        self.scraper = get_CS()
        self.dp = get_DP()
        self.setting_manager = get_MS()
        self.cache_manager = get_MC()
    
        self.cs_flag: bool = True
    
    def get_soup(self, url: str, timeout: int = 10) -> BeautifulSoup|None:
        """获取页面的BeautifulSoup对象
        :param url: 目标URL
        :param timeout: 请求超时时间
        :return: 包含HTML内容的BeautifulSoup对象
        """
        if self.cs_flag:
            res = self.scraper.get_response(url, timeout=timeout)
            sc: int = res.status_code
            if sc == 403 or sc == 429:
                self.cs_flag = False
                logger.error(f"CS返回403或429,已禁用CS")
            else: return BeautifulSoup(res.text, 'html.parser')
        
        return self.dp.get_soup(url, ElementTags.SEARCH_RESULTS)
        

def get_MD() -> MD:
    return MD()
       
