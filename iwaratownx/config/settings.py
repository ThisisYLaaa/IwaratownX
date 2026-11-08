"""应用配置常量
定义项目中使用的所有常量、默认值和配置类。
"""

import os

# ============================================================
# 应用信息
# ============================================================
BILI_URL: str = "https://space.bilibili.com/616045770"
ST_VERSION: str = "2.0.0"

# ============================================================
# 文件路径常量
# ============================================================
ST_FILENAME: str = f"iwtx_st_{ST_VERSION}.json"
CACHE_FILENAME: str = f"iwtx_cache_{ST_VERSION}.json"
FAVOR_COUNT_CACHE: str = f"favor_counts_{ST_VERSION}.json"
EDGE_FILE: str = "msedge.exe"

# ============================================================
# 代理配置
# ============================================================
PROXIES: dict = {
    "http": "http://127.0.0.1:7897",
    "https": "http://127.0.0.1:7897"
}

# ============================================================
# 搜索限制
# ============================================================
MAX_VIDEOS_PER_PAGE: int = 58  # Hanime1单页最多视频数量
MAX_PAGE: int = 20
MAX_THREAD: int = 5

# ============================================================
# 默认配置值
# ============================================================
HOSTNAME: str = "https://hanime1.me"
DOWNLOAD_PATH: str = os.path.join(os.path.expanduser("~"), "Hanime1_Downloads")
IWARA_DOWNLOAD_PATH: str = os.path.join(os.path.expanduser("~"), "Iwara_Downloads")


class ElementTags:
    """页面元素的CSS选择器标签常量
    
    用于定位Hanime1网站上的关键页面元素。
    """
    SEARCH_RESULTS: str = "horizontal-row"
    DOWNLOAD_BUTTON: str = "downloadBtn"
    DOWNLOAD_LINK: str = "exoclick-popunder juicyads-popunder"
    DESCRIPTION: str = "video-description-panel"


# 默认设置字典（用于初始化或重置配置）
DEFAULT_SETTINGS: dict = {
    "source": "hanime1",
    "hostname": HOSTNAME,
    "download_path": DOWNLOAD_PATH,
    "iwara_download_path": IWARA_DOWNLOAD_PATH,
    "max_page": MAX_PAGE,
    "max_threads": MAX_THREAD,
    "iwara_email": "",
    "iwara_password": "",
    "favor": {
        "hanime1": []
    }
}
