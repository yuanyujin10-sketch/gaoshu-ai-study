"""错题集：题目快照、文件夹分类和任意节点关系图。"""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from . import bank, config, crops, custom_bank, tagging
from .db import connect
from .utils import now_iso

MISTAKE_DIR = config.DATA_DIR / "mistakes"
NODE_TYPES = {"item", "folder"}
KIND_LABELS = {"bank": "题库", "custom": "自定义题卡"}


class MistakeError(RuntimeError):
    pass


def _image_dir(user_id: int) -> Path:
    path = MISTAKE_DIR / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _snapshot_path(user_id: int, image_path: str) -> Path | None:
    if not image_path:
        return None
    candidate = (MISTAKE_DIR / image_path).resolve()
    try:
        candidate.relative_to(MISTAKE_DIR.resolve())
    except ValueError:
        return None
    return candidate


def _delete_snapshot(image_path: str) -> None:
    if not image_path:
        return
    path = (MISTAKE_DIR / image_path).resolve()
    try:
        path.relative_to(MISTAKE_DIR.resolve())
    except ValueError:
        return
    try:
        path.unlink()
    except OSError:
        pass


def _copy_snapshot(user_id: int, source: Path) -> str:
    if not source or not source.is_file():
        return ""
    target = _image_dir(user_id) / (uuid.uuid4().hex + source.suffix.lower())
    shutil.copyfile(source, target)
    return target.relative_to(MISTAKE_DIR).as_posix()


def _find_folder(user_id: int, folder_id: int | None) -> dict | None:
    if folder_id is None:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM mistake_folders WHERE id = ? AND user_id = ?",
            (folder_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def _source_image(user_id: int, card: dict) -> Path | None:
    card_id = str(card.get("id") or "")
    if not card_id:
        return None
    if card.get("custom"):
        path = custom_bank.image_path(user_id, card_id + ".png")
        return path if path.is_file() else None
    if card.get("incomplete") and crops.ensure_crop(card):
        path = crops.crop_url_path(card_id)
        if path.is_file():
            return path
    return None


def _card_snapshot(user_id: int, kind: str, ref_id: str, need_image: bool = True) -> tuple[dict, dict]:
    if kind == "custom":
        card = custom_bank.get_card(user_id, ref_id)
    elif kind == "bank":
        card = bank.card_detail(ref_id)
    else:
        raise MistakeError("不支持的错题来源")
    if not card:
        raise MistakeError("题卡不存在或已被删除")
    stem = (card.get("stem") or card.get("text") or "").strip()
    solution = (card.get("solution") or "").strip()
    if kind == "custom":
        title = (stem.splitlines()[0][:80] if stem else "自定义题目")
    else:
        number = str(card.get("number") or "").strip()
        section = str(card.get("section_title") or "").strip()
        title = " · ".join(x for x in (number, section) if x) or "题库题目"
    image = _source_image(user_id, card)
    image_path = _copy_snapshot(user_id, image) if (image and need_image) else ""
    return (
        {"title": title, "question_text": stem, "answer_text": solution, "image_path": image_path},
        card,
    )


def _item_dict(row) -> dict:
    data = dict(row)
    data["has_image"] = bool(data.get("image_path"))
    data["kind_label"] = KIND_LABELS.get(data.get("kind") or "", data.get("kind") or "")
    return data


def add_item(user_id: int, kind: str, ref_id: str, folder_id: int | None = None) -> dict:
    if kind not in KIND_LABELS:
        raise MistakeError("不支持的错题来源")
    folder = _find_folder(user_id, folder_id)
    if folder_id is not None and folder is None:
        raise MistakeError("文件夹不存在")
    ref_id = str(ref_id or "").strip()
    if not ref_id:
        raise MistakeError("题卡编号为空")
    with connect() as conn:
        existing = conn.execute(
            "SELECT * FROM mistake_items WHERE user_id = ? AND kind = ? AND ref_id = ?",
            (user_id, kind, ref_id),
        ).fetchone()
    snapshot, _card = _card_snapshot(user_id, kind, ref_id, need_image=not existing or not existing["image_path"])
    now = now_iso()
    if existing:
        image_path = existing["image_path"] or snapshot["image_path"]
        with connect() as conn:
            conn.execute(
                "UPDATE mistake_items SET folder_id = ?, title = ?, question_text = ?, answer_text = ?, "
                "image_path = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                (
                    folder_id,
                    snapshot["title"] or existing["title"],
                    snapshot["question_text"] or existing["question_text"],
                    snapshot["answer_text"] or existing["answer_text"],
                    image_path,
                    now,
                    existing["id"],
                    user_id,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM mistake_items WHERE id = ? AND user_id = ?",
                (existing["id"], user_id),
            ).fetchone()
        return {**_item_dict(row), "created": False}
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO mistake_items "
            "(user_id, folder_id, kind, ref_id, title, question_text, answer_text, image_path, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                folder_id,
                kind,
                ref_id,
                snapshot["title"],
                snapshot["question_text"],
                snapshot["answer_text"],
                snapshot["image_path"],
                now,
                now,
            ),
        )
        conn.commit()
        item_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM mistake_items WHERE id = ? AND user_id = ?", (item_id, user_id)).fetchone()
    return {**_item_dict(row), "created": True}


