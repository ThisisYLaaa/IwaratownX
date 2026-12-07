"""PySide6 Antigravity UI 冒烟测试（含默认最新上市排序、四页面与主题验证）。"""

from __future__ import annotations

import iwaratownx
from iwaratownx.models.video import VideoHanime1
from iwaratownx.ui.main_window import MainWindow
from iwaratownx.ui.widgets.video_table import COL_TITLE


def test_version_is_3_0_0():
    assert iwaratownx.__version__ == "3.0.0"


def test_main_window_smoke_and_default_sort(qapp, tmp_path):
    win = MainWindow()
    try:
        win.show()
        qapp.processEvents()

        # 验证四个页面可平滑切换
        for idx in range(4):
            win.switch_page(idx)
            qapp.processEvents()
            assert win.pages_stack.currentIndex() == idx

        # 验证主题切换
        initial_dark = win.theme_manager.is_dark
        win._on_toggle_theme()
        qapp.processEvents()
        assert win.theme_manager.is_dark is (not initial_dark)

        # 验证平台切换
        win.platform_switch.set_current_key("iwara", emit_signal=True)
        qapp.processEvents()
        assert "Iwara" in win.windowTitle()

        win.platform_switch.set_current_key("hanime1", emit_signal=True)
        qapp.processEvents()
        assert "Hanime1" in win.windowTitle()

        # 验证默认排序（最新上市）：无日期新视频保持在首位，不被已知日期旧视频挤到后面
        win.switch_page(0)
        videos = [
            VideoHanime1(
                {
                    "direct_url": "https://hanime1.me/watch?v=903",
                    "parent_url": "https://hanime1.me/search",
                    "author": "Gamma",
                    "title": "[Gamma] Brand New Undated",
                    "date": "",
                    "duration": "05:00",
                }
            ),
            VideoHanime1(
                {
                    "direct_url": "https://hanime1.me/watch?v=901",
                    "parent_url": "https://hanime1.me/search",
                    "author": "Alpha",
                    "title": "[Alpha] Older Dated",
                    "date": "2026-09-01",
                    "duration": "04:10",
                }
            ),
            VideoHanime1(
                {
                    "direct_url": "https://hanime1.me/watch?v=902",
                    "parent_url": "https://hanime1.me/search",
                    "author": "Beta",
                    "title": "[Beta] Newer Dated",
                    "date": "2026-09-02",
                    "duration": "02:30",
                }
            ),
        ]
        win.explore_page._populate_table(videos)
        qapp.processEvents()

        proxy = win.explore_page.proxy_model
        assert proxy.rowCount() == 3
        assert win.explore_page.sort_combo.currentData() == "default"
        # 默认保持服务器返回顺序，无日期新视频排第 0 行
        assert proxy.index(0, COL_TITLE).data() == "[Gamma] Brand New Undated"
        assert proxy.index(1, COL_TITLE).data() == "[Alpha] Older Dated"

        # 切换到按日期新→旧排序，有日期视频排前，无日期排后
        date_desc_idx = win.explore_page.sort_combo.findData("date_desc")
        win.explore_page.sort_combo.setCurrentIndex(date_desc_idx)
        qapp.processEvents()
        assert proxy.index(0, COL_TITLE).data() == "[Beta] Newer Dated"
        assert proxy.index(2, COL_TITLE).data() == "[Gamma] Brand New Undated"

        # 切回默认排序后，无日期新视频重新回到第 0 行
        default_idx = win.explore_page.sort_combo.findData("default")
        win.explore_page.sort_combo.setCurrentIndex(default_idx)
        qapp.processEvents()
        assert proxy.index(0, COL_TITLE).data() == "[Gamma] Brand New Undated"

        # 本地过滤验证
        win.explore_page.filter_input.setText("Beta")
        qapp.processEvents()
        assert proxy.rowCount() == 1

        # 验证 Toast 调用不报错
        win.toast_manager.show("测试通知", "success", duration_ms=100)
        qapp.processEvents()
    finally:
        win.close()
        qapp.processEvents()
