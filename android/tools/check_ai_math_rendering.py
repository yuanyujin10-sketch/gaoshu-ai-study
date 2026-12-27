"""Android 发布前公式渲染门禁。

检查前端是否同时支持 $...$、$$...$$、\\(...\\)、\\[...\\]。
用法：python tools/check_ai_math_rendering.py
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
INDEX = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")
SKILL = (ROOT / "skills" / "内置AI.md").read_text(encoding="utf-8")

checks = [
    ("MathJax 行内 \\(...\\)", r"['\\(', '\\)']" in INDEX),
    ("MathJax 独立 \\[...\\]", r"['\\[', '\\]']" in INDEX),
    ("公式引用包装 \\[...\\]", r"\\\[([\s\S]+?)\\\]" in APP_JS),
    ("公式引用包装 \\(...\\)", r"\\\(([\s\S]+?)\\\)" in APP_JS),
    ("AI 提示词禁止原始分隔符", r"不要使用 `\(...\)` / `\[...\]`" in SKILL),
]

failed = [name for name, ok in checks if not ok]
for name, ok in checks:
    print(("OK   " if ok else "FAIL ") + name)
if failed:
    raise SystemExit("AI 公式渲染门禁失败：" + "、".join(failed))
print("AI_MATH_RENDERING_OK")
