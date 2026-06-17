import win32api, win32security
from datetime import datetime
import logging, sys, winreg
import ctypes, requests, time, json
import win32service
from colorama import Fore, Back, Style, init
import os

# 设置参数
LOG_LEVEL = logging.INFO
APP_ID: str = "iwt"
SAVE_KEY_FILE: bool = True
KEY_PATH: str = "key.txt"

__all__ = ["key_verification"]

init(autoreset=True)
LOG_ICONS = {
    'DEBUG': '🔍',
    'INFO': 'ℹ️',
    'WARNING': '⚠️',
    'ERROR': '❌',
    'CRITICAL': '💥'
}
LOG_COLORS = {
    'DEBUG': Fore.CYAN,
    'INFO': Fore.WHITE,
    'WARNING': Fore.YELLOW,
    'ERROR': Fore.RED,
    'CRITICAL': Fore.RED + Back.WHITE + Style.BRIGHT
}

class CustomLogFormatter(logging.Formatter):
    def format(self, record):
        # 获取原始日志级别名称
        levelname = record.levelname
        
        # 添加图标
        icon = LOG_ICONS.get(levelname, '📝')
        record.levelname = f"{icon} {levelname}"
        
        # 添加颜色
        color = LOG_COLORS.get(levelname, '')  # 获取日志级别的颜色
        record.levelname = f"{color}{record.levelname}{Style.RESET_ALL}"
        
        # 保存原始消息
        original_msg = record.getMessage()
        
        # 为消息也添加颜色
        message_color = LOG_COLORS.get(levelname, '')
        if message_color:
            record.msg = f"{message_color}{record.msg}{Style.RESET_ALL}"
        else:
            record.msg = f"{record.msg}"
            
        return super().format(record)

def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    # 创建logger实例
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 如果logger没有处理器，则添加一个
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(CustomLogFormatter(
            '%(asctime)s | %(name)s | %(levelname)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        ))
        logger.addHandler(handler)

    return logger

logger = get_logger("Kemu", LOG_LEVEL)


class Tools:
    @staticmethod
    def decrypt(text: str, offset: int) -> str:
        """
        对文本进行unicode码偏移解密
        """
        return ''.join(chr(ord(c) - offset) for c in text)
    
    @staticmethod
    def get_sid() -> str:
        username = win32api.GetUserName()
        domain = win32api.GetComputerName()
        sid = win32security.LookupAccountName(domain, username)[0]
        return win32security.ConvertSidToStringSid(sid)

    @staticmethod
    def save_key(key: str, path: str) -> None:
        """
        保存密钥到文件
        """
        try:
            with open(path, "w") as f:
                f.write(key)
        except Exception as e:
            raise Exception(f"保存密钥到文件 {path} 时出错: {e}")
    
    @staticmethod
    def load_key(path: str) -> str:
        """
        从文件加载密钥
        """
        try:
            with open(path, "r") as f:
                return f.read().strip()
        except Exception as e:
            return ""

class Key:
    def __init__(self, data: dict) -> None:
        self.vp: int = data.get("vp", 0)  # validity period
        self.created_time: int = data.get("created_time", 0)
        self.app_id: str = data.get("app_id", "")
        self.username: str = data.get("username", "")
        self.etn: bool = data.get("etn", False)  # effectiveness


class TimeSyncError(Exception):
    pass

def _is_w32time_running():
    """返回 True 表示 W32Time 服务正在运行，否则返回 False"""
    try:
        # 打开服务控制管理器
        scm = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_ENUMERATE_SERVICE)
        # 打开指定服务
        service = win32service.OpenService(scm, 'W32Time', win32service.SERVICE_QUERY_STATUS)
        # 查询服务状态
        status = win32service.QueryServiceStatus(service)
        # 关闭句柄
        win32service.CloseServiceHandle(service)
        win32service.CloseServiceHandle(scm)
        # 检查是否正在运行 (SERVICE_RUNNING = 0x00000004)
        return status[1] == win32service.SERVICE_RUNNING
    except Exception as e:
        # 服务可能不存在或权限不足
        print(f"检测失败: {e}")
        return False

def _check_windows_time_sync():
    try:
        # 检查同步类型
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\W32Time\Parameters"
        )
        value, _ = winreg.QueryValueEx(key, "Type")
        winreg.CloseKey(key)

        if value not in ("NTP", "NT5DS"):
            raise TimeSyncError("未开启时间同步")

        # 检查服务是否自动启动
        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Services\W32Time"
        )
        start, _ = winreg.QueryValueEx(key, "Start")
        winreg.CloseKey(key)

        if start == 4:
            raise TimeSyncError("时间服务未启用")
        
        if not _is_w32time_running():
            raise TimeSyncError("时间服务未运行")

    except Exception:
        raise TimeSyncError("时间同步检测失败")

