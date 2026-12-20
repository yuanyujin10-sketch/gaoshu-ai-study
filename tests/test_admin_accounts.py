"""管理员本机 CLI 与旧库审核。所有用例均使用独立临时库，绝不迁移运行中的业务库。"""
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from threading import Barrier
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from app import admin_accounts as accounts
from app import config, db, manage
from app.deps import current_user
from app.routers import auth
from app.security import hash_password, sha256_hex, verify_password
from app.utils import now, parse_iso

PASSWORD = "Demo_TestPass123"
NEW_PASSWORD = "Demo_Changed456"
EXPIRY = "2035-01-01T00:00:00+00:00"


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("GAOSHU_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "PRICING_PATH", tmp_path / "pricing.json")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(db, "DB_PATH", config.DB_PATH)


def _legacy(*roles):
    """按旧版结构插入 (is_admin, plan)，不经过新版 init_db。"""
    with closing(db.connect()) as conn, conn:
        conn.executescript(db.SCHEMA)
        old_hash = hash_password(PASSWORD)
        for i, (role, plan) in enumerate(roles, start=1):
            conn.execute(
                "INSERT INTO users(username,password_hash,is_admin,plan,plan_expires_at,referral_code,created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (f"old{i}", old_hash, role, plan, EXPIRY, f"CODE{i}", "2025-01-01"),
            )
            _session(conn, i)


def _session(conn, user_id):
    conn.execute(
        "INSERT INTO sessions(token_hash,user_id,device_id,created_at,expires_at) VALUES (?,?,?,?,?)",
        (sha256_hex(f"session{user_id}"), user_id, "device", "2025-01-01", EXPIRY),
    )


def _snapshot(path=None):
    with closing(sqlite3.connect(path or db.DB_PATH)) as conn:
        return (
            conn.execute("PRAGMA user_version").fetchone()[0],
            conn.execute("SELECT id,is_admin,plan,plan_expires_at,password_hash FROM users ORDER BY id").fetchall(),
            conn.execute("SELECT revoked FROM sessions ORDER BY user_id").fetchall(),
        )


def _files(root):
    """只比对临时数据目录里的文件，忽略测试夹具自己的临时子目录。"""
    return {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}


def _passwords(monkeypatch, *values):
    prompt = Mock(side_effect=values)
    monkeypatch.setattr(manage.getpass, "getpass", prompt)
    return prompt


def _preview(capsys, *options):
    capsys.readouterr()
    assert manage.main(["admin-migrate", *options]) == 0
    text = capsys.readouterr().out
    assert "重新设定密码" in text and "pbkdf2" not in text
    return re.search(r"--apply --confirm ([0-9a-f]{16})", text)[1]


def test_new_and_clean_databases_do_not_require_migration():
    assert manage.main(["admin-migrate"]) == 0
    assert manage.main(["admin-list"]) == 0
    assert not db.DB_PATH.exists()
    _legacy((0, "test"))
    before = _snapshot()
    assert manage.main(["admin-list"]) == 0
    assert _snapshot() == before
    assert manage.main(["init-db"]) == 0
    assert _snapshot() == (db.ADMIN_VERSION, *before[1:])
    with closing(db.connect()) as conn:
        conn.execute("PRAGMA user_version = 42")
    with pytest.raises(RuntimeError, match="版本不兼容"):
        db.init_db()
    assert _snapshot()[0] == 42


@pytest.mark.parametrize("role,plan", [(1, "term"), (0, "admin"), (1, "admin")])
def test_legacy_traces_stop_startup_and_bypass_commands(role, plan):
    _legacy((role, plan))
    before = _snapshot()
    with pytest.raises(RuntimeError, match="admin-migrate"):
        db.init_db()
    with pytest.raises(RuntimeError, match="admin-migrate"):
        accounts.create_admin("new_admin", NEW_PASSWORD)
    assert manage.main(["list-users"]) == 1
    assert manage.main(["admin-list"]) == 1
    if role:
        with pytest.raises(HTTPException) as exc:
            current_user("Bearer session1")
        assert exc.value.status_code == 401
        with pytest.raises(HTTPException) as exc:
            auth.login(auth.LoginIn(username="old1", password=PASSWORD, device_id="device", force=True))
        assert exc.value.status_code == 401
    assert _snapshot() == before


def test_cli_separates_administrators_and_users(monkeypatch, capsys):
    _legacy((0, "test"))
    with pytest.raises(SystemExit):
        manage.main(["promote", "old1"])
    for command in ("admin-create", "admin-reset", "reset-password"):
        with pytest.raises(SystemExit):
            manage.main([command, "testadmin", PASSWORD])
        assert PASSWORD not in capsys.readouterr().err
    for pair in (("short", "short"), (PASSWORD, NEW_PASSWORD), ("a" * 20, "a" * 20)):
        _passwords(monkeypatch, *pair)
        assert manage.main(["admin-create", "testadmin"]) == 1
    _passwords(monkeypatch, PASSWORD, PASSWORD)
    assert manage.main(["admin-create", "old1"]) == 1
    prompt = _passwords(monkeypatch, PASSWORD, PASSWORD)
    assert manage.main(["admin-create", "testadmin"]) == 0
    assert prompt.call_count == 2
    with closing(db.connect()) as conn, conn:
        _session(conn, 2)
    before = _snapshot()
    assert before[1][1][1:4] == (1, "admin", None)
    assert PASSWORD not in capsys.readouterr().out
    assert manage.main(["list-users"]) == 0
    listing = capsys.readouterr().out
    assert "old1" in listing and "testadmin" not in listing
    assert manage.main(["admin-list"]) == 0
    listing = capsys.readouterr().out
    assert "testadmin" in listing and "old1" not in listing and "1/2" in listing
    assert manage.main(["grant", "testadmin", "--days", "7", "--discount", "5"]) == 1
    for command, name in (("reset-password", "testadmin"), ("admin-reset", "old1")):
        _passwords(monkeypatch, NEW_PASSWORD, NEW_PASSWORD)
        assert manage.main([command, name]) == 1
    assert manage.main(["admin-revoke", "testadmin"]) == 1
    assert _snapshot() == before
    _passwords(monkeypatch, NEW_PASSWORD, NEW_PASSWORD)
    assert manage.main(["admin-reset", "testadmin"]) == 0
    _, users, sessions = _snapshot()
    assert verify_password(NEW_PASSWORD, users[1][-1]) and sessions == [(0,), (1,)]
    assert manage.main(["admin-revoke", "testadmin", "--fallback", "test"]) == 0
    assert _snapshot()[1][1][1:4] == (0, "test", None)
    _passwords(monkeypatch, "normal2", "normal2")
    assert manage.main(["reset-password", "old1"]) == 0
    assert _snapshot()[2] == [(1,), (1,)]


def test_disabled_legacy_paid_cli_commands_prompt_and_never_write(tmp_path, capsys):
    """旧收费命令 code / grant 仅保留兼容提示：返回 1、提示已停用、不建库、不写库。"""
    commands = (
        ["code"],
        ["code", "--kind", "discount", "--value", "10", "--uses", "3", "--note", "旧命令"],
        ["grant", "old1", "--days", "7", "--discount", "5"],
    )
    for argv in commands:
        assert manage.main(argv) == 1
        assert "已停用" in capsys.readouterr().out
    assert _files(tmp_path) == {}

    _legacy((0, "trial"), (1, "admin"))
    before = _snapshot()
    files_before = _files(tmp_path)
    for argv in commands:
        assert manage.main(argv) == 1
        assert "已停用" in capsys.readouterr().out
    assert _snapshot() == before
    assert _files(tmp_path) == files_before
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM redeem_codes").fetchone()[0] == 0


def test_concurrent_admin_creation_never_exceeds_two():
    start = Barrier(5)

    def create(i):
        start.wait(timeout=10)
        try:
            return accounts.create_admin(f"admin{i}", PASSWORD)
        except ValueError as exc:
            assert "名额已满" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=5) as pool:
        created = list(pool.map(create, range(5)))
    assert sorted(i for i in created if i) == [1, 2]
    assert len(accounts.list_admins()) == 2
    accounts.revoke_admin(accounts.list_admins()[0]["username"], "trial")
    assert accounts.create_admin("replacement", PASSWORD) == 3


