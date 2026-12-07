"""线程安全的单例模式工具模块"""

from __future__ import annotations

import threading
from functools import wraps
from typing import Any, Callable, Dict


def singleton(cls: type) -> Callable[..., Any]:
    """线程安全单例装饰器，支持通过 ``reset()`` 重置实例（便于测试）。"""
    instances: Dict[type, Any] = {}
    lock = threading.RLock()

    @wraps(cls)
    def get_instance(*args: Any, **kwargs: Any) -> Any:
        if cls not in instances:
            with lock:
                if cls not in instances:
                    instances[cls] = cls(*args, **kwargs)
        return instances[cls]

    def reset_instance() -> None:
        with lock:
            instances.pop(cls, None)

    get_instance.reset = reset_instance  # type: ignore[attr-defined]
    get_instance._wrapped_cls = cls  # type: ignore[attr-defined]
    return get_instance
