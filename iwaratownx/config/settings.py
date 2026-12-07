"""应用配置常量
定义项目中使用的所有常量、路径、默认值和页面元素标签。
"""

from __future__ import annotations

import copy
import os

# ============================================================
# 应用信息
# ============================================================
APP_NAME: str = "IwaratownX"
APP_VERSION: str = "3.0.0"
BILI_URL: str = "https://space.bilibili.com/616045770"
GITHUB_URL: str = "https://github.com/ThisisYLaaa/IwaratownX"
QQ_GROUP_URL: str = "https://qm.qq.com/q/UBxusSD3MI"
ST_VERSION: str = "3.0.0"

# ============================================================
# 目录与数据文件路径
# ============================================================
PROJECT_ROOT: str = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
DATA_DIR: str = os.path.join(PROJECT_ROOT, "data")

SETTINGS_FILE: str = os.path.join(DATA_DIR, "settings.json")
CACHE_FILE: str = os.path.join(DATA_DIR, "cache.json")
FAVOR_COUNTS_FILE: str = os.path.join(DATA_DIR, "favor_counts.json")

# 兼容 v2.0.0 自动迁移的旧文件路径
LEGACY_SETTINGS_FILE: str = os.path.join(PROJECT_ROOT, "iwtx_st_2.0.0.json")
LEGACY_CACHE_FILE: str = os.path.join(PROJECT_ROOT, "iwtx_cache_2.0.0.json")
LEGACY_FAVOR_COUNTS_FILE: str = os.path.join(PROJECT_ROOT, "favor_counts_2.0.0.json")

# 浏览器可执行文件（Windows Edge）
EDGE_FILE: str = "msedge.exe"

# ============================================================
# 搜索与并发默认值
# ============================================================
MAX_VIDEOS_PER_PAGE: int = 58
MAX_PAGE: int = 20
MAX_THREAD: int = 5

# ============================================================
# 默认配置值
# ============================================================
HOSTNAME: str = "https://hanime1.me"
DOWNLOAD_PATH: str = os.path.join(os.path.expanduser("~"), "Hanime1_Downloads")
IWARA_DOWNLOAD_PATH: str = os.path.join(os.path.expanduser("~"), "Iwara_Downloads")


class ElementTags:
    """Hanime1 页面元素的 CSS 选择器常量"""

    SEARCH_RESULTS: str = "horizontal-row"
    VIDEO_CARD: str = "video-item-container"
    DOWNLOAD_BUTTON: str = "downloadBtn"
    DOWNLOAD_LINK: str = "exoclick-popunder juicyads-popunder"
    DESCRIPTION: str = "video-description-panel"


DEFAULT_SETTINGS: dict = {
    "source": "hanime1",
    "hostname": HOSTNAME,
    "download_path": DOWNLOAD_PATH,
    "iwara_download_path": IWARA_DOWNLOAD_PATH,
    "max_page": MAX_PAGE,
    "max_threads": MAX_THREAD,
    "iwara_email": "",
    "iwara_password": "",
    "iwara_quality": "Source",
    "theme": "dark",
    "browser_open_mode": "inprivate",
    "search_history": [],
    "favor": {
        "hanime1": [],
        "iwara": [],
    },
}


def get_default_settings() -> dict:
    """返回默认配置的深拷贝，防止全局字典被意外修改。"""
    return copy.deepcopy(DEFAULT_SETTINGS)
