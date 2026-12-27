"""AI 公式渲染回归：DeepSeek 可能返回 \\(...\\) / \\[...\\]，不能只支持 $...$。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
SKILL = (ROOT / "skills" / "内置AI.md").read_text(encoding="utf-8")


def test_mathjax_accepts_dollar_and_raw_bracket_delimiters():
    # MathJax 配置必须同时包含 $ / $$ 与 \( \) / \[ \]。
    assert r"['\\(', '\\)']" in INDEX
    assert r"['\\[', '\\]']" in INDEX


def test_wrap_math_and_selection_support_raw_delimiters():
    # 引用/划选前的前端包装逻辑也要识别原始 LaTeX 分隔符。
    assert r"\\\[([\s\S]+?)\\\]" in APP_JS
    assert r"\\\(([\s\S]+?)\\\)" in APP_JS
    assert "indexOf('\\\\')" in APP_JS


def test_ai_prompt_allows_only_standard_delimiters():
    assert r"不要使用 `\(...\)` / `\[...\]`" in SKILL
