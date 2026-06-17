import json

import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from util.initial_settings import *
from util import get_logger
from util.singleton import singleton
logger = get_logger("Setting Manager")

@singleton
class MS:
    def __init__(self) -> None:
        self.settings: dict = {}
        self.load()
    
    def load(self) -> None:
        """加载配置"""
        logger.info("开始加载配置")
        try:
            with open(ST_FILENAME, "r", encoding="utf-8") as f:
                self.settings = json.load(f)

            # 更新策略
            for key, default_value in DEFAULT_SETTINGS.items():
                if key not in self.settings:
                    self.settings[key] = default_value
            logger.info(f"配置加载成功")
            return
        except FileNotFoundError: logger.error("配置文件未找到")
        except json.JSONDecodeError: logger.error("配置文件格式错误")
        except Exception as e: logger.error(f"加载配置时发生未知错误: {e}")
        self.settings = DEFAULT_SETTINGS.copy()
        logger.info("默认配置加载成功")
        self.save()
    
    def save(self) -> None:
        """保存配置"""
        logger.info("开始保存配置")
        try:
            # 去掉主机名最后一个/
            self.settings["hostname"] = self.settings["hostname"].rstrip("/")
            
            with open(ST_FILENAME, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, indent=4, ensure_ascii=False)
            logger.info("配置保存成功")
        except PermissionError as e: logger.error(f"保存配置时权限错误: {e}")
        except IOError as e: logger.error(f"保存配置时IO错误: {e}")
        except Exception as e: logger.error(f"保存配置时发生未知错误: {e}")

def get_MS() -> MS:
    return MS()
