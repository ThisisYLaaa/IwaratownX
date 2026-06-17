import yt_dlp

import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from util.Iclass import Video_Hanime1
from util import get_logger
from util.singleton import singleton
logger = get_logger("Download Engine")

@singleton
class ED:
    @staticmethod
    def download(video: Video_Hanime1) -> bool:
        """下载视频
        :param video: 视频对象
        :return: 是否下载成功
        """
        if video.date: video.update_date_from_self()
        elif not video.update_date_from_url():
            logger.error(f"[{video.title}]无法获得上传日期")
            return False
        
        os.makedirs(video.download_path, exist_ok=True)
        save_path = os.path.join(video.download_path, video.stitle)
        if os.path.exists(save_path):
            logger.info(f"[{video.title}]文件已存在，跳过下载")
            return True

        ydl_opts = {
                "outtmpl": save_path,
                "quiet": True,
                "no_warnings": True,
                "logtostderr": True,
            }

        # 延迟导入以避免循环依赖
        from EM import get_MD, get_DP
        if get_MD().cs_flag: dl = video.direct_url
        else:
            dl: str|None = get_DP().get_dl(video.direct_url, video.stitle)
            if not dl:
                logger.error(f"[{video.title}]无法获取下载链接")
                return False
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:  # pyright: ignore[reportArgumentType]
                    ydl.download([video.direct_url])
                
            logger.info(f"[{video.title}]下载完成")
            return True
        except Exception as e:
            logger.error(f"[{video.title}]下载失败: {e}")
            return False

def get_ED() -> ED:
    return ED()