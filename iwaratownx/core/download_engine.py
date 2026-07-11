"""下载引擎模块
负责Hanime1视频的下载功能，使用yt-dlp作为下载后端。
"""

import os
from typing import List

import yt_dlp

from iwaratownx.models.video import VideoHanime1
from iwaratownx.utils import get_logger, singleton

logger = get_logger("DownloadEngine")


@singleton
class DownloadEngine:
    """下载引擎（单例模式）
    
    使用yt-dlp下载视频，支持：
    - 自动跳过已存在的文件
    - CloudScraper直链和浏览器引擎备用下载
    """

    @staticmethod
    def download(video: VideoHanime1) -> bool:
        """下载单个视频
        
        自动处理日期信息、创建目录、检测已存在文件。
        
        :param video: VideoHanime1视频对象
        :return: 是否下载成功
        """
        # 尝试获取/更新日期信息
        if video.date:
            video.update_date_from_title()
        elif not video.update_date_from_url():
            logger.error(f"[{video.title}] 无法获取上传日期")
            return False

        # 确保下载目录存在
        os.makedirs(video.download_path, exist_ok=True)
        save_path = os.path.join(video.download_path, video.stitle)

        # 跳过已下载的文件
        if os.path.exists(save_path):
            logger.info(f"[{video.title}] 文件已存在，跳过下载")
            return True

        # 获取下载链接
        download_url = DownloadEngine._resolve_download_url(video)
        if not download_url:
            return False

        # 配置yt-dlp并执行下载
        ydl_options = {
            "outtmpl": save_path,
            "quiet": True,
            "no_warnings": True,
            "logtostderr": True,
        }

        try:
            with yt_dlp.YoutubeDL(ydl_options) as ydl:  # pyright: ignore[reportArgumentType]
                ydl.download([download_url])
            logger.info(f"[{video.title}] 下载完成")
            return True
        except Exception as e:
            logger.error(f"[{video.title}] 下载失败: {e}")
            return False

    @staticmethod
    def _resolve_download_url(video: VideoHanime1) -> str:
        """解析视频的实际下载链接
        
        根据CloudScraper是否可用，选择不同的下载链接获取方式。
        
        :param video: 视频对象
        :return: 下载URL，获取失败返回空字符串
        """
        from iwaratownx.core.data_manager import get_data_manager
        from iwaratownx.core.browser_engine import get_browser_engine

        if get_data_manager().is_using_cloudscraper:
            return video.direct_url

        # CloudScraper不可用时，通过浏览器引擎获取直链
        download_link = get_browser_engine().get_download_link(
            video.direct_url, video.stitle
        )
        if not download_link:
            logger.error(f"[{video.title}] 无法获取下载链接")
            return ""

        return download_link


def get_download_engine() -> DownloadEngine:
    """获取下载引擎单例实例
    
    :return: DownloadEngine实例
    """
    return DownloadEngine()
