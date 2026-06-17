import os

BILIURL: str = "https://space.bilibili.com/616045770"
PROXIES: dict = {
    "http": "http://127.0.0.1:7897",
    "https": "http://127.0.0.1:7897"
}

ST_VERSION: str = "2.0.0"
ST_FILENAME: str = f"iwtx_st_{ST_VERSION}.json"
CACHE_FILENAME: str = f"iwtx_cache_{ST_VERSION}.json"
FAVOR_COUNT_CACHE: str = f"favor_counts_{ST_VERSION}.json"
EDGE_FILE: str = "msedge.exe"
THE_MAX_PAGE_IN_SEARCH: int = 58  # Hanime1单页最多视频数量
MAX_PAGE: int = 20
MAX_THREAD: int = 5

# 默认配置
HOSTNAME: str = "https://hanime1.me"
DOWNLOAD_PATH: str = os.path.join(os.path.expanduser("~"), "Hanime1_Downloads")

class ElementTags:
    SEARCH_RESULTS: str = "horizontal-row"
    DOWNLOAD_BUTTON: str = "downloadBtn"
    DOWNLOAD_LINK: str = "exoclick-popunder juicyads-popunder"
    DESCRIPTION: str = "video-description-panel"

DEFAULT_SETTINGS: dict = {
    "hostname": HOSTNAME,
    "download_path": DOWNLOAD_PATH,
    "max_page": MAX_PAGE,
    "max_threads": MAX_THREAD,
    "favor": {
        "hanime1": []
    }
}