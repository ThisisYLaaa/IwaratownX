"""日志工具模块
提供统一的日志记录功能，支持彩色输出和图标。
"""

import logging
from colorama import Fore, Back, Style, init

# 初始化colorama（自动重置颜色）
init(autoreset=True)


class LogFormatter(logging.Formatter):
    """自定义日志格式化器
    
    为不同级别的日志添加颜色和图标，提升可读性。
    """

    # 日志级别对应的图标
    LOG_ICONS: dict = {
        "DEBUG": "🔍",
        "INFO": "ℹ️",
        "WARNING": "⚠️",
        "ERROR": "❌",
        "CRITICAL": "💥",
    }

    # 日志级别对应的颜色
    LOG_COLORS: dict = {
        "DEBUG": Fore.CYAN,
        "INFO": Fore.WHITE,
        "WARNING": Fore.YELLOW,
        "ERROR": Fore.RED,
        "CRITICAL": Fore.RED + Back.WHITE + Style.BRIGHT,
    }

    # 是否在日志消息末尾添加"喵"
    ENABLE_MEOW: bool = False

    def format(self, record: logging.LogRecord) -> str:
        """格式化日志记录
        
        :param record: 日志记录对象
        :return: 格式化后的日志字符串
        """
        level_name = record.levelname

        # 添加图标
        icon = self.LOG_ICONS.get(level_name, "📝")
        record.levelname = f"{icon} {level_name}"

        # 添加颜色
        color = self.LOG_COLORS.get(level_name, "")
        record.levelname = f"{color}{record.levelname}{Style.RESET_ALL}"

        # 为消息添加颜色和可选后缀
        message_color = self.LOG_COLORS.get(level_name, "")
        original_msg = record.getMessage()

        if "喵" not in original_msg:
            meow_suffix = " 喵" if self.ENABLE_MEOW else ""
        else:
            meow_suffix = ""

        if message_color:
            record.msg = f"{message_color}{record.msg}{meow_suffix}{Style.RESET_ALL}"
        else:
            record.msg = f"{record.msg}{meow_suffix}"

        return super().format(record)


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """创建或获取指定名称的日志记录器
    
    如果记录器尚未配置处理器，会自动添加一个彩色控制台处理器。
    
    :param name: 日志记录器名称
    :param level: 日志级别，默认为INFO
    :return: 配置好的Logger实例
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 避免重复添加处理器
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            LogFormatter(
                "%(asctime)s | %(name)s | %(levelname)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )
        logger.addHandler(handler)

    return logger
