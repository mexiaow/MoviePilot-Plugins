"""
DramaRadar 纯逻辑单元测试。

依赖 MoviePilot 宿主环境（插件以 app.plugins.dramaradar 路径导入）：
    <MoviePilot>/.venv/bin/python -m pytest tests/v3/dramaradar
"""

import ssl

import pytest

from app.plugins.dramaradar import (
    build_maoyan_ssl_context,
    extract_online_days,
    extract_online_desc,
    extract_platform,
    normalize_name_key,
    parse_web_heat_items,
)

SAMPLE_HTML = """
<div class="web-heat">
  <p class="video-name">天才女友</p>
  <p class="web-info">腾讯视频 上线首日</p>
  <p class="video-name">天才，女友</p>
  <p class="web-info">腾讯视频 上线2天</p>
  <p class="video-name">逐玉</p>
  <p class="web-info">爱奇艺 上线5天</p>
</div>
"""


def test_normalize_name_key_ignores_punctuation_and_spaces():
    assert normalize_name_key("天才女友") == normalize_name_key("天才，女友")
    assert normalize_name_key("天才女友") == normalize_name_key("天才 女友")
    assert normalize_name_key("Love Game") == normalize_name_key("love-game！")
    assert normalize_name_key("逐玉") != normalize_name_key("逐月")


def test_parse_web_heat_items_dedupes_punctuation_variants():
    items = parse_web_heat_items(SAMPLE_HTML)
    assert [item.name for item in items] == ["天才女友", "逐玉"]
    assert items[0].platform == "腾讯视频"
    assert items[0].online_desc == "上线首日"
    assert items[1].platform == "爱奇艺"


def test_parse_web_heat_items_raises_when_no_names():
    with pytest.raises(RuntimeError):
        parse_web_heat_items("<html><body>blocked</body></html>")


def test_extract_platform_and_online_desc():
    assert extract_platform("腾讯视频 上线首日") == "腾讯视频"
    assert extract_platform("无上线信息") == "无上线信息"
    assert extract_online_desc("腾讯视频 上线首日") == "上线首日"
    assert extract_online_desc("腾讯视频") == ""


def test_extract_online_days():
    assert extract_online_days("上线首日") == 1
    assert extract_online_days("上线今日") == 1
    assert extract_online_days("上线2天") == 2
    assert extract_online_days("上线 12 天") == 12
    assert extract_online_days("上线中") is None
    assert extract_online_days("") is None


def test_maoyan_ssl_context_forces_tls12():
    """猫眼风控会拒绝默认 TLS 1.3 指纹，抓取必须使用 TLS 1.2。"""
    context = build_maoyan_ssl_context()
    assert context.minimum_version == ssl.TLSVersion.TLSv1_2
    assert context.maximum_version == ssl.TLSVersion.TLSv1_2
