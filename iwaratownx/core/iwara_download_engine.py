"""Iwara下载引擎模块
负责Iwara视频的下载功能，使用api_client的下载逻辑。
"""

import os
import threading

from api_client import ApiClient
from iwaratownx.models.video import VideoIwara
from iwaratownx.utils import get_logger, singleton

logger = get_logger("IwaraDownloadEngine")

# 全局锁，防止多个下载线程同时操作ApiClient
_download_lock = threading.Lock()


def get_api_client() -> ApiClient:
    """获取ApiClient全局实例"""
    from iwaratownx.core.iwara_search_engine import get_api_client as _get
    return _get()


@singleton
class IwaraDownloadEngine:
    """Iwara下载引擎（单例模式）
    
    使用api_client中的download_video方法下载Iwara视频。
    支持跳过已下载的文件。
    """

    @staticmethod
    def download(video: VideoIwara) -> bool:
        """下载单个Iwara视频
        
        :param video: VideoIwara视频对象
        :return: 是否下载成功
        """
        # 确保下载目录存在
        os.makedirs(video.download_path, exist_ok=True)
        
        # 检查文件是否已存在
        save_path = os.path.join(video.download_path, video.stitle)
        if os.path.exists(save_path):
            logger.info(f"[{video.title}] 文件已存在，跳过下载")
            return True

        logger.info(f"[{video.title}] 开始获取下载链接...")
        try:
            client = get_api_client()
            if not client.token:
                logger.warning(f"[{video.title}] ApiClient未登录，尝试自动登录")
                from iwaratownx.core import get_settings_manager
                settings = get_settings_manager().settings
                email = settings.get("iwara_email", "")
                password = settings.get("iwara_password", "")
                if email and password:
                    client = ApiClient(email, password)
                    client.login()
                else:
                    logger.error(f"[{video.title}] 无法登录：未配置账号密码")
                    return False

            with _download_lock:
                # 使用api_client的download_video方法
                downloaded_file = client.download_video(video.id)

            if not downloaded_file or not os.path.exists(downloaded_file):
                logger.error(f"[{video.title}] 下载失败：未生成文件")
                return False

            # 移动到正确的保存路径
            import shutil
            target_path = save_path
            if os.path.abspath(downloaded_file) != os.path.abspath(target_path):
                os.makedirs(os.path.dirname(target_path), exist_ok=True)
                shutil.move(downloaded_file, target_path)

            logger.info(f"[{video.title}] 下载完成")
            return True

        except Exception as e:
            logger.error(f"[{video.title}] 下载失败: {e}")
            return False


def get_iwara_download_engine() -> IwaraDownloadEngine:
    """获取Iwara下载引擎单例实例
    
    :return: IwaraDownloadEngine实例
    """
    return IwaraDownloadEngine()
