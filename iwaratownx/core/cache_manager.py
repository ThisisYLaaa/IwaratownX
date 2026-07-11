"""缓存管理器模块
负责管理视频元数据的本地缓存，减少重复网络请求。
"""

import json
import os
import sys

from iwaratownx.config.settings import CACHE_FILENAME
from iwaratownx.utils import get_logger, singleton

logger = get_logger("CacheManager")


@singleton
class CacheManager:
    """缓存管理器（单例模式）
    
    管理视频元数据的持久化缓存，以视频URL为键，
    存储视频的日期、标题等元数据。
    """

    def __init__(self) -> None:
        self.cache: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        """从文件加载缓存数据"""
        logger.info("开始加载缓存")
        try:
            with open(CACHE_FILENAME, "r", encoding="utf-8") as f:
                self.cache = json.load(f)
            logger.info("缓存加载成功")
            return
        except FileNotFoundError:
            logger.error("缓存文件不存在")
        except json.JSONDecodeError:
            logger.error("缓存文件格式错误")
        except Exception as e:
            logger.error(f"加载缓存时发生未知错误: {e}")

        # 缓存文件损坏时清理并重置
        if os.path.exists(CACHE_FILENAME):
            os.remove(CACHE_FILENAME)
            logger.info("已删除损坏的缓存文件")
        self.cache = {}

    def save(self) -> None:
        """保存缓存到文件"""
        logger.info("开始保存缓存")
        try:
            with open(CACHE_FILENAME, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=4)
            logger.info("缓存保存成功")
        except PermissionError as e:
            logger.error(f"保存缓存时权限错误: {e}")
        except IOError as e:
            logger.error(f"保存缓存时IO错误: {e}")
        except Exception as e:
            logger.error(f"保存缓存时发生未知错误: {e}")

    def get_cache(self, url: str) -> dict:
        """获取指定URL的缓存数据
        
        :param url: 视频URL
        :return: 缓存的视频数据字典，未找到时返回空字典
        """
        return self.cache.get(url, {})

    def set_cache(self, videos: list) -> None:
        """更新视频缓存
        
        将VideoHanime1对象列表的元数据合并到缓存中。
        只更新非空字段，保留已有的有效数据。
        
        :param videos: VideoHanime1对象列表
        """
        from iwaratownx.models.video import VideoHanime1

        for video in videos:
            url = video.direct_url
            if url not in self.cache:
                self.cache[url] = {}

            for key, value in video.__dict__.items():
                if value:  # 只缓存非空值
                    self.cache[url][key] = value

        self.save()


def get_cache_manager() -> CacheManager:
    """获取缓存管理器单例实例
    
    :return: CacheManager实例
    """
    return CacheManager()
