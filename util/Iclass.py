import re, datetime
from bs4 import BeautifulSoup

import sys, os
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from util.initial_settings import ElementTags
from util import get_logger
logger = get_logger("JWT生成GUI")

class Video_Hanime1:
    def __init__(self, data: dict) -> None:
        """初始化视频对象
        :param data: 视频数据字典
        必须字段: direct_url, parent_url, author, title
        可选字段: duration, view, date
        """
        try:
            # 延迟导入以避免循环依赖
            from EM import get_MS, get_MC
            self.direct_url: str = data["direct_url"]
            self.parent_url: str = data["parent_url"]
            self.author: str = data["author"]
            self.title: str = data["title"]; self.title = re.sub(r'[\/*?:"<>|]', "_", self.title)
            self.duration: int = data.get("duration", 0)  # 单位秒
            self.view: int = data.get("view", 0)  # 播放量
            self.download_path: str = os.path.join(get_MS().settings["download_path"], self.author)

            self.date: str = data.get("date", "")  # 上传日期
            self.stitle: str = "no_date"

            if not self.date: self.date = get_MC().get_cache(self.direct_url).get("date", "")
            if self.date: self.stitle = f"[{self.date}]{self.title}.mp4"

        except KeyError as e:
            logger.error(f"无法创建视频对象: {e}")
            raise e
    
    def get(self, key: str, default: str = "") -> str:
        return self.__dict__.get(key, default)
    
    def get_updatedAt_timestamp(self) -> float:
        """将YYYY-MM-DD格式的日期转换为时间戳"""
        try:
            if self.date: return datetime.datetime.strptime(self.date, "%Y-%m-%d").timestamp()
            else: return 0.0
        except ValueError: return 0.0

    def update_date_from_url(self) -> bool:
        """从URL中提取上传日期
        :return: 是否成功提取日期
        """
        from EM import get_MD, get_MC
        if not self.date:
            soup: BeautifulSoup|None = get_MD().get_soup(self.direct_url)
            if not soup: return False
            div_des = soup.find("div", class_=ElementTags.DESCRIPTION)
            if not div_des: return False
            date: str = div_des.text
            match = re.search(r"\d{4}-\d{2}-\d{2}", date)
            if match: self.date = match.group()

        self.stitle = f"[{self.date}]{self.title}.mp4"
        get_MC().set_cache([self])
        return True

    def update_date_from_self(self) -> bool:
        """从自身中提取上传日期, 非必要请勿使用
        :return: 是否成功提取日期
        """
        from EM import get_MC
        match = re.search(r"\[(.*?)\]", self.title)
        if match: self.date = match.group(1)
        self.stitle = f"[{self.date}]{self.title}.mp4"
        get_MC().set_cache([self])
        return True

        
      