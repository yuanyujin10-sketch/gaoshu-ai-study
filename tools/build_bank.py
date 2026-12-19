"""构建题库：从 AI炼化/ 的教材与习题全解抽取题卡、做题卡索引与速成课知识点映射。

用法：python tools/build_bank.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import bank, kb  # noqa: E402


def main() -> None:
    kb.reset_cache()
    bank.reset_cache()
    data = bank.build_bank()
    print("题库构建完成：")
    for k, v in data["stats"].items():
        print(f"  {k}: {v}")
    print(f"  bank.json: {bank.BANK_PATH}")


if __name__ == "__main__":
    main()
