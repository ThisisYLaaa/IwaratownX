"""密钥验证模块
提供软件授权密钥的加密、解密和验证功能。
通过双层加密和校验机制确保密钥的有效性。
"""

import sys
import os
import ctypes
import time
import json
import logging
import winreg
from datetime import datetime

import win32api
import win32security
import win32service
import requests
from colorama import Fore, Back, Style, init

from iwaratownx.utils.logger import LogFormatter, get_logger

init(autoreset=True)

# ============================================================
# 模块级常量
# ============================================================
LOG_LEVEL: int = logging.INFO
APP_ID: str = "iwt"
SAVE_KEY_FILE: bool = True
KEY_PATH: str = "key.txt"

logger = get_logger("KeyVerification", LOG_LEVEL)


# ============================================================
# 自定义异常
# ============================================================
class TimeSyncError(Exception):
    """时间同步验证失败异常"""
    pass


# ============================================================
# 工具类
# ============================================================
class CryptoUtils:
    """加密解密工具类"""

    @staticmethod
    def decrypt(text: str, offset: int) -> str:
        """对文本进行Unicode码偏移解密
        
        :param text: 加密文本
        :param offset: 偏移量
        :return: 解密后的文本
        """
        return ''.join(chr(ord(c) - offset) for c in text)

    @staticmethod
    def get_system_sid() -> str:
        """获取当前用户的Windows SID
        
        :return: 用户SID字符串
        """
        username = win32api.GetUserName()
        domain = win32api.GetComputerName()
        sid = win32security.LookupAccountName(domain, username)[0]
        return win32security.ConvertSidToStringSid(sid)


class KeyFileManager:
    """密钥文件管理器"""

    @staticmethod
    def save_key(key: str, file_path: str) -> None:
        """保存密钥到文件
        
        :param key: 密钥字符串
        :param file_path: 保存路径
        :raises IOError: 保存失败时抛出
        """
        try:
            with open(file_path, "w") as f:
                f.write(key)
        except Exception as e:
            raise IOError(f"保存密钥到文件 {file_path} 时出错: {e}")

    @staticmethod
    def load_key(file_path: str) -> str:
        """从文件加载密钥
        
        :param file_path: 密钥文件路径
        :return: 密钥字符串，文件不存在时返回空字符串
        """
        try:
            with open(file_path, "r") as f:
                return f.read().strip()
        except Exception:
            return ""


# ============================================================
# 验证数据模型
# ============================================================
class KeyInfo:
    """密钥信息数据类
    
    封装解密后的密钥信息。
    """

    def __init__(self, data: dict) -> None:
        self.validity_period: int = data.get("vp", 0)  # 有效期（天）
        self.created_time: int = data.get("created_time", 0)  # 创建时间戳
        self.app_id: str = data.get("app_id", "")  # 应用ID
        self.username: str = data.get("username", "")  # 用户名/SID
        self.is_effective: bool = data.get("etn", False)  # 是否有效


# ============================================================
# 系统环境检测
# ============================================================
def _is_w32time_running() -> bool:
    """检测Windows时间服务是否正在运行
    
    :return: True表示W32Time服务正在运行
    """
    try:
        scm = win32service.OpenSCManager(
            None, None, win32service.SC_MANAGER_ENUMERATE_SERVICE
        )
        service = win32service.OpenService(
            scm, "W32Time", win32service.SERVICE_QUERY_STATUS
        )
        status = win32service.QueryServiceStatus(service)
        win32service.CloseServiceHandle(service)
        win32service.CloseServiceHandle(scm)
        return status[1] == win32service.SERVICE_RUNNING
    except Exception as e:
        logger.debug(f"W32Time服务检测失败: {e}")
        return False


def _validate_time_sync() -> None:
    """验证Windows时间同步配置是否正确
    
    :raises TimeSyncError: 时间同步未正确配置时抛出
    """
    try:
        # 检查同步类型
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\W32Time\Parameters",
        )
        sync_type, _ = winreg.QueryValueEx(key, "Type")
        winreg.CloseKey(key)

        if sync_type not in ("NTP", "NT5DS"):
            raise TimeSyncError("未开启时间同步")

        # 检查服务启动类型
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\W32Time",
        )
        start_type, _ = winreg.QueryValueEx(key, "Start")
        winreg.CloseKey(key)

        if start_type == 4:  # 禁用状态
            raise TimeSyncError("时间服务未启用")

        if not _is_w32time_running():
            raise TimeSyncError("时间服务未运行")

    except TimeSyncError:
        raise
    except Exception:
        raise TimeSyncError("时间同步检测失败")