def _folder_rows(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM mistake_folders WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()]
    return rows


def _folder_paths(rows: list[dict]) -> list[dict]:
    by_id = {int(row["id"]): row for row in rows if row.get("id") is not None}
    result: list[dict] = []
    for row in rows:
        names: list[str] = []
        current = row
        seen: set[int] = set()
        while current:
            cid = int(current["id"])
            if cid in seen:
                break
            seen.add(cid)
            names.append(str(current.get("name") or "未命名"))
            parent = current.get("parent_id")
            current = by_id.get(int(parent)) if parent is not None else None
        item = dict(row)
        item["path"] = " / ".join(reversed(names))
        result.append(item)
    result.sort(key=lambda x: x["path"])
    return result


def list_folders(user_id: int) -> list[dict]:
    rows = _folder_rows(user_id)
    counts: dict[int, int] = {}
    root_count = 0
    with connect() as conn:
        for row in conn.execute(
            "SELECT folder_id, COUNT(*) AS n FROM mistake_items WHERE user_id = ? GROUP BY folder_id",
            (user_id,),
        ).fetchall():
            if row["folder_id"] is None:
                root_count += int(row["n"])
            else:
                counts[int(row["folder_id"])] = int(row["n"])
    result = []
    for row in _folder_paths(rows):
        data = dict(row)
        data["item_count"] = counts.get(int(row["id"]), 0)
        result.append(data)
    return result


def create_folder(user_id: int, name: str, parent_id: int | None = None) -> dict:
    name = (name or "").strip()[:60]
    if not name:
        raise MistakeError("文件夹名称不能为空")
    if parent_id is not None and _find_folder(user_id, parent_id) is None:
        raise MistakeError("上级文件夹不存在")
    now = now_iso()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO mistake_folders (user_id, parent_id, name, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, parent_id, name, now, now),
        )
        conn.commit()
        folder_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM mistake_folders WHERE id = ? AND user_id = ?", (folder_id, user_id)).fetchone()
    data = dict(row)
    data["path"] = data["name"]
    data["item_count"] = 0
    return data


def rename_folder(user_id: int, folder_id: int, name: str) -> dict:
    name = (name or "").strip()[:60]
    if not name:
        raise MistakeError("文件夹名称不能为空")
    if _find_folder(user_id, folder_id) is None:
        raise MistakeError("文件夹不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE mistake_folders SET name = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (name, now_iso(), folder_id, user_id),
        )
        conn.commit()
    return {"id": folder_id, "name": name}


def delete_folder(user_id: int, folder_id: int) -> None:
    folder = _find_folder(user_id, folder_id)
    if not folder:
        raise MistakeError("文件夹不存在")
    parent = folder.get("parent_id")
    with connect() as conn:
        conn.execute(
            "UPDATE mistake_folders SET parent_id = ?, updated_at = ? WHERE user_id = ? AND parent_id = ?",
            (parent, now_iso(), user_id, folder_id),
        )
        conn.execute(
            "UPDATE mistake_items SET folder_id = ?, updated_at = ? WHERE user_id = ? AND folder_id = ?",
            (parent, now_iso(), user_id, folder_id),
        )
        conn.execute(
            "DELETE FROM mistake_relations WHERE user_id = ? AND "
            "((source_type = 'folder' AND source_id = ?) OR (target_type = 'folder' AND target_id = ?))",
            (user_id, folder_id, folder_id),
        )
        conn.execute("DELETE FROM mistake_folders WHERE id = ? AND user_id = ?", (folder_id, user_id))
        conn.commit()


def _folder_path_map(user_id: int) -> dict[int, str]:
    result: dict[int, str] = {0: "未分类"}
    try:
        for folder in list_folders(user_id):
            result[int(folder["id"])] = str(folder.get("path") or folder.get("name") or "未分类")
    except Exception:  # noqa: BLE001
        pass
    return result


