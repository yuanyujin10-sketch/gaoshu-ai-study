"""把题库题卡按 md 的大小标题坐标导出成一一对应的映射表。

用法：python tools/export_bank_coords.py
输出：docs/题库坐标映射.md
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import bank, crops  # noqa: E402
from app import config  # noqa: E402

OUT = ROOT / "docs" / "题库坐标映射.md"


def main() -> None:
    cards = bank.load_bank()["cards"]
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for c in cards:
        path = c.get("heading_path") or []
        ch = path[0] if path else (c.get("chapter_title") or "")
        sec = path[1] if len(path) > 1 else (c.get("section_title") or c.get("number") or "")
        groups[(c.get("md_file") or "", ch, sec)].append(c)

    lines: list[str] = []
    lines.append("# 题库坐标映射（md 大小标题 ↔ 题卡 ↔ 截图）")
    lines.append("")
    lines.append("> 由 `tools/export_bank_coords.py` 生成。坐标 = **章-节-例序号/题序号**：")
    lines.append("> 教材例题 `1-1-例3`；课后习题 `5-1-第5题`；总习题 `5-总习题-第5题`（同名重复题号加（1）（2））。")
    lines.append("> 每一条题卡在 `data/question_bank.json` 里有唯一 `coord`、完整标题路径 `coord_long` 和 `md_line`；")
    lines.append("> 文字不完整的题卡对应 `data/question_crops/{题卡id}.png` 单题截图，")
    lines.append("> 截图页位置（原书页 / PDF 页）也记录在 `data/question_crops/{题卡id}.json`。")
    lines.append("")
    order = [bank.kb.TEXTBOOK_FILE, bank.kb.EXERCISE_FILE]
    md_files = sorted({k[0] for k in groups}, key=lambda x: order.index(x) if x in order else 99)
    for md_file in md_files:
        lines.append(f"## {md_file}")
        lines.append("")
        chapters = sorted({k[1] for k in groups if k[0] == md_file}, key=lambda ch: min(c.get("md_line") or 0 for c in cards if c.get("md_file") == md_file and (c.get("heading_path") or [""])[0] == ch))
        for ch in chapters:
            lines.append(f"### {ch}")
            lines.append("")
            sections = sorted(
                {k[2] for k in groups if k[0] == md_file and k[1] == ch},
                key=lambda sec: min(c.get("md_line") or 0 for c in cards if c.get("md_file") == md_file and (c.get("heading_path") or ["", ""])[0] == ch and ((c.get("heading_path") or ["", ""])[1] if len(c.get("heading_path") or []) > 1 else (c.get("section_title") or c.get("number") or "")) == sec),
            )
            for sec in sections:
                lines.append(f"#### {sec}")
                lines.append("")
                items = sorted(groups[(md_file, ch, sec)], key=lambda c: c.get("md_line") or 0)
                for c in items:
                    if c.get("incomplete"):
                        status = "截图" + ("（已生成）" if crops.has_crop(c["id"]) else "（待生成/回退整页）")
                    else:
                        status = "文字（扫描成功）"
                    pages = ""
                    if c.get("book_page"):
                        pages += f"原书第 {c['book_page']} 页"
                    if c.get("pdf_page"):
                        pages += ("；" if pages else "") + f"PDF 第 {c['pdf_page']} 页"
                    line = f"- `{c['coord']}` → `{c['id']}`（{c['number']}；md 第 {c.get('md_line')} 行"
                    if pages:
                        line += f"；{pages}"
                    line += f"）— {status}"
                    lines.append(line)
                lines.append("")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written {OUT} ({len(cards)} cards)")


if __name__ == "__main__":
    main()