def _check_proxy_environment() -> None:
    """检测系统是否配置了HTTP代理
    
    :raises TimeSyncError: 检测到代理环境时抛出
    """
    if os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY"):
        raise TimeSyncError("检测到代理环境")


def _check_debugger() -> None:
    """检测调试器是否附加到进程
    
    :raises TimeSyncError: 检测到调试器时抛出
    """
    try:
        if ctypes.windll.kernel32.IsDebuggerPresent():
            raise TimeSyncError("检测到调试器")
    except TimeSyncError:
        raise
    except Exception:
        pass


# ============================================================
# 时间戳获取
# ============================================================
def get_timestamp() -> int:
    """获取经过验证的服务器时间戳
    
    综合本地时间和远程API时间，确保时间准确性。
    
    :return: Unix时间戳（秒）
    :raises TimeSyncError: 时间验证失败时抛出
    """
    _check_debugger()
    _validate_time_sync()
    _check_proxy_environment()

    # 获取本地时间
    try:
        local_time = int(time.time())
    except Exception:
        raise TimeSyncError("无法读取本地时间")

    # 从美团API获取服务器时间
    url = "https://cube.meituan.com/ipromotion/cube/toc/component/base/getServerCurrentTime"
    try:
        response = requests.get(url, timeout=2)
        if response.status_code != 200:
            raise TimeSyncError("时间API返回错误")
        data = json.loads(response.text.strip())
        server_time = int(data.get("data", 0)) // 1000  # 毫秒转秒
    except (requests.RequestException, json.JSONDecodeError) as e:
        raise TimeSyncError(f"时间API请求失败: {e}")

    # 验证时间偏差
    if abs(server_time - local_time) > 10:
        raise TimeSyncError("时间偏差过大")

    return server_time


