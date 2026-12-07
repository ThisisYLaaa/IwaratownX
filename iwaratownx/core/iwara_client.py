"""Iwara API 客户端模块
提供线程安全的 Iwara REST API 访问、认证管理与断点续传下载能力。
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from typing import Callable, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import cloudscraper
import requests
from requests import auth

from iwaratownx.utils import get_logger

logger = get_logger("IwaraClient")

API_URL = "https://api.iwara.tv"
FILE_URL = "https://files.iwara.tv"
_SHA_POSTFIX = "mSvL05GfEmeEmsEYfGCnVpEjYgTJraJN"

_QUALITY_PRIORITY = {
    "Source": 100,
    "1080": 90,
    "720": 80,
    "480": 70,
    "360": 60,
}


def _format_speed(speed_bps: float) -> str:
    if speed_bps <= 0:
        return ""
    if speed_bps >= 1024 * 1024:
        return f"{speed_bps / (1024 * 1024):.1f} MB/s"
    if speed_bps >= 1024:
        return f"{speed_bps / 1024:.0f} KB/s"
    return f"{speed_bps:.0f} B/s"


class BearerAuth(auth.AuthBase):
    """Bearer Token 认证处理器。"""

    def __init__(self, token: str) -> None:
        self.token = token

    def __call__(self, r):
        r.headers["Authorization"] = f"Bearer {self.token}"
        return r


class IwaraApiClient:
    """线程安全的 Iwara API 客户端（支持多视频真并行下载）。"""

    def __init__(self, email: str = "", password: str = "") -> None:
        self._local = threading.local()
        self._auth_lock = threading.RLock()
        self.email: str = email
        self.password: str = password
        self.api_url: str = API_URL
        self.file_url: str = FILE_URL
        self._token: Optional[str] = None

    def _get_scraper(self):
        scraper = getattr(self._local, "scraper", None)
        if scraper is None:
            scraper = cloudscraper.create_scraper()
            self._local.scraper = scraper
        return scraper

    @property
    def token(self) -> Optional[str]:
        with self._auth_lock:
            return self._token

    @token.setter
    def token(self, value: Optional[str]) -> None:
        with self._auth_lock:
            self._token = value

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        token = self.token
        if token and "auth" not in kwargs:
            kwargs["auth"] = BearerAuth(token)
        kwargs.setdefault("timeout", 20)
        return self._get_scraper().request(method, url, **kwargs)

    def login(
        self, email: Optional[str] = None, password: Optional[str] = None
    ) -> Tuple[bool, str]:
        """登录 Iwara 账号并返回 ``(是否成功, 消息)``。"""
        with self._auth_lock:
            if email is not None:
                self.email = email
            if password is not None:
                self.password = password

            if not self.email or not self.password:
                return False, "请填写邮箱和密码"

            url = f"{self.api_url}/user/login"
            try:
                r = self._get_scraper().post(
                    url,
                    json={"email": self.email, "password": self.password},
                    timeout=20,
                )
            except Exception as e:
                logger.error(f"Iwara 登录请求失败: {e}")
                return False, f"网络请求失败: {e}"

            try:
                body = r.json()
            except ValueError:
                body = {}

            token = body.get("token") if isinstance(body, dict) else None
            if r.status_code == 200 and token:
                self._token = token
                logger.info("Iwara API 登录成功")
                return True, "登录成功"

            self._token = None
            err_msg = (
                body.get("message")
                if isinstance(body, dict) and body.get("message")
                else f"HTTP {r.status_code}"
            )
            logger.warning(f"Iwara 登录失败: {err_msg}")
            return False, str(err_msg)

    def logout(self) -> None:
        """清除内存中的认证 Token 与凭据（无需重启立即生效）。"""
        with self._auth_lock:
            self._token = None
            self.email = ""
            self.password = ""
            logger.info("Iwara 客户端已退出登录")

    def search_users(
        self, query: str, page: int = 0, sort: str = "relevance"
    ) -> requests.Response:
        return self._request(
            "GET",
            f"{self.api_url}/search",
            params={"type": "users", "page": page, "query": query, "sort": sort},
        )

    def search_videos(
        self, query: str, page: int = 0, sort: str = "relevance"
    ) -> requests.Response:
        return self._request(
            "GET",
            f"{self.api_url}/search",
            params={"type": "videos", "page": page, "query": query, "sort": sort},
        )

    def get_videos(
        self,
        sort: str = "date",
        rating: str = "all",
        page: int = 0,
        limit: int = 32,
        subscribed: bool = False,
        user: Optional[str] = None,
    ) -> requests.Response:
        params = {
            "sort": sort,
            "rating": rating,
            "page": page,
            "limit": limit,
            "subscribed": "true" if subscribed else "false",
        }
        if user:
            params["user"] = user
        return self._request("GET", f"{self.api_url}/videos", params=params)

    def get_video(self, video_id: str) -> requests.Response:
        return self._request("GET", f"{self.api_url}/video/{video_id}")

    def download_video(
        self,
        video_id: str,
        save_path: str,
        quality: str = "Source",
        progress_callback: Optional[Callable[[float, str, str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> bool:
        """流式下载视频直接写入 ``save_path``（经 ``.part`` 断点续传）。"""
        if cancel_event and cancel_event.is_set():
            return False

        os.makedirs(os.path.dirname(os.path.abspath(save_path)), exist_ok=True)
        if os.path.exists(save_path):
            logger.info(f"[{video_id}] 文件已存在，跳过下载")
            if progress_callback:
                progress_callback(100.0, "", "已存在")
            return True

        if progress_callback:
            progress_callback(0.0, "", "解析视频资源...")

        resp = self.get_video(video_id)
        if resp.status_code != 200:
            raise RuntimeError(f"获取视频信息失败: HTTP {resp.status_code}")

        video = resp.json()
        file_url = video.get("fileUrl")
        if not file_url:
            raise RuntimeError("视频响应中缺少 fileUrl（可能需要登录或视频已被设为私密）")

        parsed = urlparse(file_url)
        file_id = parsed.path.rstrip("/").split("/")[-1]
        expires = parse_qs(parsed.query).get("expires", [None])[0]
        if not file_id or not expires:
            raise RuntimeError(f"无法解析 fileUrl 参数: {file_url}")

        sha_key = "_".join([file_id, expires, _SHA_POSTFIX])
        version_hash = hashlib.sha1(sha_key.encode("utf-8")).hexdigest()

        headers = {
            "X-Version": version_hash,
            "Accept": "application/json",
            "Referer": "https://www.iwara.tv/",
            "X-Site": "iwara.tv",
        }

        res_resp = self._request("GET", file_url, headers=headers)
        if res_resp.status_code != 200:
            raise RuntimeError(f"获取画质列表失败: HTTP {res_resp.status_code}")

        resources = res_resp.json()
        if not isinstance(resources, list) or not resources:
            raise RuntimeError("未找到可用的视频下载源")

        resources.sort(
            key=lambda r: _QUALITY_PRIORITY.get(r.get("name", ""), 0),
            reverse=True,
        )

        selected = next(
            (r for r in resources if r.get("name") == quality),
            resources[0],
        )
        raw_dl = selected.get("src", {}).get("download", "")
        if not raw_dl:
            raise RuntimeError("选中画质缺少下载链接")
        download_link = (
            raw_dl if raw_dl.startswith("http") else f"https:{raw_dl}"
        )

        part_file = f"{save_path}.part"
        max_retries = 12
        total_size = 0

        try:
            head_resp = self._get_scraper().head(download_link, timeout=15)
            content_range = head_resp.headers.get("Content-Range", "")
            if "/" in content_range:
                total_size = int(content_range.split("/")[-1])
            elif head_resp.headers.get("Content-Length"):
                total_size = int(head_resp.headers["Content-Length"])
        except Exception:
            pass

        chosen_quality = selected.get("name", quality)
        logger.info(f"[{video_id}] 开始下载 (画质={chosen_quality})")

        for attempt in range(1, max_retries + 1):
            if cancel_event and cancel_event.is_set():
                logger.info(f"[{video_id}] 下载已取消")
                return False

            resume_pos = os.path.getsize(part_file) if os.path.exists(part_file) else 0
            req_headers = {"Range": f"bytes={resume_pos}-"} if resume_pos > 0 else {}

            try:
                dl_resp = self._get_scraper().get(
                    download_link,
                    headers=req_headers,
                    stream=True,
                    timeout=(15, 60),
                )
                dl_resp.raise_for_status()

                if resume_pos > 0 and dl_resp.status_code == 200:
                    resume_pos = 0
                    mode = "wb"
                elif resume_pos > 0 and dl_resp.status_code == 206:
                    mode = "ab"
                else:
                    mode = "wb"

                if total_size <= 0:
                    content_range = dl_resp.headers.get("Content-Range", "")
                    if "/" in content_range:
                        try:
                            total_size = int(content_range.split("/")[-1])
                        except ValueError:
                            pass
                    elif dl_resp.headers.get("Content-Length"):
                        try:
                            total_size = resume_pos + int(dl_resp.headers["Content-Length"])
                        except ValueError:
                            pass

                downloaded_round = 0
                last_emit_ts = time.monotonic()
                window_bytes = 0

                with open(part_file, mode) as f:
                    for chunk in dl_resp.iter_content(chunk_size=64 * 1024):
                        if cancel_event and cancel_event.is_set():
                            logger.info(f"[{video_id}] 下载已取消")
                            return False
                        if not chunk:
                            continue
                        f.write(chunk)
                        chunk_len = len(chunk)
                        downloaded_round += chunk_len
                        window_bytes += chunk_len

                        now = time.monotonic()
                        elapsed = now - last_emit_ts
                        if elapsed >= 0.15 and progress_callback:
                            current = resume_pos + downloaded_round
                            pct = (
                                min(99.9, current * 100.0 / total_size)
                                if total_size > 0
                                else 0.0
                            )
                            speed_str = _format_speed(window_bytes / elapsed)
                            progress_callback(
                                pct, speed_str, f"下载中 ({chosen_quality})"
                            )
                            last_emit_ts = now
                            window_bytes = 0

                os.replace(part_file, save_path)
                if progress_callback:
                    progress_callback(100.0, "", "已完成")
                logger.info(f"[{video_id}] 下载完成: {save_path}")
                return True

            except Exception as e:
                logger.warning(
                    f"[{video_id}] 第 {attempt}/{max_retries} 次尝试失败: {e}"
                )
                if attempt >= max_retries:
                    raise RuntimeError(f"下载失败 ({video_id}): {e}") from e
                wait_seconds = min(5 + 3 * attempt, 30)
                if progress_callback:
                    progress_callback(
                        0.0, "", f"连接中断，{wait_seconds}s 后重试 ({attempt}/{max_retries})"
                    )
                if cancel_event:
                    if cancel_event.wait(wait_seconds):
                        return False
                else:
                    time.sleep(wait_seconds)

        return False