def _pool_card_from_item(user_id: int, item: dict, folder_paths: dict[int, str]) -> dict:
    folder_id = item.get("folder_id")
    try:
        folder_key = 0 if folder_id is None else int(folder_id)
    except (TypeError, ValueError):
        folder_key = 0
    folder_path = folder_paths.get(folder_key) or "未分类"
    kind = str(item.get("kind") or "")
    ref_id = str(item.get("ref_id") or "")
    original = None
    if kind == "custom":
        original = custom_bank.get_card(user_id, ref_id)
    elif kind == "bank":
        original = bank.card_detail(ref_id)
    has_image = bool(item.get("image_path"))
    title = str(item.get("title") or "").strip()
    question_text = str(item.get("question_text") or "").strip()
    if not title:
        title = (question_text.splitlines() or ["错题"])[0][:80]
    tags = []
    if original:
        if isinstance(original.get("tags"), list):
            tags = original.get("tags") or []
        elif kind == "bank":
            try:
                tags = tagging.tags_for_card(original)
            except Exception:  # noqa: BLE001
                tags = []
    source_name = "错题本 · " + folder_path
    return {
        "id": f"mi-{item['id']}",
        "source": "自定义",
        "source_name": source_name,
        "custom": True,
        "type": "mistake",
        "number": "错题" + str(item.get("id")),
        "coord": source_name + " · " + title,
        "coord_long": source_name + " · " + title,
        "chapter_id": (original or {}).get("chapter_id") or "",
        "section_id": (original or {}).get("section_id") or "",
        "chapter_title": (original or {}).get("chapter_title") or "",
        "section_title": (original or {}).get("section_title") or "",
        "book_page": None,
        "pdf_page": None,
        "incomplete": has_image,
        "text_ok": not has_image,
        "stem": question_text,
        "solution": str(item.get("answer_text") or ""),
        "combined": False,
        "source_id": None,
        "page_y0": None,
        "page_y1": None,
        "source_pages": 0,
        "has_original": False,
        "has_image": has_image,
        "tags": tags,
        "created_at": item.get("created_at"),
        "mistake": True,
        "reference_kind": kind,
        "reference_id": ref_id,
        "folder_id": folder_id,
    }


def list_cards_for_pool(user_id: int, folder_ids: list[int] | None = None) -> list[dict]:
    folder_paths = _folder_path_map(user_id)
    items = list_items(user_id, "")
    if folder_ids is not None:
        wanted = {int(x) for x in folder_ids}
        items = [
            item for item in items
            if (item.get("folder_id") is None and 0 in wanted)
            or (item.get("folder_id") is not None and int(item.get("folder_id")) in wanted)
        ]
    return [_pool_card_from_item(user_id, item, folder_paths) for item in items]


def get_pool_card(user_id: int, item_id: int) -> dict | None:
    item = get_item(user_id, item_id)
    if not item:
        return None
    return _pool_card_from_item(user_id, item, _folder_path_map(user_id))


def list_items(user_id: int, folder_id: str = "") -> list[dict]:
    folder_id = str(folder_id or "").strip()
    with connect() as conn:
        if folder_id == "":
            rows = conn.execute(
                "SELECT * FROM mistake_items WHERE user_id = ? ORDER BY updated_at DESC, id DESC",
                (user_id,),
            ).fetchall()
        elif folder_id == "0":
            rows = conn.execute(
                "SELECT * FROM mistake_items WHERE user_id = ? AND folder_id IS NULL "
                "ORDER BY updated_at DESC, id DESC",
                (user_id,),
            ).fetchall()
        else:
            try:
                fid = int(folder_id)
            except ValueError as exc:
                raise MistakeError("文件夹参数不正确") from exc
            rows = conn.execute(
                "SELECT * FROM mistake_items WHERE user_id = ? AND folder_id = ? "
                "ORDER BY updated_at DESC, id DESC",
                (user_id, fid),
            ).fetchall()
    return [_item_dict(r) for r in rows]


def get_item(user_id: int, item_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM mistake_items WHERE id = ? AND user_id = ?", (item_id, user_id)
        ).fetchone()
    return _item_dict(row) if row else None


def item_image_path(user_id: int, item_id: int) -> Path | None:
    item = get_item(user_id, item_id)
    if not item:
        return None
    return _snapshot_path(user_id, str(item.get("image_path") or ""))


def move_item(user_id: int, item_id: int, folder_id: int | None) -> dict:
    if folder_id is not None and _find_folder(user_id, folder_id) is None:
        raise MistakeError("文件夹不存在")
    item = get_item(user_id, item_id)
    if not item:
        raise MistakeError("错题不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE mistake_items SET folder_id = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (folder_id, now_iso(), item_id, user_id),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM mistake_items WHERE id = ? AND user_id = ?", (item_id, user_id)).fetchone()
    return _item_dict(row)


