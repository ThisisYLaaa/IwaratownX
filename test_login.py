"""Iwara 登录连通性自测脚本（手动运行，不参与应用启动）。

凭据不写进代码，只从环境变量读取：

    set IWARA_EMAIL=you@example.com
    set IWARA_PASSWORD=your-password
    python test_login.py

退出码：0 登录成功 / 1 登录失败 / 2 未提供环境变量。

为避免泄漏，本脚本只打印状态码与 Content-Type，不打印响应体（登录响应含 token）。
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from api_client import ApiClient


def main() -> int:
    email = os.environ.get("IWARA_EMAIL", "").strip()
    password = os.environ.get("IWARA_PASSWORD", "")

    print("=== 测试: Iwara API 登录 ===")
    if not email or not password:
        print("未设置环境变量 IWARA_EMAIL / IWARA_PASSWORD，跳过登录测试。")
        return 2

    client = ApiClient(email, password)
    r = client.login()
    print(f"状态码: {r.status_code}")
    print(f"Content-Type: {r.headers.get('Content-Type')}")

    if client.token:
        print("登录结果: 成功（token 已获取，未打印）")
        return 0

    print("登录结果: 失败")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
