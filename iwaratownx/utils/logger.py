"""日志工具模块
提供统一的日志记录功能，支持彩色控制台输出和回调监听。
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, List

from colorama import Back, Fore, Style, init

init(autoreset=True)

_LOG_CALLBACKS_LOCK = threading.Lock()
_LOG_CALLBACKS: List[Callable[[str, str, str], None]] = []


class LogFormatter(logging.Formatter):
    """自定义彩色日志格式化器（不原地污染 LogRecord 字段）。"""

    LOG_ICONS: dict[str, str] = {
        "DEBUG": "🔍",
        "INFO": "ℹ️",
        "WARNING": "⚠️",
        "ERROR": "❌",
        "CRITICAL": "💥",
    }

    LOG_COLORS: dict[str, str] = {
        "DEBUG": Fore.CYAN,
        "INFO": Fore.WHITE,
        "WARNING": Fore.YELLOW,
        "ERROR": Fore.RED,
        "CRITICAL": Fore.RED + Back.WHITE + Style.BRIGHT,
    }

    def format(self, record: logging.LogRecord) -> str:
        level_name = record.levelname
        icon = self.LOG_ICONS.get(level_name, "📝")
        color = self.LOG_COLORS.get(level_name, "")
        asctime = self.formatTime(record, self.datefmt)
        message = record.getMessage()

        level_tag = f"{color}{icon} {level_name}{Style.RESET_ALL}"
        msg_text = f"{color}{message}{Style.RESET_ALL}" if color else message
        formatted = f"{asctime} | {record.name} | {level_tag} | {msg_text}"
        if record.exc_info:
            formatted = f"{formatted}\n{self.formatException(record.exc_info)}"
        return formatted


class _CallbackHandler(logging.Handler):
    """将日志转发给已注册的 UI/监听回调。"""

    def emit(self, record: logging.LogRecord) -> None:
        with _LOG_CALLBACKS_LOCK:
            callbacks = list(_LOG_CALLBACKS)
        if not callbacks:
            return
        msg = record.getMessage()
        for cb in callbacks:
            try:
                cb(record.levelname, record.name, msg)
            except Exception:
                pass


_CALLBACK_HANDLER = _CallbackHandler()


def register_log_callback(callback: Callable[[str, str, str], None]) -> None:
    """注册全局日志回调 ``callback(level, logger_name, message)``。"""
    with _LOG_CALLBACKS_LOCK:
        if callback not in _LOG_CALLBACKS:
            _LOG_CALLBACKS.append(callback)


def unregister_log_callback(callback: Callable[[str, str, str], None]) -> None:
    """取消注册日志回调。"""
    with _LOG_CALLBACKS_LOCK:
        if callback in _LOG_CALLBACKS:
            _LOG_CALLBACKS.remove(callback)


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """获取指定名称的日志记录器。"""
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    if not logger.handlers:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(
            LogFormatter(datefmt="%Y-%m-%d %H:%M:%S")
        )
        logger.addHandler(stream_handler)
        logger.addHandler(_CALLBACK_HANDLER)

    return logger
