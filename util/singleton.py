"""单例模式装饰器"""

from functools import wraps

def singleton(cls):
    """
    单例模式装饰器
    :param cls: 要装饰的类
    :return: 单例类
    """
    instances = {}
    
    @wraps(cls)
    def get_instance(*args, **kwargs):
        if cls not in instances:
            instances[cls] = cls(*args, **kwargs)
        return instances[cls]
    
    return get_instance
