"""Windows 1.1.5 前端同步项的静态回归。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
STYLES = (ROOT / "app" / "static" / "styles.css").read_text(encoding="utf-8")


def test_ai_panel_has_maximize_and_two_resize_handles_without_suggestions():
    assert 'id="ai-max"' in INDEX
    assert 'class="btn small ghost panel-max-btn"' in INDEX
    assert INDEX.count('class="panel-resize"') == 4
    assert 'data-resize="bl"' in INDEX and 'data-resize="br"' in INDEX
    assert 'id="ai-suggest"' not in INDEX
    assert "AI_SUGGEST" not in APP_JS


def test_sidebar_has_recommend_and_donation():
    assert "推荐给同学" in APP_JS
    assert "身边正在备考高数的朋友" in APP_JS
    assert "支持作者" in APP_JS
    assert "做这个软件熬了三个通宵" in APP_JS
    assert "/static/donate-wechat.jpg" in APP_JS
    assert (ROOT / "app" / "static" / "donate-wechat.jpg").is_file()


def test_no_share_registration_and_every_launch_update_prompt():
    assert "platform-reg-panel" not in INDEX
    assert "platform-reg-panel" not in APP_JS
    assert "/api/auth/register/client" in (ROOT / "app" / "platform.py").read_text(encoding="utf-8")
    assert "gs_update_seen" not in APP_JS
    assert "当前已是最新版本" in APP_JS
    assert "clientUpdateChecked" in APP_JS


def test_version_and_panel_css():
    assert "let APP_VERSION = '1.1.8.1';" in APP_JS
    assert "const UI_VERSION = '1.1.7.6';" in APP_JS
    assert "1.1.8" in (ROOT / "desktop" / "app.csproj").read_text(encoding="utf-8")
    desktop_config = (ROOT / "desktop" / "desktop-config.json").read_text(encoding="utf-8-sig")
    assert "http://127.0.0.1:8000/" in desktop_config
    assert '"auto_start_local": true' in desktop_config
    assert '[data-resize="bl"]' in STYLES
    assert '[data-resize="br"]' in STYLES
    assert ".sidebar-donate" in STYLES
    assert ".sidebar-note" in STYLES


def test_voice_floating_widget_is_hidden():
    assert 'id="voice-btn"' not in INDEX
    assert ".voice-fab" not in STYLES
    # 后端和桥接暂留，后续可以只放回按钮恢复。
    assert "initVoiceInput" in APP_JS
