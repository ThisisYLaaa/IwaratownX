"""Pytest 全局夹具：确保每次测试隔离单例并使用临时目录，不触碰真实用户数据。"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from iwaratownx.core.browser_engine import BrowserEngine
from iwaratownx.core.cache_manager import CacheManager
from iwaratownx.core.cloudscraper_engine import CloudScraperEngine
from iwaratownx.core.data_manager import DataManager
from iwaratownx.core.download_engine import DownloadEngine
from iwaratownx.core.iwara_download_engine import IwaraDownloadEngine
from iwaratownx.core.iwara_search_engine import IwaraSearchEngine, set_iwara_client
from iwaratownx.core.search_engine import SearchEngine
from iwaratownx.core.settings_manager import SettingsManager


def _reset_all_singletons() -> None:
    for fn in (
        SettingsManager,
        CacheManager,
        DataManager,
        CloudScraperEngine,
        BrowserEngine,
        SearchEngine,
        DownloadEngine,
        IwaraSearchEngine,
        IwaraDownloadEngine,
    ):
        if hasattr(fn, "reset"):
            fn.reset()
    set_iwara_client(None)


@pytest.fixture(autouse=True)
def isolated_env(tmp_path):
    """为每个测试用例注入临时 data/ 路径并重置所有单例。"""
    _reset_all_singletons()

    settings_file = str(tmp_path / "settings.json")
    cache_file = str(tmp_path / "cache.json")
    favor_counts_file = str(tmp_path / "favor_counts.json")

    SettingsManager(
        settings_file=settings_file,
        legacy_file="",
        favor_counts_file=favor_counts_file,
        legacy_favor_counts_file="",
    )
    CacheManager(cache_file=cache_file, legacy_file="")

    yield tmp_path

    _reset_all_singletons()


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app
