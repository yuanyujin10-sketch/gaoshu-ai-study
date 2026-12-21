"""本地版宿主账号的使用前门槛状态缓存。"""
import uuid

from app import growth
from app.db import connect
from app.security import hash_password, new_referral_code
from app.utils import now_iso


def test_local_platform_gate_uses_synced_flag(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_LOCAL_MODE", "1")
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    local_id = None
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
            "VALUES (?, ?, 0, ?, 'forever', ?)",
            ("gate_" + uuid.uuid4().hex[:8], hash_password("pass1234"), new_referral_code(), now_iso()),
        )
        local_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO platform_accounts (platform_user_id, local_user_id, username, access_done, created_at) "
            "VALUES (?, ?, ?, 0, ?)",
            ("platform-" + uuid.uuid4().hex[:8], local_id, "gate-user", now_iso()),
        )
        conn.commit()
    user = {"id": local_id, "is_admin": False}
    assert growth.gate_completed(user) is False
    with connect() as conn:
        growth.set_platform_access_done(conn, local_id, True)
        conn.commit()
    assert growth.gate_completed(user) is True
    with connect() as conn:
        growth.set_platform_access_done(conn, local_id, False)
        conn.commit()
    assert growth.gate_completed(user) is False
