"""应用启动入口
先执行密钥验证，验证通过后启动GUI。
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from iwaratownx.utils.key_verification import key_verification
from iwaratownx.ui.main_window import main


def start() -> None:
    """启动应用：验证密钥 → 启动GUI"""
    if key_verification():
        main()


if __name__ == "__main__":
    start()
