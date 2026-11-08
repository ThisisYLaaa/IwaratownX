"""Iwara搜索引擎模块
负责Iwara视频搜索功能，支持关键词搜索和作者搜索。
"""

from typing import List

from api_client import ApiClient
from iwaratownx.models.video import VideoIwara
from iwaratownx.utils import get_logger, singleton

logger = get_logger("IwaraSearchEngine")

# 全局ApiClient实例
_api_client: ApiClient = None


def get_api_client() -> ApiClient:
    """获取ApiClient全局实例"""
    global _api_client
    if _api_client is None:
        from iwaratownx.core import get_settings_manager
        settings = get_settings_manager().settings
        email = settings.get("iwara_email", "")
        password = settings.get("iwara_password", "")
        _api_client = ApiClient(email, password)
        if email and password:
            try:
                _api_client.login()
                logger.info("Iwara 自动登录成功")
            except Exception as e:
                logger.warning(f"Iwara 自动登录失败: {e}")
    return _api_client


@singleton
class IwaraSearchEngine:
    """Iwara搜索引擎（单例模式）
    
    提供Iwara网站的视频搜索功能，支持：
    - 关键词搜索
    - 作者搜索（严格模式）
    - 自动分页
    """

    @staticmethod
    def search_video(keyword: str, strict: bool = False) -> List[VideoIwara]:
        """搜索视频
        
        根据关键词搜索Iwara视频。
        - 严格模式: 先搜索作者，再获取作者所有视频
        - 非严格模式: 直接关键词搜索
        
        :param keyword: 搜索关键词
        :param strict: 严格模式（搜索特定作者视频）
        :return: VideoIwara对象列表
        """
        client = get_api_client()

        if strict:
            return IwaraSearchEngine._search_by_author(client, keyword)
        else:
            return IwaraSearchEngine._search_by_keyword(client, keyword)

    @staticmethod
    def _search_by_keyword(client: ApiClient, keyword: str) -> List[VideoIwara]:
        """关键词搜索视频
        
        :param client: ApiClient实例
        :param keyword: 搜索关键词
        :return: VideoIwara对象列表
        """
        video_list: List[VideoIwara] = []
        page = 0

        logger.info(f"Iwara 关键词搜索: {keyword}")
        while True:
            try:
                r = client.search_videos(keyword, page=page)
                if r.status_code != 200:
                    logger.error(f"搜索失败: {r.status_code} {r.text[:100]}")
                    break
                data = r.json()
                results = data.get("results", [])
                if not results:
                    break
                for item in results:
                    video_list.append(VideoIwara(item))
                logger.info(f"  第 {page+1} 页: 获取到 {len(results)} 个视频")
                page += 1
                if len(results) < 32:
                    break
            except Exception as e:
                logger.error(f"搜索第 {page+1} 页时出错: {e}")
                break

        logger.info(f"Iwara 搜索完成，共 {len(video_list)} 个视频")
        return video_list

    @staticmethod
    def _search_by_author(client: ApiClient, author_name: str) -> List[VideoIwara]:
        """作者搜索视频
        
        先搜索作者获取作者ID，再用作者ID获取其所有视频。
        
        :param client: ApiClient实例
        :param author_name: 作者名称
        :return: VideoIwara对象列表
        """
        video_list: List[VideoIwara] = []

        # 第一步：搜索作者
        logger.info(f"Iwara 搜索作者: {author_name}")
        try:
            r = client.search_users(author_name)
            if r.status_code != 200:
                logger.error(f"作者搜索失败: {r.status_code} {r.text[:100]}")
                return []
            user_data = r.json()
            users = user_data.get("results", [])
            if not users:
                logger.warning(f"未找到作者: {author_name}")
                return []
            # 取第一个匹配用户
            user = users[0]
            user_id = user["id"]
            user_name = user.get("name", author_name)
            logger.info(f"  找到作者: {user_name} (ID: {user_id})")
        except Exception as e:
            logger.error(f"搜索作者时出错: {e}")
            return []

        # 第二步：获取作者视频
        page = 0
        logger.info(f"Iwara 获取作者视频: {user_name}")
        while True:
            try:
                r = client.get_videos(user=user_id, page=page)
                if r.status_code != 200:
                    logger.error(f"获取视频失败: {r.status_code} {r.text[:100]}")
                    break
                data = r.json()
                results = data.get("results", [])
                if not results:
                    break
                for item in results:
                    video_list.append(VideoIwara(item))
                logger.info(f"  第 {page+1} 页: 获取到 {len(results)} 个视频")
                page += 1
                if len(results) < 32:
                    break
            except Exception as e:
                logger.error(f"获取第 {page+1} 页时出错: {e}")
                break

        logger.info(f"Iwara 作者搜索完成，共 {len(video_list)} 个视频")
        return video_list


def get_iwara_search_engine() -> IwaraSearchEngine:
    """获取Iwara搜索引擎单例实例
    
    :return: IwaraSearchEngine实例
    """
    return IwaraSearchEngine()
