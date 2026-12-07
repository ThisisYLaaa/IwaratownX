"""测试 VideoHanime1、VideoIwara 模型、日期前缀命名、无缓存磁盘匹配与自动日期回填。"""

from __future__ import annotations

import os

from iwaratownx.core import get_settings_manager
from iwaratownx.models.video import (
    VideoHanime1,
    VideoIwara,
    build_video_filename,
    check_downloaded_batch,
    format_duration,
    is_valid_date,
    parse_local_video_filename,
    sanitize_filename,
    strip_leading_date,
)


def test_sanitize_and_date_validation():
    assert sanitize_filename('a<b>c:d/e\\f|g?h*i.') == "a_b_c_d_e_f_g_h_i"
    assert sanitize_filename("   ") == "Untitled"
    assert is_valid_date("2026-11-17") is True
    assert is_valid_date("PastaPaprika") is False
    assert is_valid_date("2026-02-31") is False
    assert format_duration(125) == "02:05"
    assert format_duration("07:00") == "07:00"


def test_filename_helpers_and_parsing():
    assert strip_leading_date("[2026-05-01][2026-05-01][Author] Clip") == "[Author] Clip"
    assert (
        build_video_filename("[2026-05-01][Author] Clip", "2026-05-01")
        == "[2026-05-01][Author] Clip.mp4"
    )
    assert build_video_filename("[Author] Clip", "", allow_undated=False) == ""
    assert build_video_filename("[Author] Clip", "", allow_undated=True) == "[Author] Clip.mp4"

    assert parse_local_video_filename("[2026-11-17][Author] Demo.mp4") == (
        "2026-11-17",
        "[Author] Demo",
    )
    assert parse_local_video_filename("PlainTitle.mkv") == ("", "PlainTitle")
    assert parse_local_video_filename("[2026-11-17][Author] Demo.mp4.part") is None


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
    assert v.filename == "[2026-11-17][PastaPaprika] Angels of Delusion.mp4"
    assert v.stitle == v.filename
    # 动态属性：修改 date 后 stitle / filename 自动同步
    v.date = "2026-11-18"
    assert v.filename == "[2026-11-18][PastaPaprika] Angels of Delusion.mp4"
    assert v.update_date_from_title() is False
    assert v.date == "2026-11-18"


def test_disk_first_detection_and_date_backfill_without_cache(tmp_path):
    get_settings_manager().settings["download_path"] = str(tmp_path)

    # 即使缓存为空（v_undated.date == ""），只要磁盘存在 [YYYY-MM-DD]标题.mp4 也能判已下载并回填日期
    v_undated = VideoHanime1(
        {
            "direct_url": "https://hanime1.me/watch?v=1",
            "parent_url": "https://hanime1.me/search",
            "author": "CreatorA",
            "title": "[CreatorA] Clip 1",
        }
    )
    v_missing = VideoHanime1(
        {
            "direct_url": "https://hanime1.me/watch?v=2",
            "parent_url": "https://hanime1.me/search",
            "author": "CreatorA",
            "title": "[CreatorA] Clip 2",
        }
    )
    assert v_undated.date == ""
    assert v_undated.stitle == "no_date"

    os.makedirs(v_undated.download_path, exist_ok=True)
    with open(
        os.path.join(v_undated.download_path, "[2026-05-01][CreatorA] Clip 1.mp4"),
        "wb",
    ) as f:
        f.write(b"ok")
    # 存在 .part 临时文件不应误判为已下载
    with open(
        os.path.join(v_missing.download_path, "[2026-05-02][CreatorA] Clip 2.mp4.part"),
        "wb",
    ) as f:
        f.write(b"partial")

    status = check_downloaded_batch([v_undated, v_missing])
    assert status[v_undated.direct_url] is True
    assert v_undated.date == "2026-05-01"
    assert v_undated.filename == "[2026-05-01][CreatorA] Clip 1.mp4"
    assert status[v_missing.direct_url] is False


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
    assert vi.filename == "[2026-08-01]Demo_Scene_.mp4"
    assert vi.stitle == "[2026-08-01]Demo_Scene_.mp4"
    assert vi.duration_text == "01:35"
    assert vi.thumbnail_url.endswith("/f1/thumbnail-03.jpg")
