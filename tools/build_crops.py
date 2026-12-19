"""批量生成「题卡单题截图」：用 OCR 模板定位把每张不完整题卡从 PDF 页里裁出来。

用法：
    python tools/build_crops.py             # 只补还没生成的
    python tools/build_crops.py --force     # 全部重建
    python tools/build_crops.py --only tb-0012 ex-0193
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import bank, crops  # noqa: E402


def main() -> None:
    args = sys.argv[1:]
    force = "--force" in args
    only: list[str] = []
    if "--only" in args:
        idx = args.index("--only")
        only = args[idx + 1 :]
    cards = {c["id"]: c for c in bank.load_bank()["cards"]}
    ids = only or crops.card_ids_for_batch()
    finder = crops.MarkerFinder()
    ok = fail = skipped = 0
    failures: list[tuple[str, str]] = []
    t0 = time.time()
    for n, cid in enumerate(ids, 1):
        card = cards.get(cid)
        if not card:
            continue
        if not force and crops.has_crop(cid):
            skipped += 1
            continue
        result = crops.build_card_crop(finder, card)
        if result.get("ok"):
            ok += 1
            print(f"[{n}/{len(ids)}] {cid} {card['number']} -> {result['size']} pages={result['pages']}")
        else:
            fail += 1
            failures.append((cid, result.get("reason", "")))
            if force:
                # 重建时旧的图可能是按错误页归属裁的，不能继续留着；失败就回退原书整页
                crops.delete_crop(cid)
            print(f"[{n}/{len(ids)}] {cid} {card['number']} FAILED: {result.get('reason')}")
    print(
        f"done: ok={ok} fail={fail} skipped={skipped} total={len(ids)} "
        f"elapsed={time.time() - t0:.1f}s  cache={crops.CROP_DIR}"
    )
    if failures:
        print("failures:")
        for cid, reason in failures[:40]:
            print(f"  {cid}: {reason}")


if __name__ == "__main__":
    main()
