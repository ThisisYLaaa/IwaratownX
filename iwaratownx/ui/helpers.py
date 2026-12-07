"""UI 通用辅助函数（浏览器打开与本地目录打开）"""

from __future__ import annotations

import os
import subprocess
import webbrowser
from typing import Tuple

from iwaratownx.config.settings import EDGE_FILE
from iwaratownx.core import get_settings_manager
from iwaratownx.utils import get_logger

logger = get_logger("UIHelpers")


def open_url_in_browser(url: str) -> Tuple[bool, str]:
    """根据用户设置使用 Edge 隐私模式或系统默认浏览器打开 URL。"""
    target = (url or "").strip()
    if not target:
        return False, "链接为空"

    mode = get_settings_manager().settings.get("browser_open_mode", "inprivate")
    if mode == "inprivate":
        try:
            subprocess.Popen([EDGE_FILE, "--inprivate", target])
            return True, "已在 Edge 隐私模式中打开"
        except FileNotFoundError:
            logger.warning("未找到 msedge.exe，回退到系统默认浏览器")
        except Exception as e:
            logger.warning(f"启动 Edge 失败 ({e})，回退到系统默认浏览器")

    try:
        webbrowser.open(target)
        return True, "已在默认浏览器中打开"
    except Exception as e:
        return False, f"打开浏览器失败: {e}"


def open_folder_in_explorer(path: str) -> Tuple[bool, str]:
    """在系统文件管理器中打开目录（如不存在则提示）。"""
    target = os.path.abspath(path) if path else ""
    if not target or not os.path.exists(target):
        return False, "本地文件夹尚不存在"
    try:
        if hasattr(os, "startfile"):
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", target])
        return True, "已打开本地目录"
    except Exception as e:
        return False, f"打开目录失败: {e}"