def test_preview_requires_valid_legacy_ids_fallback_and_explicit_confirmation(tmp_path, capsys):
    _legacy((1, "admin"), (1, "month"), (1, "forever"), (0, "admin"), (0, "test"))
    before = _snapshot()
    assert manage.main(["admin-migrate"]) == 0
    text = capsys.readouterr().out
    assert "old1" in text and "old4" in text and "old5" not in text
    assert "--fallback" in text and "--confirm" not in text
    for ids in ((1, 1), (1, 2, 3), (4,), (5,), (999,)):
        flags = [arg for i in ids for arg in ("--keep-id", str(i))]
        assert manage.main(["admin-migrate", *flags]) == 1
    code = _preview(capsys, "--fallback", "trial")
    assert manage.main(["admin-migrate", "--apply"]) == 1
    assert manage.main(["admin-migrate", "--fallback", "trial", "--apply"]) == 1
    assert manage.main(["admin-migrate", "--fallback", "test", "--apply", "--confirm", code]) == 1
    assert manage.main(["admin-migrate", "--fallback", "trial", "--confirm", code]) == 1
    assert _snapshot() == before
    assert not config.PRICING_PATH.exists()
    assert not list(tmp_path.glob("app-before-admin-*.db"))


def test_migration_keeps_approved_admin_and_backs_up_committed_wal(tmp_path, monkeypatch, capsys):
    _legacy((1, "admin"), (1, "term"), (1, "forever"), (0, "admin"), (0, "test"))
    config.save_pricing({"growth": {"trial_days": 8}})
    with closing(db.connect()) as writer:
        writer.execute("PRAGMA wal_autocheckpoint = 0")
        writer.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        writer.execute("UPDATE users SET plan = 'custom' WHERE id = 2")
        writer.commit()
        assert (tmp_path / "app.db-wal").stat().st_size > 0
        before = _snapshot()
        options = ["--keep-id", "2", "--fallback", "trial"]
        code = _preview(capsys, *options)
        prompt = _passwords(monkeypatch, NEW_PASSWORD, NEW_PASSWORD)
        cmd = ["admin-migrate", *options, "--apply", "--confirm", code]
        assert manage.main(cmd) == 0
        assert prompt.call_count == 2
        assert manage.main(cmd) == 1
    backup, = tmp_path.glob("app-before-admin-*.db")
    assert _snapshot(backup) == before
    db.init_db()
    version, users, sessions = _snapshot()
    assert version == db.ADMIN_VERSION and sessions == [(1,), (1,), (1,), (1,), (0,)]
    for i in (0, 3):
        assert users[i][1:3] == (0, "trial")
        assert abs(parse_iso(users[i][3]) - now() - timedelta(days=8)) < timedelta(seconds=10)
    assert users[1][1:4] == (1, "custom", EXPIRY)
    assert verify_password(NEW_PASSWORD, users[1][-1]) and not verify_password(PASSWORD, users[1][-1])
    assert users[2][1:4] == (0, "forever", EXPIRY)
    assert users[4] == before[1][4]
    assert manage.main(["admin-revoke", "old2", "--fallback", "test"]) == 0
    assert _snapshot()[1][1][1:4] == (0, "custom", EXPIRY)


