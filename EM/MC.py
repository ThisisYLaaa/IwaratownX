import json

import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from util.Iclass import Video_Hanime1
from util.initial_settings import *
from util import get_logger
from util.singleton import singleton
logger = get_logger("Cache Manager")

@singleton
class MC:
    def __init__(self) -> None:
        self.cache: dict[str, dict] = {}
        self.load()
    
    def load(self) -> None:
        """加载缓存"""
        logger.info("开始加载缓存")
        try:
            with open(CACHE_FILENAME, "r", encoding="utf-8") as f:
                self.cache = json.load(f)
                logger.info("缓存加载成功")
                return
        except FileNotFoundError as e: logger.error(f"缓存文件不存在")
        except json.JSONDecodeError: logger.error("缓存文件格式错误")
        except Exception as e: logger.error(f"加载缓存时发生未知错误: {e}")
        if os.path.exists(CACHE_FILENAME):
            os.remove(CACHE_FILENAME)
            logger.info("缓存文件已删除")
        self.cache = {}
    
    def save(self) -> None:
        """保存缓存"""
        logger.info("开始保存缓存")
        try:
            with open(CACHE_FILENAME, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=4)
                logger.info("缓存保存成功")
        except PermissionError as e: logger.error(f"保存缓存时权限错误: {e}")
        except IOError as e: logger.error(f"保存缓存时IO错误: {e}")
        except Exception as e: logger.error(f"保存缓存时发生未知错误: {e}")
    
    def get_cache(self, url: str) -> dict:
        """获取缓存
        :param url: 视频URL
        :return: 视频数据字典
        """
        if url not in self.cache.keys(): return {}
        return self.cache[url]

    def set_cache(self, cache: list[Video_Hanime1]) -> None:
        """设置缓存
        :param cache: 视频对象列表
        """
        # 把Video_Hanime1对象转换为字典
        cache_dict: dict = {}
        for video in cache:
            cache_dict[video.direct_url] = video.__dict__

        url: str; cache_video: dict
        for url, cache_video in cache_dict.items():
            if not url in self.cache.keys():
                self.cache[url] = {}
            for key, value in cache_video.items():
                # if key != "date": continue
                if value: self.cache[url][key] = value
        self.save()

def get_MC() -> MC:
    return MC()
