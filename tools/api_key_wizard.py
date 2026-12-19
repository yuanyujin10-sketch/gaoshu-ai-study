"""前置工具：一键注册 / 充值 / 校验 API Key（面向完全不懂 AI 的新手）。

运行后：
1. 选择服务商（默认 DSH）；
2. 自动打开服务商的注册页与充值页（需要你自己注册、充值）；
3. 粘贴 API Key，自动校验；
4. 保存到 data/apikey_setup.json；之后登录网页在「我的 API Key」点「一键导入」。

用法：python tools/api_key_wizard.py
"""
from __future__ import annotations

import getpass
import json
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import llm  # noqa: E402
from app.config import LOCAL_SETUP_PATH, PROVIDER_PRESETS  # noqa: E402


def main() -> int:
    print("=" * 56)
    print("  高数 AI 学习包 · 一键配置 API Key 助手")
    print("=" * 56)
    print("说明：AI 功能需要调用 AI 服务商的接口，费用由你自己的 API Key 承担。")
    print("      本工具只帮你打开注册/充值页面并保存 Key，不会替你付款。\n")

    order = ["dsh", "deepseek", "openai", "custom"]
    for i, pid in enumerate(order, 1):
        p = PROVIDER_PRESETS[pid]
        print(f"  {i}. {p['label']}")
    choice = input("\n请选择服务商 [1-4，默认 1]: ").strip() or "1"
    try:
        provider = order[int(choice) - 1]
    except (ValueError, IndexError):
        provider = "dsh"
    preset = PROVIDER_PRESETS[provider]
    print("已选择:", preset["label"])

    base_url = preset.get("base_url") or ""
    model = preset.get("model") or ""
    vision = preset.get("vision_model") or ""

    if provider == "custom":
        base_url = input("API 地址（OpenAI 兼容，例如 https://xxx/v1）: ").strip()
        model = input("文本模型名: ").strip()
        vision = input("视觉模型名（可选，拍照搜题用）: ").strip()

    for label, url in (("注册页", preset.get("signup_url")), ("充值页", preset.get("recharge_url"))):
        if url:
            print(f"\n打开{label}: {url}")
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001
                pass
    print("\n如果浏览器没有自动打开，请手动复制上面的链接。")
    print("注册/登录后，在服务商的 API Keys 页面创建一个新的 Key，复制过来。\n")

    key = getpass.getpass("请粘贴 API Key（输入不显示）: ").strip()
    if not key:
        print("没有输入 Key，已退出。")
        return 1

    cfg = {"provider": provider, "base_url": base_url, "model": model, "vision_model": vision, "key": key}
    print("\n正在校验 Key 是否可用…")
    ok, message = llm.validate_config(cfg)
    print(("✓ " if ok else "✗ ") + message)
    if not ok:
        ans = input("校验未通过，仍然保存吗？(y/N): ").strip().lower()
        if ans != "y":
            return 1

    LOCAL_SETUP_PATH.write_text(
        json.dumps(
            {
                "provider": provider,
                "base_url": base_url,
                "model": model,
                "vision_model": vision,
                "api_key": key,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("\n✓ Key 已保存到本机（" + str(LOCAL_SETUP_PATH) + "）。")
    print("下一步：启动网页并登录，到「我的 API Key」点「一键导入」，即可开始使用。")
    print("（导入后本机这个明文文件会被自动删除。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
