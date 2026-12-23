"""把 Windows 本地版中尚未映射到 8100 的历史本机账号同步到账号服务。

用途
----
早期本地版可能在本机 `users` 表中留下未绑定 8100 的账号。它只拿到本地
数据归属，换电脑/换手机无法登录。本工具把这些账号的密码摘要（不读取明文）
镜像到 8100，并在成功建立关联后写入本机 `platform_accounts` 映射，保留本地
学习数据和 API Key。

安全
----
- 默认只预览，不写入；必须显式传入 `--apply`。
- 令牌只从环境变量 `GAOSHU_ANDROID_SYNC_TOKEN` 或 `--token-file` 读取，
  不从命令行参数接收，也不会打印。
- 输出只包含计数，不包含用户名、密码摘要、令牌或数据库路径以外的账号内容。
- `--apply` 会见到的每个可迁移账号先制作 SQLite 备份。
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from pathlib import Path

import httpx

DEFAULT_PLATFORM_URL = "https://viberteach.com/account-api"
DEFAULT_DB = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "GaoshuAI" / "data" / "app.db"


def _default_backup_dir() -> Path:
    if Path("D:/").exists():
        return Path("D:/dsh/tmp/account-sync-backups")
    return Path.home() / "gaoshu-account-sync-backups"


def _read_token(token_file: str | None) -> str:
    if token_file:
        token = Path(token_file).read_text(encoding="utf-8").strip()
    else:
        token = (os.environ.get("GAOSHU_ANDROID_SYNC_TOKEN") or "").strip()
    if not token:
        raise SystemExit("缺少同步令牌：请设置 GAOSHU_ANDROID_SYNC_TOKEN 或传入 --token-file")
    return token


def _candidates(db_path: Path) -> list[sqlite3.Row]:
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            "SELECT u.id, u.username, u.password_hash, u.email, u.recovery_question, "
            "u.recovery_answer_hash, u.created_at "
            "FROM users u LEFT JOIN platform_accounts p ON p.local_user_id = u.id "
            "WHERE p.local_user_id IS NULL AND u.is_admin = 0 "
            "AND u.username <> 'local' AND u.password_hash LIKE 'pbkdf2$%' ORDER BY u.id"
        ).fetchall()


def _backup(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"local-app-before-sync-{time.strftime('%Y%m%d-%H%M%S')}.db"
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target


def _link_mapping(db_path: Path, platform_user_id: str, local_user_id: int, username: str, created_at: str) -> bool:
    with sqlite3.connect(str(db_path)) as conn:
        try:
            conn.execute(
                "INSERT INTO platform_accounts (platform_user_id, local_user_id, username, created_at) "
                "VALUES (?, ?, ?, ?)",
                (platform_user_id, local_user_id, username, created_at),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            conn.rollback()
            return False


def sync(db_path: Path, base_url: str, token: str, *, apply: bool, backup_dir: Path | None) -> dict:
    candidates = _candidates(db_path)
    result = {"candidates": len(candidates), "created": 0, "linked": 0, "exists": 0, "failed": 0}
    if not candidates:
        return result
    if apply:
        _backup(db_path, backup_dir or _default_backup_dir())
    headers = {
        "X-Gaoshu-Android-Token": token,
        "User-Agent": "GaoshuAI-Windows-Account-Sync/1.1.5",
    }
    url = base_url.rstrip("/") + "/api/android/accounts"
    with httpx.Client(timeout=20) as client:
        for row in candidates:
            payload = {
                "username": row["username"],
                "password_hash": row["password_hash"],
                "email": row["email"],
                "recovery_question": row["recovery_question"],
                "recovery_answer_hash": row["recovery_answer_hash"],
                "created_at": row["created_at"],
            }
            if not apply:
                continue
            try:
                resp = client.post(url, json=payload, headers=headers)
            except httpx.HTTPError:
                result["failed"] += 1
                continue
            if resp.status_code == 200:
                data = resp.json()
                user_id = str(((data.get("user") or {}) if isinstance(data, dict) else {}).get("id") or "")
                if not user_id:
                    result["failed"] += 1
                    continue
                result["created"] += 1
                if _link_mapping(db_path, user_id, int(row["id"]), row["username"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())):
                    result["linked"] += 1
            elif resp.status_code == 409:
                result["exists"] += 1
            else:
                result["failed"] += 1
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="同步 Windows 历史本机账号到 8100")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Windows 本地 app.db 路径")
    parser.add_argument("--platform-url", default=os.environ.get("GAOSHU_PLATFORM_URL") or DEFAULT_PLATFORM_URL)
    parser.add_argument("--token-file", help="从文件读取 Android 同步令牌（优先于环境变量）")
    parser.add_argument("--backup-dir", default=str(_default_backup_dir()))
    parser.add_argument("--apply", action="store_true", help="确认写入 8100 并更新本机关联")
    args = parser.parse_args()
    db_path = Path(args.db)
    if not db_path.exists():
        raise SystemExit("本地数据库不存在")
    token = _read_token(args.token_file)
    result = sync(db_path, args.platform_url, token, apply=args.apply, backup_dir=Path(args.backup_dir))
    if not args.apply:
        print(f"预览：发现 {result['candidates']} 个可迁移的历史本机账号；未写入。加 --apply 执行。")
        return 0
    print(
        "完成：发现 {candidates} 个，云端新建 {created} 个，本机关联 {linked} 个，"
        "云端已存在跳过 {exists} 个，失败 {failed} 个。".format(**result)
    )
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
