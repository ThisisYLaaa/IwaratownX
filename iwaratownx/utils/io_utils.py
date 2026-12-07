"""文件与 JSON 原子写入工具"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any


def atomic_write_json(
    path: str,
    data: Any,
    indent: int | None = 2,
    compact: bool = False,
) -> None:
    """以原子替换方式写入 JSON 文件，避免中途崩溃导致文件损坏。

    :param path: 目标文件路径
    :param data: 可 JSON 序列化的 Python 对象
    :param indent: 缩进空格数；当 compact=True 时忽略缩进
    :param compact: 是否输出紧凑 JSON（适合大缓存文件）
    """
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    fd, tmp_path = tempfile.mkstemp(
        prefix=".tmp_", suffix=".json", dir=parent or "."
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            if compact:
                json.dump(
                    data, f, ensure_ascii=False, separators=(",", ":")
                )
            else:
                json.dump(data, f, ensure_ascii=False, indent=indent)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise
