"""测试 CacheManager 精简缓存、延迟保存、v2 迁移及异常日期/重复前缀修复。"""

from __future__ import annotations

import json

from iwaratownx.core.cache_manager import CacheManager
from iwaratownx.models.video import VideoHanime1


def test_legacy_cache_migration_and_slim_flush(tmp_path):
    CacheManager.reset()
    legacy = tmp_path / "iwtx_cache_2.0.0.json"
    legacy.write_text(
        json.dumps(
            {
                "https://hanime1.me/watch?v=1": {
                    "title": "[Author] Test",
                    "date": "2026-01-10",
                }
            }
        ),
        encoding="utf-8",
    )
    new_cache = tmp_path / "data" / "cache.json"
    cm = CacheManager(cache_file=str(new_cache), legacy_file=str(legacy))

    assert new_cache.exists()
    assert cm.get_cache("https://hanime1.me/watch?v=1")["date"] == "2026-01-10"

    v = VideoHanime1(
        {
            "direct_url": "https://hanime1.me/watch?v=2",
            "parent_url": "https://hanime1.me/search?query=a",
            "author": "AuthorB",
            "title": "[2026-02-14][AuthorB] Second",
            "date": "2026-02-14",
            "view": 12345,
            "duration": "04:00",
        }
    )
    cm.set_cache([v], auto_save=False)
    cm.flush()
    reloaded = json.loads(new_cache.read_text(encoding="utf-8"))
    # 精简缓存仅保留 date 和剥离日期前缀的 title，不存冗余字段
    assert reloaded["https://hanime1.me/watch?v=2"] == {
        "date": "2026-02-14",
        "title": "[AuthorB] Second",
    }


def test_find_and_fix_duplicate_stitle_and_local_file(tmp_path):
    dl_dir = tmp_path / "AuthorX"
    dl_dir.mkdir(parents=True)
    dup_file = dl_dir / "[2026-03-01][2026-03-01]MyVideo.mp4"
    dup_file.write_bytes(b"video-data")

    CacheManager.reset()
    cache_file = tmp_path / "cache.json"
    cache_file.write_text(
        json.dumps(
            {
                "https://hanime1.me/watch?v=10": {
                    "title": "MyVideo",
                    "date": "2026-03-01",
                    "stitle": "[2026-03-01][2026-03-01]MyVideo.mp4",
                    "download_path": str(dl_dir),
                },
                "https://hanime1.me/watch?v=11": {
                    "title": "BadDateVideo",
                    "date": "AuthorName",
                    "stitle": "[AuthorName]BadDateVideo.mp4",
                    "download_path": str(dl_dir),
                },
            }
        ),
        encoding="utf-8",
    )

    cm = CacheManager(cache_file=str(cache_file), legacy_file="")
    invalid = cm.find_invalid_dates()
    kinds = {url: kind for url, kind, _ in invalid}
    assert kinds["https://hanime1.me/watch?v=10"] == "duplicate_stitle"
    assert kinds["https://hanime1.me/watch?v=11"] == "bad_date"

    new_name = cm._rename_duplicate_local_file("https://hanime1.me/watch?v=10", "2026-03-01")
    assert new_name == "[2026-03-01]MyVideo.mp4"
    fixed_file = dl_dir / "[2026-03-01]MyVideo.mp4"
    assert fixed_file.exists()
    assert not dup_file.exists()
    assert cm.cache["https://hanime1.me/watch?v=10"] == {
        "date": "2026-03-01",
        "title": "MyVideo",
    }
