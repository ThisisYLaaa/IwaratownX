"""单例模式工具模块
提供单例装饰器，确保类在整个应用中只被实例化一次。
"""

from functools import wraps
from typing import Any, Callable, Dict


def singleton(cls: type) -> Callable:
    """单例模式装饰器
    
    将普通类转换为单例模式，多次调用返回同一个实例。
    
    :param cls: 要装饰的类
    :return: 获取单例实例的可调用对象
    
    使用示例::
        @singleton
        class MyManager:
            def __init__(self):
                self.data = {}
        
        mgr1 = MyManager()
        mgr2 = MyManager()
        assert mgr1 is mgr2  # 同一个实例
    """
    instances: Dict[type, Any] = {}

    @wraps(cls)
    def get_instance(*args: Any, **kwargs: Any) -> Any:
        if cls not in instances:
            instances[cls] = cls(*args, **kwargs)
        return instances[cls]

    return get_instance