def test_migration_cancel_or_stale_preview_is_atomic(tmp_path, monkeypatch, capsys):
    _legacy((1, "admin"), (1, "test"))
    before = _snapshot()
    options = ["--keep-id", "1", "--keep-id", "2"]
    cmd = ["admin-migrate", *options, "--apply", "--confirm", _preview(capsys, *options)]
    for values in ((PASSWORD, PASSWORD), ("short", "short"), (NEW_PASSWORD, NEW_PASSWORD, EOFError()),
                   (NEW_PASSWORD, NEW_PASSWORD, NEW_PASSWORD, "mismatch"), (KeyboardInterrupt(),)):
        _passwords(monkeypatch, *values)
        assert manage.main(cmd) == 1
        assert _snapshot() == before
    with closing(db.connect()) as conn, conn:
        conn.execute("UPDATE users SET plan='month' WHERE id = 2")
    assert manage.main(cmd) == 1
    assert _snapshot()[0] == 0
    assert not list(tmp_path.glob("app-before-admin-*.db"))


def test_backup_failure_and_mid_write_error_roll_back(tmp_path, monkeypatch, capsys):
    _legacy((1, "admin"), (1, "month"))
    options = ["--fallback", "test"]
    cmd = ["admin-migrate", *options, "--apply", "--confirm", _preview(capsys, *options)]
    before = _snapshot()
    with monkeypatch.context() as patch:
        patch.setattr(accounts.tempfile, "mkstemp", Mock(side_effect=PermissionError("backup unavailable")))
        assert manage.main(cmd) == 1
    assert not list(tmp_path.glob("app-before-admin-*.db"))
    assert _snapshot() == before
    with closing(db.connect()) as conn:
        conn.execute("CREATE TRIGGER fail_write BEFORE UPDATE ON users WHEN OLD.id=2 "
                     "BEGIN SELECT RAISE(ABORT, 'simulated write failure'); END")
    assert manage.main(cmd) == 1
    assert _snapshot() == before
    backup, = tmp_path.glob("app-before-admin-*.db")
    assert _snapshot(backup) == before


