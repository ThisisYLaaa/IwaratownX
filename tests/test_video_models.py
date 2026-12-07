"""测试 VideoHanime1、VideoIwara 模型、日期校验和批量目录扫描。"""

from __future__ import annotations

import os

from iwaratownx.core import get_settings_manager
from iwaratownx.models.video import (
    VideoHanime1,
    VideoIwara,
    check_downloaded_batch,
    format_duration,
    is_valid_date,
    sanitize_filename,
)


def test_sanitize_and_date_validation():
    assert sanitize_filename('a<b>c:d/e\\f|g?h*i.') == "a_b_c_d_e_f_g_h_i"
    assert sanitize_filename("   ") == "Untitled"
    assert is_valid_date("2026-11-17") is True
    assert is_valid_date("PastaPaprika") is False
    assert is_valid_date("2026-02-31") is False
    assert format_duration(125) == "02:05"
    assert format_duration("07:00") == "07:00"


def test_hanime1_valid_date_never_overwritten_by_author(tmp_path):
    get_settings_manager().settings["download_path"] = str(tmp_path)

    v = VideoHanime1(
        {
            "direct_url": "https://hanime1.me/watch?v=409229",
            "parent_url": "https://hanime1.me/search?query=PastaPaprika",
            "author": "PastaPaprika",
            "title": "[PastaPaprika] Angels of Delusion",
            "date": "2026-11-17",
            "duration": "07:00",
        }
    )
    assert v.date == "2026-11-17"
    assert v.stitle == "[2026-11-17][PastaPaprika] Angels of Delusion.mp4"
    # update_date_from_title 绝不会把 [PastaPaprika] 当成日期
    assert v.update_date_from_title() is False
    assert v.date == "2026-11-17"


def test_batch_download_detection(tmp_path):
    get_settings_manager().settings["download_path"] = str(tmp_path)

    v1 = VideoHanime1(
        {
            "direct_url": "https://hanime1.me/watch?v=1",
            "parent_url": "https://hanime1.me/search",
            "author": "CreatorA",
            "title": "Clip 1",
            "date": "2026-05-01",
        }
    )
    v2 = VideoHanime1(
        {
            "direct_url": "https://hanime1.me/watch?v=2",
            "parent_url": "https://hanime1.me/search",
            "author": "CreatorA",
            "title": "Clip 2",
            "date": "2026-05-02",
        }
    )

    os.makedirs(v1.download_path, exist_ok=True)
    with open(v1.local_file_path, "wb") as f:
        f.write(b"ok")

    status = check_downloaded_batch([v1, v2])
    assert status[v1.direct_url] is True
    assert status[v2.direct_url] is False


def test_video_iwara_model(tmp_path):
    vi = VideoIwara(
        {
            "id": "abc123",
            "title": "Demo:Scene*",
            "user": {"name": "Artist1", "id": "u1", "username": "artist1"},
            "file": {"id": "f1", "duration": 95, "size": 1024},
            "numViews": 15000,
            "numLikes": 420,
            "thumbnail": 3,
            "createdAt": "2026-08-01T10:00:00.000Z",
        },
        download_path=str(tmp_path),
    )
    assert vi.date == "2026-08-01"
    assert vi.stitle == "[2026-08-01]Demo_Scene_.mp4"
    assert vi.duration_text == "01:35"
    assert vi.thumbnail_url.endswith("/f1/thumbnail-03.jpg")
