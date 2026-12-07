"""IwaratownX GUI 启动入口（支持直接双击运行）"""

from __future__ import annotations

import os
import sys
import traceback

# 确保项目根目录在 Python 模块搜索路径中
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _launch() -> int:
    from iwaratownx import __version__
    from iwaratownx.ui.app import main

    print("=" * 56)
    print(f"  IwaratownX v{__version__}  |  PySide6 Antigravity Edition")
    print("=" * 56)
    return int(main() or 0)


if __name__ == "__main__":
    try:
        raise SystemExit(_launch())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        try:
            input("\n启动失败，按回车键退出...")
        except EOFError:
            pass
        raise SystemExit(1)
