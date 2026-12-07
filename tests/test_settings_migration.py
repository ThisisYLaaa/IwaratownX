"""测试 SettingsManager 加载、深合并、原子保存与 v2 -> v3 自动迁移。"""

from __future__ import annotations

import json

from iwaratownx.core.settings_manager import SettingsManager


def test_legacy_v2_settings_and_favor_counts_migration(tmp_path):
    SettingsManager.reset()

    legacy_st = tmp_path / "iwtx_st_2.0.0.json"
    legacy_st.write_text(
        json.dumps(
            {
                "source": "iwara",
                "hostname": "https://hanime1.me/",
                "download_path": str(tmp_path / "dl_h"),
                "max_threads": 8,
                "favor": {"hanime1": ["PastaPaprika", "酸雨"]},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    legacy_fc = tmp_path / "favor_counts_2.0.0.json"
    legacy_fc.write_text(json.dumps({"PastaPaprika": 3}), encoding="utf-8")

    new_st = tmp_path / "data" / "settings.json"
    new_fc = tmp_path / "data" / "favor_counts.json"

    mgr = SettingsManager(
        settings_file=str(new_st),
        legacy_file=str(legacy_st),
        favor_counts_file=str(new_fc),
        legacy_favor_counts_file=str(legacy_fc),
    )

    assert new_st.exists()
    assert mgr.settings["source"] == "iwara"
    assert mgr.settings["hostname"] == "https://hanime1.me"
    assert mgr.settings["max_threads"] == 8
    # 新增的 v3 默认字段应自动补全
    assert mgr.settings["theme"] == "dark"
    assert mgr.settings["iwara_quality"] == "Source"
    assert mgr.settings["favor"]["hanime1"] == ["PastaPaprika", "酸雨"]
    assert mgr.settings["favor"]["iwara"] == []

    counts = mgr.load_favor_counts()
    assert counts == {"PastaPaprika": 3}
    assert new_fc.exists()


def test_favorites_and_search_history_helpers(tmp_path):
    SettingsManager.reset()
    mgr = SettingsManager(
        settings_file=str(tmp_path / "s.json"),
        legacy_file="",
        favor_counts_file=str(tmp_path / "fc.json"),
        legacy_favor_counts_file="",
    )

    assert mgr.toggle_favorite("hanime1", "Alice") is True
    assert mgr.is_favorite("hanime1", "Alice") is True
    assert mgr.toggle_favorite("hanime1", "Alice") is False
    assert mgr.is_favorite("hanime1", "Alice") is False

    mgr.set_favorites("iwara", ["Bob", "alice", "Bob"])
    assert mgr.get_favorites("iwara") == ["alice", "Bob"]

    mgr.add_search_history("one")
    mgr.add_search_history("two")
    hist = mgr.add_search_history("one")
    assert hist == ["one", "two"]
