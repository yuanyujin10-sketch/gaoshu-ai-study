"""构建考点知识库：解析 AI炼化/ 下的三份 Markdown，生成 data/kb.json 与 data/kb_chunks.json。

用法：python tools/build_kb.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import kb  # noqa: E402


def main() -> None:
    kb.reset_cache()
    data = kb.build_kb()
    print("知识库构建完成：")
    for k, v in data["stats"].items():
        print(f"  {k}: {v}")
    chunks = kb.load_chunks()
    print(f"  检索分块: {len(chunks)}")
    print(f"  kb.json: {kb.config.KB_PATH}")
    print(f"  kb_chunks.json: {kb.config.CHUNKS_PATH}")


if __name__ == "__main__":
    main()
