"""测试 Hanime1 搜索 HTML 解析：繁体/简体播放量、广告过滤、无重复 parent_url。"""

from __future__ import annotations

from bs4 import BeautifulSoup

from iwaratownx.core.search_engine import SearchEngine

SAMPLE_HTML = """
<html><body>
  <div class="video-item-container" title="廣告遊戲">
    <a class="video-link" href="https://l.erodalabs.com/s/1L6gaU">
      <div class="stat-item">贊助商</div>
    </a>
  </div>
  <div class="video-item-container" title="[PastaPaprika] Angels of Delusion (4K)">
    <div class="horizontal-card">
      <a class="video-link" href="https://hanime1.me/watch?v=409229">
        <div class="thumb-container">
          <img class="main-thumb" src="https://img.example/409229.jpg" />
          <div class="duration">07:00</div>
          <div class="stats-container">
            <div class="stat-item">100%</div>
            <div class="stat-item">38.6萬次</div>
          </div>
        </div>
      </a>
      <div class="subtitle">
        <a href="https://hanime1.me/search?query=PastaPaprika">PastaPaprika</a>
        <span class="subtitle-time">• 5天前</span>
      </div>
    </div>
  </div>
  <div class="video-item-container" title="NoBracketTitle">
    <a class="video-link" href="https://hanime1.me/watch?v=500001">
      <div class="duration">03:12</div>
      <div class="stat-item">1.2万次</div>
    </a>
    <div class="subtitle"><a href="#">SubAuthor</a></div>
  </div>
</body></html>
"""


def test_parse_hanime1_search_results():
    soup = BeautifulSoup(SAMPLE_HTML, "html.parser")
    req_url = "https://hanime1.me/search?query=%5BPastaPaprika%5D&page=1"
    videos = SearchEngine._parse_search_results(soup, req_url)

    assert len(videos) == 2

    v0 = videos[0]
    assert v0.author == "PastaPaprika"
    assert v0.view == 386000
    assert v0.duration_text == "07:00"
    assert v0.parent_url == req_url
    assert v0.parent_url.count("?query=") == 1
    assert v0.thumbnail_url == "https://img.example/409229.jpg"
    assert v0.relative_time == "5天前"
    assert v0.like_rate == "100%"

    v1 = videos[1]
    assert v1.author == "SubAuthor"
    assert v1.view == 12000