def delete_item(user_id: int, item_id: int) -> None:
    item = get_item(user_id, item_id)
    if not item:
        raise MistakeError("错题不存在")
    with connect() as conn:
        conn.execute(
            "DELETE FROM mistake_relations WHERE user_id = ? AND "
            "((source_type = 'item' AND source_id = ?) OR (target_type = 'item' AND target_id = ?))",
            (user_id, item_id, item_id),
        )
        conn.execute("DELETE FROM mistake_items WHERE id = ? AND user_id = ?", (item_id, user_id))
        conn.commit()
    _delete_snapshot(str(item.get("image_path") or ""))


def _node_exists(user_id: int, node_type: str, node_id: int) -> bool:
    if node_type == "folder":
        return _find_folder(user_id, node_id) is not None
    if node_type == "item":
        return get_item(user_id, node_id) is not None
    return False


def _relation_dict(row) -> dict:
    return dict(row)


def list_relations(user_id: int) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM mistake_relations WHERE user_id = ? ORDER BY id DESC", (user_id,)
        ).fetchall()
    return [_relation_dict(r) for r in rows]


def create_relation(
    user_id: int,
    source_type: str,
    source_id: int,
    target_type: str,
    target_id: int,
    label: str = "",
) -> dict:
    if source_type not in NODE_TYPES or target_type not in NODE_TYPES:
        raise MistakeError("关系节点类型不正确")
    if source_type == target_type and int(source_id) == int(target_id):
        raise MistakeError("不能把节点连到自身")
    if not _node_exists(user_id, source_type, int(source_id)) or not _node_exists(user_id, target_type, int(target_id)):
        raise MistakeError("关系节点不存在")
    label = (label or "").strip()[:60]
    now = now_iso()
    with connect() as conn:
        existing = conn.execute(
            "SELECT * FROM mistake_relations WHERE user_id = ? AND source_type = ? AND source_id = ? "
            "AND target_type = ? AND target_id = ? AND COALESCE(label, '') = ?",
            (user_id, source_type, int(source_id), target_type, int(target_id), label),
        ).fetchone()
        if existing:
            return _relation_dict(existing)
        cur = conn.execute(
            "INSERT INTO mistake_relations "
            "(user_id, source_type, source_id, target_type, target_id, label, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, source_type, int(source_id), target_type, int(target_id), label, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM mistake_relations WHERE id = ?", (int(cur.lastrowid),)).fetchone()
    return _relation_dict(row)


def delete_relation(user_id: int, relation_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM mistake_relations WHERE id = ? AND user_id = ?", (relation_id, user_id))
        conn.commit()


def graph(user_id: int) -> dict:
    folders = list_folders(user_id)
    items = list_items(user_id, "")
    nodes = []
    for folder in folders:
        nodes.append({
            "id": f"folder:{folder['id']}",
            "type": "folder",
            "node_id": int(folder["id"]),
            "label": folder["name"],
            "subtitle": f"{folder['item_count']} 道题",
        })
    for item in items:
        nodes.append({
            "id": f"item:{item['id']}",
            "type": "item",
            "node_id": int(item["id"]),
            "label": item.get("title") or "错题",
            "subtitle": item.get("kind_label") or "",
        })
    node_ids = {n["id"] for n in nodes}
    edges = []
    for rel in list_relations(user_id):
        source = f"{rel['source_type']}:{rel['source_id']}"
        target = f"{rel['target_type']}:{rel['target_id']}"
        if source in node_ids and target in node_ids:
            edges.append({
                "id": int(rel["id"]),
                "source": source,
                "target": target,
                "label": rel.get("label") or "",
            })
    return {"nodes": nodes, "edges": edges, "total_items": len(items), "total_folders": len(folders)}


def stats(user_id: int) -> dict:
    with connect() as conn:
        item_count = int(conn.execute(
            "SELECT COUNT(*) AS n FROM mistake_items WHERE user_id = ?", (user_id,)
        ).fetchone()["n"])
        folder_count = int(conn.execute(
            "SELECT COUNT(*) AS n FROM mistake_folders WHERE user_id = ?", (user_id,)
        ).fetchone()["n"])
        relation_count = int(conn.execute(
            "SELECT COUNT(*) AS n FROM mistake_relations WHERE user_id = ?", (user_id,)
        ).fetchone()["n"])
        root_items = int(conn.execute(
            "SELECT COUNT(*) AS n FROM mistake_items WHERE user_id = ? AND folder_id IS NULL",
            (user_id,),
        ).fetchone()["n"])
    return {
        "items": item_count,
        "folders": folder_count,
        "relations": relation_count,
        "root_items": root_items,
    }


def folder_exists(user_id: int, folder_id: int | None) -> bool:
    return folder_id is None or _find_folder(user_id, folder_id) is not None
