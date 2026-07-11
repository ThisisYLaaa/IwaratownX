"""GUI直接启动入口
跳过密钥验证，直接启动GUI界面。
"""

import sys
import os

# 确保项目根目录在Python路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    print(f"{'=' * 55}")
    print(
        r"""   ____                     __                  _  __
  /  _/    _____ ________ _/ /____ _    _____  | |/_/
 _/ /| |/|/ / _ `/ __/ _ `/ __/ _ \ |/|/ / _ \_>  <  
/___/|__,__/\_,_/_/  \_,_/\__/\___/__,__/_//_/_/|_|

Powered By CloudScraper & Drissionpage & PyQT5
Author: Leaked翼龙 https://space.bilibili.com/616045770"""
    )
    print(f"{'=' * 55}")
    from iwaratownx.ui.main_window import main
    main()
except Exception as e:
    print(f"运行错误: {e}")
    input("按任意键退出...")
    sys.exit(1)