# ============================================================
# 密钥验证主逻辑
# ============================================================
class KeyVerifier:
    """密钥验证器
    
    负责解密和验证用户提供的密钥，确保授权的有效性。
    """

    APP_ID: str = APP_ID
    KEY_PATH: str = KEY_PATH

    def __init__(self) -> None:
        """初始化密钥验证器
        
        尝试从文件加载密钥，如果未找到则提示用户输入。
        """
        self.error_message: str = ""
        self.key_info: KeyInfo = KeyInfo({})
        self.should_save_key: bool = SAVE_KEY_FILE

        # 加载或获取密钥
        self.key: str = ""
        if self.should_save_key:
            self.key = KeyFileManager.load_key(self.KEY_PATH)
            if not self.key:
                logger.warning("未找到密钥文件")
        if not self.key:
            self.key = input("请输入密钥(为空退出): ")
        if not self.key:
            logger.error("未输入密钥，程序退出")
            sys.exit(0)

    def get_state(self) -> bool:
        """执行密钥验证并返回结果
        
        验证成功后自动保存密钥文件（如果配置允许）。
        
        :return: 验证是否通过
        """
        if self._verify():
            if self.should_save_key:
                KeyFileManager.save_key(self.key, self.KEY_PATH)
                logger.info("密钥验证成功，已保存密钥文件")
            else:
                logger.info("密钥验证成功（参数设置为不保存密钥文件）")
            return True
        else:
            logger.error("密钥验证失败")
            if self.should_save_key:
                KeyFileManager.save_key("", self.KEY_PATH)
            return False

    def _verify(self) -> bool:
        """执行多层解密和验证
        
        密钥结构：
            外层 = 第一层加密#校验码
            第一层 = (混合数字字母+日期信息)#应用ID#用户名
            混合部分 = 数字位(奇数位) + 字母验证位(偶数位)
        
        :return: 验证是否通过
        """
        validity_period: int = 0
        created_time: int = 0
        username: str = ""
        app_id: str = ""
        is_effective: bool = False

        try:
            # 外层解密：第二层密钥 + 校验码
            second_decrypted, second_checkcode = self._decrypt_layer(self.key)
            if second_decrypted is None:
                self.error_message = "无法解密第二层加密"
                return False

            # 验证第二层校验码
            expected = sum(ord(c) for c in second_decrypted) % 10
            if expected != second_checkcode:
                self.error_message = (
                    f"第二层校验码验证失败：期望{expected}，实际{second_checkcode}"
                )
                return False

            # 解析第二层：第一层加密#应用ID#用户名
            second_parts = second_decrypted.split("#")
            if len(second_parts) < 3:
                self.error_message = "第二层内容格式错误"
                return False

            first_encrypted, app_id, username = (
                second_parts[0],
                second_parts[1],
                second_parts[2],
            )

            # 第一层解密
            first_decrypted, first_checkcode = self._decrypt_layer(first_encrypted)
            if first_decrypted is None:
                self.error_message = "无法解密第一层加密"
                return False

            # 验证第一层校验码
            expected = sum(ord(c) for c in first_decrypted) % 10
            if expected != first_checkcode:
                self.error_message = (
                    f"第一层校验码验证失败：期望{expected}，实际{first_checkcode}"
                )
                return False

            # 解析第一层：混合部分#有效期
            first_parts = first_decrypted.split("#")
            if len(first_parts) < 2:
                self.error_message = "第一层内容格式错误"
                return False

            mixed_part, validity_period_str = first_parts[0], first_parts[1]
            validity_period = int(validity_period_str)

            # 解析混合部分获取日期
            if len(mixed_part) % 2 != 0:
                self.error_message = "混合部分格式错误"
                return False

            # 分离数字位和字母位
            digit_positions = mixed_part[::2]  # 奇数位是数字
            letter_positions = mixed_part[1::2]  # 偶数位是字母

            # 验证字母位是否正确
            expected_letters = "".join(
                chr(int(d) + ord("a")) for d in digit_positions
            )
            expected_letters = expected_letters[::-1]  # 反转

            if letter_positions != expected_letters:
                self.error_message = "字母数字转换验证失败"
                return False

            # 提取日期部分（数字位中的奇数位）
            date_part = digit_positions[::2]
            if len(date_part) != 8:  # YYYYMMDD格式需要8位
                self.error_message = "日期部分格式错误"
                return False

            # 解析日期
            try:
                year = int(date_part[:4])
                month = int(date_part[4:6])
                day = int(date_part[6:8])
                created_time = int(datetime(year, month, day).timestamp())
            except ValueError:
                self.error_message = "日期解析错误"
                return False

            # 验证有效期
            real_time = get_timestamp()
            if real_time > created_time + validity_period * 24 * 60 * 60:
                self.error_message = "密钥已过期"
                return False

            # 验证应用ID
            if app_id != self.APP_ID:
                self.error_message = "应用ID验证失败"
                return False

            # 验证用户SID
            current_sid = CryptoUtils.get_system_sid()
            if username != current_sid and username != "public":
                self.error_message = "用户SID验证失败"
                return False

            # 所有验证通过
            is_effective = True

        except TimeSyncError as e:
            self.error_message = f"时间同步错误: {e}"
            return False
        except Exception as e:
            self.error_message = f"验证异常: {e}"
            return False
        finally:
            # 保存验证结果
            self.key_info = KeyInfo(
                {
                    "vp": validity_period,
                    "created_time": created_time,
                    "app_id": app_id,
                    "username": username,
                    "etn": is_effective,
                }
            )

        return is_effective

    @staticmethod
    def _decrypt_layer(encrypted_text: str) -> tuple:
        """解密单层加密文本
        
        尝试使用0-9的偏移量解密，匹配以 #数字 结尾的格式。
        
        :param encrypted_text: 加密文本
        :return: (解密后的内容, 校验码) 或 (None, None)
        """
        for offset in range(10):
            try:
                decrypted = CryptoUtils.decrypt(encrypted_text, offset)
                if decrypted.endswith(f"#{offset}"):
                    # 移除末尾的校验码部分 "#N"
                    return decrypted[:-2], offset
            except Exception:
                continue
        return None, None


# ============================================================
# 公共API
# ============================================================
def key_verification() -> bool:
    """执行密钥验证流程
    
    循环提示用户输入密钥，直到验证通过或用户放弃。
    
    :return: 验证是否通过
    """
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

    while True:
        verifier = KeyVerifier()
        if verifier.get_state():
            return True
        else:
            logger.error(verifier.error_message)

    return False