def test_only_one_concurrent_migration_can_commit(tmp_path):
    _legacy((1, "admin"), (0, "trial"))
    plan = accounts.preview_migration([], "test")
    start = Barrier(2)

    def migrate(_):
        start.wait(timeout=10)
        try:
            return accounts.apply_migration(plan, plan.confirmation, lambda _: pytest.fail("不应要求密码"))
        except ValueError as exc:
            assert "重新预览" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(migrate, range(2)))
    assert results.count(None) == 1
    assert len(list(tmp_path.glob("app-before-admin-*.db"))) == 1
    assert not accounts.list_admins()
    assert _snapshot()[1][0][1:4] == (0, "test", None)


def test_reset_racing_with_login_and_revoke_invalidate_sessions(monkeypatch):
    accounts.create_admin("operator", PASSWORD)
    login = auth.LoginIn(username="operator", password=PASSWORD, device_id="new_device")

    def verify_then_reset(plain, stored):
        matches = verify_password(plain, stored)
        accounts.reset_password("operator", NEW_PASSWORD, admin=True)
        return matches

    with monkeypatch.context() as patch:
        patch.setattr(auth, "verify_password", verify_then_reset)
        with pytest.raises(HTTPException) as exc:
            auth.login(login)
        assert exc.value.status_code == 401
    assert not _snapshot()[2]
    login.password = NEW_PASSWORD
    token = auth.login(login)["token"]
    assert current_user(f"Bearer {token}")["is_admin"] == 1
    config.save_pricing({"growth": {"trial_days": 7}})
    assert manage.main(["admin-revoke", "operator", "--fallback", "trial"]) == 0
    _, users, sessions = _snapshot()
    assert users[0][1:3] == (0, "trial") and sessions == [(1,)]
    assert abs(parse_iso(users[0][3]) - now() - timedelta(days=7)) < timedelta(seconds=10)
    with pytest.raises(HTTPException) as exc:
        current_user(f"Bearer {token}")
    assert exc.value.status_code == 401


def test_keep_two_admins_resets_each_independent_password(monkeypatch, capsys):
    _legacy((1, "admin"), (1, "month"), (1, "forever"))
    options = ["--keep-id", "2", "--keep-id", "1"]
    code = _preview(capsys, *options)
    second = "Demo_Second765"
    prompt = _passwords(monkeypatch, NEW_PASSWORD, NEW_PASSWORD, second, second)
    assert manage.main(["admin-migrate", *options, "--apply", "--confirm", code]) == 0
    assert prompt.call_count == 4
    text = capsys.readouterr().out
    assert NEW_PASSWORD not in text and second not in text
    _, users, sessions = _snapshot()
    assert [r[1] for r in users] == [1, 1, 0]
    assert [r[2] for r in users] == ["admin", "month", "forever"]
    assert verify_password(NEW_PASSWORD, users[0][-1])
    assert verify_password(second, users[1][-1])
    assert sessions == [(1,), (1,), (1,)]


@pytest.mark.parametrize("empty_wal", [False, True])
def test_readonly_admin_commands_do_not_create_sidecars_in_stopped_wal_db(tmp_path, capsys, empty_wal):
    _legacy((1, "admin"))
    assert {p for p in tmp_path.iterdir() if p.is_file()} == {db.DB_PATH}
    if empty_wal:
        (tmp_path / "app.db-wal").touch()
    original = _files(tmp_path)
    _preview(capsys, "--fallback", "test")
    assert _files(tmp_path) == original
    assert manage.main(["admin-list"]) == 1  # 仍须审核
    assert _files(tmp_path) == original


@pytest.mark.parametrize("suffix,paired", [("-wal", False), ("-wal", True), ("-journal", False)])
def test_readonly_admin_commands_refuse_incomplete_logs(tmp_path, capsys, suffix, paired):
    _legacy((0, "test"))
    log = tmp_path / ("app.db" + suffix)
    log.write_bytes(b"incomplete")
    if paired:
        (tmp_path / "app.db-shm").write_bytes(bytes(32768))
    before = _files(tmp_path)
    for command in ("admin-migrate", "admin-list"):
        assert manage.main([command]) == 1
        assert "停服" in capsys.readouterr().err
        assert _files(tmp_path) == before


def test_admin_list_observes_committed_wal(capsys):
    accounts.create_admin("operator", PASSWORD)
    with closing(db.connect()) as writer:
        writer.execute("PRAGMA wal_autocheckpoint = 0")
        writer.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        writer.execute("UPDATE users SET username = 'updated_operator'")
        writer.commit()
        assert manage.main(["admin-list"]) == 0
        assert "updated_operator" in capsys.readouterr().out