def _check_proxy():
    if os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY"):
        raise TimeSyncError("检测到代理环境")

def _anti_debug():
    try:
        if ctypes.windll.kernel32.IsDebuggerPresent(): raise TimeSyncError("检测到调试器")
    except Exception: pass

def get_timestamp() -> int:
    _anti_debug()
    _check_windows_time_sync()
    _check_proxy()

    try: t1 = int(time.time())
    except Exception: raise TimeSyncError("无法读取本地时间")

    url = "https://cube.meituan.com/ipromotion/cube/toc/component/base/getServerCurrentTime"
    r = requests.get(url, timeout=2)
    if r.status_code != 200: raise TimeSyncError("时间API返回错误")
    data = json.loads(r.text.strip())
    t2 = int(data.get("data", 0)) // 1000  # 毫秒转秒
    if abs(t2 - t1) > 10: raise TimeSyncError("时间偏差过大")
    return int(t2)


class Verify:
    app_id = APP_ID
    key_path = KEY_PATH
    
    def __init__(self) -> None:
        self.error_message: str = ""
        self.key_info: Key = Key({})
        self.if_save_key: bool = SAVE_KEY_FILE

        self.key: str = ""
        if self.if_save_key:
            self.key = Tools.load_key(self.key_path)
            if not self.key: logger.warning("未找到密钥文件")
        if not self.key: self.key = input("请输入密钥(为空退出): ")
        if not self.key: logger.error("未输入密钥，程序退出"); sys.exit(0)
        
    def get_state(self) -> bool:
        if self.verify():
            if self.if_save_key:
                Tools.save_key(self.key, self.key_path)
                logger.info("密钥验证成功 已保存密钥文件")
            else:
                logger.info("密钥验证成功(参数设置为不保存密钥文件)")
            return True
        else:
            logger.error("密钥验证失败")
            if self.if_save_key: Tools.save_key("", self.key_path)
            return False
    
    def verify(self) -> bool:
        vp: int = 0
        created_time: int = 0
        username: str = ""
        id: str = ""
        etn: bool = False
        try:
            for _ in range(10):
                # 尝试用不同的偏移量解密（因为校验码可能是0-9）
                logger.debug(f"possible second_checkcode: {_}")
                second_decrypted = None
                second_checkcode = None
                for offset in range(10):
                    try:
                        temp_decrypted = Tools.decrypt(self.key, offset)
                        if temp_decrypted.endswith(f"#{offset}"):
                            second_decrypted = temp_decrypted[:-2]  # 移除校验码部分
                            second_checkcode = offset
                            break
                    except:
                        continue
                
                if second_decrypted is None:
                    self.error_message = "无法解密第二层加密"
                    continue
                
                # 验证第二层校验码
                expected_second_checkcode = sum(ord(c) for c in second_decrypted) % 10
                if expected_second_checkcode != second_checkcode:
                    self.error_message = f"第二层校验码验证失败：期望{expected_second_checkcode}，实际{second_checkcode}"
                    continue
                
                # 解析第二层内容
                second_parts = second_decrypted.split('#')
                if len(second_parts) < 3:
                    self.error_message = "第二层内容格式错误"
                    continue
                
                first_encrypted = second_parts[0]
                id = second_parts[1]
                username = second_parts[2]
                
                # 尝试用不同的偏移量解密第一层
                first_decrypted = None
                first_checkcode = None
                for offset in range(10):
                    logger.debug(f"possible first_checkcode: {offset}")
                    try:
                        temp_decrypted = Tools.decrypt(first_encrypted, offset)
                        if temp_decrypted.endswith(f"#{offset}"):
                            first_decrypted = temp_decrypted[:-2]  # 移除校验码部分
                            first_checkcode = offset
                            break
                    except:
                        continue
                
                if first_decrypted is None:
                    self.error_message = "无法解密第一层加密"
                    continue
                
                # 验证第一层校验码
                expected_first_checkcode = sum(ord(c) for c in first_decrypted) % 10
                if expected_first_checkcode != first_checkcode:
                    self.error_message = f"第一层校验码验证失败：期望{expected_first_checkcode}，实际{first_checkcode}"
                    continue
                
                # 解析第一层内容
                first_parts = first_decrypted.split('#')
                if len(first_parts) < 2:
                    self.error_message = "第一层内容格式错误"
                    continue
                
                mixed_part = first_parts[0]
                vp = int(first_parts[1])
                
                # 解析混合部分以获取日期信息
                if len(mixed_part) % 2 != 0:
                    self.error_message = "混合部分格式错误"
                    continue
                
                # 分离数字和字母部分
                numbers = mixed_part[::2]  # 奇数位是数字
                letters = mixed_part[1::2]  # 偶数位是字母
                
                # 验证字母部分是否是数字部分的转换
                expected_letters = ''.join(chr(int(n)+ord("a")) for n in numbers)
                expected_letters = expected_letters[::-1]  # 反转
                
                if letters != expected_letters:
                    self.error_message = "字母数字转换验证失败"
                    continue
                
                # 提取日期部分（数字部分中的奇数位）
                date_part = numbers[::2]
                if len(date_part) != 8:  # YYYYMMDD
                    self.error_message = "日期部分格式错误"
                    continue
                
                try:
                    year = int(date_part[:4])
                    month = int(date_part[4:6])
                    day = int(date_part[6:8])
                    generation_date = int(datetime(year, month, day).timestamp())
                    created_time = generation_date
                except ValueError:
                    self.error_message = "日期解析错误"
                    break
                logger.debug(f"part_number: {numbers}")
                logger.debug(f"part_letters: {letters}")
                logger.debug(f"part_number_date: {date_part}")
                logger.debug(f"id: {id}")
                logger.debug(f"username: {username}")

                real_time = get_timestamp()
                if real_time > created_time + vp * 24 * 60 * 60:
                    self.error_message = f"密钥已过期"
                    break

                # 验证产品id
                if id != self.app_id:
                    self.error_message = f"产品id验证失败"
                    break

                # 验证用户sid
                if username != Tools.get_sid() and username != "public":
                    self.error_message = f"用户sid验证失败"
                    break
                
                # 所有验证通过
                etn = True
                break
                
            self.key_info = Key(data={
                "vp": vp,
                "created_time": created_time,
                "app_id": id,
                "username": username,
                "etn": etn,
            })
            return etn
        
        except Exception as e:
            self.error_message = f"{str(e)}"
            return False

def key_verification() -> bool:
    print(f"{'='*55}")
    print(r"""   ____                     __                  _  __
  /  _/    _____ ________ _/ /____ _    _____  | |/_/
 _/ /| |/|/ / _ `/ __/ _ `/ __/ _ \ |/|/ / _ \_>  <  
/___/|__,__/\_,_/_/  \_,_/\__/\___/__,__/_//_/_/|_|

Powered By CloudScraper & Drissionpage & PyQT5
Author: Leaked翼龙 https://space.bilibili.com/616045770""")
    print(f"{'='*55}")
    while 1:
        v = Verify()
        if v.get_state(): return True
        else: logger.error(v.error_message)
    return False

# @key_verification
# def main():
#     """主程序"""
#     logger.info("执行主程序")
#     # 主程序逻辑

# if __name__ == "__main__":
#     main()
