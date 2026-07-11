"""设置管理器模块
负责应用配置的加载、保存和管理。
"""

import json
import os

from iwaratownx.config.settings import ST_FILENAME, DEFAULT_SETTINGS
from iwaratownx.utils import get_logger, singleton

logger = get_logger("SettingsManager")


@singleton
class SettingsManager:
    """设置管理器（单例模式）
    
    管理应用的持久化配置，包括主机名、下载路径、
    线程数、收藏夹等设置。
    配置变更会自动合并默认值以确保向后兼容。
    """

    def __init__(self) -> None:
        self.settings: dict = {}
        self.load()

    def load(self) -> None:
        """加载配置文件
        
        优先从JSON文件加载，失败时使用默认配置。
        自动合并默认值以支持新版本新增的配置项。
        """
        logger.info("开始加载配置")
        try:
            with open(ST_FILENAME, "r", encoding="utf-8") as f:
                self.settings = json.load(f)

            # 合并默认值：确保新版本配置项存在
            for key, default_value in DEFAULT_SETTINGS.items():
                if key not in self.settings:
                    self.settings[key] = default_value
            logger.info("配置加载成功")
            return
        except FileNotFoundError:
            logger.error("配置文件未找到")
        except json.JSONDecodeError:
            logger.error("配置文件格式错误")
        except Exception as e:
            logger.error(f"加载配置时发生未知错误: {e}")

        # 回退到默认配置
        self.settings = DEFAULT_SETTINGS.copy()
        logger.info("已加载默认配置")
        self.save()

    def save(self) -> None:
        """保存配置到文件
        
        自动清理主机名末尾的斜杠，确保URL格式一致。
        """
        logger.info("开始保存配置")
        try:
            # 规范化主机名（移除末尾斜杠）
            self.settings["hostname"] = self.settings["hostname"].rstrip("/")

            with open(ST_FILENAME, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=4, ensure_ascii=False)
            logger.info("配置保存成功")
        except PermissionError as e:
            logger.error(f"保存配置时权限错误: {e}")
        except IOError as e:
            logger.error(f"保存配置时IO错误: {e}")
        except Exception as e:
            logger.error(f"保存配置时发生未知错误: {e}")


def get_settings_manager() -> SettingsManager:
    """获取设置管理器单例实例
    
    :return: SettingsManager实例
    """
    return SettingsManager()
