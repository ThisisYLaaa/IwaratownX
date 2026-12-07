"""PySide6 Antigravity UI 冒烟测试（offscreen 模式下验证主窗口、四页面、主题与表格交互）。"""

from __future__ import annotations

import iwaratownx
from iwaratownx.models.video import VideoHanime1
from iwaratownx.ui.main_window import MainWindow


def test_version_is_3_0_0():
    assert iwaratownx.__version__ == "3.0.0"


def test_main_window_smoke(qapp, tmp_path):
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

        # 验证 ExplorePage 模型填充与本地过滤
        win.switch_page(0)
        videos = [
            VideoHanime1(
                {
                    "direct_url": "https://hanime1.me/watch?v=901",
                    "parent_url": "https://hanime1.me/search",
                    "author": "Alpha",
                    "title": "[Alpha] First Clip",
                    "date": "2026-09-01",
                    "duration": "04:10",
                }
            ),
            VideoHanime1(
                {
                    "direct_url": "https://hanime1.me/watch?v=902",
                    "parent_url": "https://hanime1.me/search",
                    "author": "Beta",
                    "title": "[Beta] Second Clip",
                    "date": "2026-09-02",
                    "duration": "02:30",
                }
            ),
        ]
        win.explore_page._populate_table(videos)
        qapp.processEvents()
        assert win.explore_page.proxy_model.rowCount() == 2

        win.explore_page.filter_input.setText("Beta")
        qapp.processEvents()
        assert win.explore_page.proxy_model.rowCount() == 1

        # 验证 Toast 调用不报错
        win.toast_manager.show("测试通知", "success", duration_ms=100)
        qapp.processEvents()
    finally:
        win.close()
        qapp.processEvents()
