"""真实登录和业务接口回归。仅为复现存量数据写入历史字段，绝不直接授予角色。"""
import json
import uuid

import pytest

from app import billing, config, growth
from app.admin_accounts import create_admin
from app.db import connect
from app.security import hash_password
from app.utils import now_iso


def _api(client, token, method, path, payload=None, *, expected=200):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = client.request(method, "/api/" + path, headers=headers, json=payload)
    assert r.status_code == expected, (method, path, r.text)
    return r.json()


def _student(client, username, **extra):
    data = _api(client, None, "POST", "auth/register", {
        "username": username, "password": "pass1234", "device_id": str(uuid.uuid4()), **extra,
    })
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"]


@pytest.mark.parametrize("plan", ["test", "trial"])
def test_first_registration_and_forged_roles(client, plan):
    config.save_pricing({"growth": {"new_user_plan": plan}})
    token, user = _student(client, "first", is_admin=True, role="admin", plan="admin", discount_percent=80)
    assert user["plan"] == plan and user["discount_percent"] == 0
    assert bool(user["plan_expires_at"]) == (plan == "trial")
    assert _api(client, token, "GET", "auth/me")["user"]["is_admin"] is False
    assert _api(client, token, "GET", "billing/plans")["user"]["is_admin"] is False
    with pytest.raises(ValueError):
        create_admin(user["username"], f"Test1!{uuid.uuid4().hex}")

    _api(client, None, "GET", "admin/users", expected=401)
    for path in ("overview", "users", "growth", "orders", "codes", "feedback", "support/tickets"):
        _api(client, token, "GET", "admin/" + path, expected=403)
    _api(client, token, "POST", f"admin/users/{user['id']}/grant", {"days": 30}, expected=403)
    _api(client, token, "POST", "admin/test-users/convert", expected=403)
    _api(client, token, "PUT", "admin/growth", {"new_user_plan": "test"}, expected=403)

    # 旧库残留的 admin 套餐也不能替代角色标记。
    with connect() as conn:
        conn.execute("UPDATE users SET plan = 'admin', plan_expires_at = NULL WHERE id = ?", (user["id"],))
    login = _api(client, None, "POST", "auth/login", {
        "username": "first", "password": "pass1234", "device_id": "again", "force": True, "is_admin": True,
    })
    assert login["user"]["is_admin"] is False
    _api(client, login["token"], "GET", "admin/overview", expected=403)


def test_two_independent_admins_and_password_protection(client, admin_login):
    old, new = (f"Test1!{uuid.uuid4().hex}" for _ in range(2))
    token, a = admin_login("operator_one", old)
    other, b = admin_login("operator_two")
    assert token != other and a["id"] != b["id"]
    with pytest.raises(ValueError):
        create_admin("operator_three", f"Test1!{uuid.uuid4().hex}")
    for session, user in ((token, a), (other, b)):
        assert user["plan"] == "admin" and user["plan_expires_at"] is None
        assert user["is_active"] is True and user["referral_code"] is None
        for path in ("auth/me", "account"):
            me = _api(client, session, "GET", path)["user"]
            assert me["is_admin"] is True and me["username"] == user["username"]
        assert _api(client, session, "GET", "admin/overview")["users"] == 0

    # 模拟旧管理员残存的可用密保；即使答案正确也不得公开查询或重置。
    with connect() as conn:
        conn.execute(
            "UPDATE users SET recovery_question = ?, recovery_answer_hash = ? WHERE id = ?",
            ("旧问题", hash_password("旧答案"), a["id"]),
        )
    for user in (a, b):
        query = _api(client, None, "GET", f"auth/recovery?username={user['username']}", expected=404)
        reset = _api(client, None, "POST", "auth/reset_password", {
            "username": user["username"], "answer": "旧答案", "new_password": new,
        }, expected=404)
        assert query["detail"]["code"] == reset["detail"]["code"] == "no_recovery"

    change = {"old_password": old, "new_password": "short123"}
    _api(client, token, "POST", "auth/change_password", change, expected=400)
    change["new_password"] = new
    assert _api(client, token, "POST", "auth/change_password", change)["ok"] is True
    _api(client, token, "GET", "admin/overview", expected=401)
    _api(client, other, "GET", "admin/overview")
    login = {"username": a["username"], "device_id": "new_device"}
    _api(client, None, "POST", "auth/login", {**login, "password": old}, expected=401)
    fresh = _api(client, None, "POST", "auth/login", {**login, "password": new})
    _api(client, fresh["token"], "GET", "admin/overview")


def test_user_search_counts_target_hiding_and_bulk_conversion(client, admin_login):
    _, learner = _student(client, "member_student")
    token, a = admin_login("member_hidden_a")
    _, b = admin_login("member_hidden_b")
    # 已审核的管理员可以保留旧的普通套餐，筛选和统计必须以角色为准。
    with connect() as conn:
        conn.execute("UPDATE users SET plan = 'test' WHERE id = ?", (a["id"],))
        conn.execute("UPDATE users SET plan = 'forever' WHERE id = ?", (b["id"],))
    for suffix in ("", "?q=member", "?q=student"):
        users = _api(client, token, "GET", "admin/users" + suffix)["users"]
        assert [u["id"] for u in users] == [learner["id"]]
    assert not _api(client, token, "GET", "admin/users?q=hidden")["users"]
    assert _api(client, token, "GET", "admin/overview")["users"] == 1
    assert _api(client, token, "GET", "billing/plans")["growth"]["is_test"] is False
    counts = _api(client, token, "GET", "admin/growth")["counts"]
    assert counts["test_users"] == 1 and counts["forever_users"] == 0

    grant = {"days": 7, "discount_percent": 15}
    for action, data in (("grant", grant), ("to-normal", None)):
        missing = _api(client, token, "POST", f"admin/users/9999/{action}", data, expected=404)
        for uid in (a["id"], b["id"]):
            resp = _api(client, token, "POST", f"admin/users/{uid}/{action}", data, expected=404)
            assert resp == missing
    with connect() as conn:
        conn.execute("UPDATE users SET plan = 'trial' WHERE id = ?", (b["id"],))
    assert _api(client, token, "POST", "admin/test-users/convert")["converted"] == 1
    counts = _api(client, token, "GET", "admin/growth")["counts"]
    assert counts["trial_users"] == 1 and counts["test_users"] == 0
    me = _api(client, token, "GET", "auth/me")["user"]
    assert me["is_admin"] is True and me["plan"] == "test"
    assert me["plan_expires_at"] is None and me["discount_percent"] == 0
    updated = _api(client, token, "POST", f"admin/users/{learner['id']}/grant", grant)["user"]
    assert updated["plan"] == "trial" and updated["discount_percent"] == 15


@pytest.fixture
def legacy_admin(admin_login):
    """模拟保留合法套餐和旧联系字段的管理员，用醒目标记检测关联身份泄漏。"""
    token, owner = admin_login("private_owner")
    with connect() as conn:
        conn.execute(
            "UPDATE users SET plan = 'trial', plan_expires_at = '2000-01-01T00:00:00+00:00', "
            "discount_percent = 23, email = 'owner@example.invalid', referral_code = 'OLDCODE' WHERE id = ?",
            (owner["id"],),
        )
    return token, owner["id"]


def _no_identity(value):
    text = json.dumps(value, ensure_ascii=False)
    for marker in ("private_owner", "owner@example.invalid", "OLDCODE", '"is_admin"', '"referrer_id"', '"referee_id"'):
        assert marker not in text


def _anonymous(row, record_id=None):
    _no_identity(row)
    assert row["username"] == "匿名用户" and row.get("user_id") is None
    assert not {"email", "role", "referred_by", "referral_code", "share_code", "plan"}.intersection(row)
    assert {k for k in row if k.endswith("_id")} <= {"user_id", "plan_id"}
    if record_id is not None:
        assert row["id"] == record_id and row["user_id"] is None


def _unchanged(client, token):
    me = _api(client, token, "GET", "auth/me")["user"]
    assert me["is_admin"] is True and me["is_active"] is True
    assert me["plan"] == "trial" and me["plan_expires_at"] == "2000-01-01T00:00:00+00:00"
    assert me["discount_percent"] == 23


def test_billing_and_reward_guards(client, legacy_admin):
    token, uid = legacy_admin
    plans = _api(client, token, "GET", "billing/plans")
    assert plans["user"]["is_admin"] is True and plans["user"]["referral_code"] is None
    assert plans["growth"]["is_admin"] is True and plans["growth"]["is_active"] is True
    assert plans["growth"]["share_code"] is None and plans["growth"]["share_link"] is None
    assert _api(client, token, "GET", "billing/referral")["referral_code"] is None
    assert client.get("/s/OLDCODE", follow_redirects=False).status_code == 404
    student, person = _student(client, "newcomer", referral_code="OLDCODE")
    assert person["discount_percent"] == 0
    # 即使旧定价文件中存在名为 admin 的套餐，普通用户也不能购买该套餐。
    pricing = config.load_pricing()
    pricing["plans"].append({**pricing["plans"][0], "id": "admin"})
    config.save_pricing(pricing)
    assert all(p["id"] != "admin" for p in _api(client, student, "GET", "billing/plans")["plans"])
    _api(client, student, "POST", "billing/order", {"plan_id": "admin"}, expected=404)
    order = _api(client, token, "POST", "billing/order", {"plan_id": "month"}, expected=403)
    assert order["detail"]["code"] == "admin_billing"
    for kind in ("days", "discount"):
        code = _api(client, token, "POST", "admin/codes", {"kind": kind, "value": 7})["code"]
        data = {"code": code["code"]}
        rejected = _api(client, token, "POST", "billing/redeem", data, expected=403)
        assert rejected["detail"]["code"] == "admin_billing"
        assert _api(client, student, "POST", "billing/redeem", data)["ok"] is True
    with connect() as conn:
        assert not conn.execute("SELECT 1 FROM referrals").fetchone()
        assert not conn.execute("SELECT 1 FROM orders").fetchone()
        assert not conn.execute("SELECT 1 FROM redemptions WHERE user_id = ?", (uid,)).fetchone()
        assert billing.activate_days(conn, uid, 5, "month") == "2000-01-01T00:00:00+00:00"
        assert billing.grant_discount(conn, uid, 5) == 23
        assert growth.grant_forever(conn, uid) is False
        assert growth.record_share_visit(conn, uid, "visitor") is False
        assert growth.share_count(conn, uid) == 0
    _unchanged(client, token)


def test_historical_orders_and_both_referral_directions(client, legacy_admin, admin_login):
    owner, uid = legacy_admin
    operator, _ = admin_login("order_operator")
    inviter, mentor = _student(client, "mentor")
    buyer, student = _student(client, "buyer")
    # 现有管理员不能下单和拉新；仅补入过往订单及两个方向的历史邀请。
    with connect() as conn:
        for source, target in ((mentor["id"], uid), (uid, student["id"])):
            conn.execute("UPDATE users SET referred_by = ? WHERE id = ?", (source, target))
            conn.execute(
                "INSERT INTO referrals (referrer_id, referee_id, created_at) VALUES (?, ?, ?)",
                (source, target, now_iso()),
            )
        oid = conn.execute(
            "INSERT INTO orders (user_id, plan_id, plan_name, days, list_cents, discount_percent, "
            "final_cents, created_at, note) VALUES (?, 'month', '月卡', 30, 1000, 23, 770, ?, '旧单')",
            (uid, now_iso()),
        ).lastrowid
    invite = _api(client, inviter, "GET", "billing/referral")
    assert invite["referral_code"] == mentor["referral_code"]
    invited, = invite["invited"]
    _anonymous(invited)
    assert invited["status"] == "pending"
    for path in ("admin/orders", "admin/orders?status=pending"):
        row, = _api(client, operator, "GET", path)["orders"]
        _anonymous(row, oid)
        assert row["note"] == "旧单" and row["final_cents"] == 770
    for _ in range(2):  # 重复确认也不能直接返回未脱敏的数据库行
        result = _api(client, operator, "POST", f"admin/orders/{oid}/paid")
        _no_identity(result)
        _anonymous(result["order"], oid)
        assert result["order"]["status"] == "paid" and result["order"]["paid_at"]
    row, = _api(client, owner, "GET", "billing/orders")["orders"]
    _anonymous(row, oid)
    assert _api(client, inviter, "GET", "auth/me")["user"]["discount_percent"] == 0

    normal = _api(client, buyer, "POST", "billing/order", {"plan_id": "month"})["order"]
    paid = _api(client, operator, "POST", f"admin/orders/{normal['id']}/paid")["order"]
    assert paid["status"] == "paid" and paid["user_id"] == student["id"]
    assert _api(client, buyer, "GET", "auth/me")["user"]["plan"] == "month"
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM referrals WHERE status = 'pending'").fetchone()[0] == 2
        assert conn.execute("SELECT user_id FROM orders WHERE id = ?", (oid,)).fetchone()[0] == uid
    _unchanged(client, owner)


def test_admin_feedback_retains_history_not_rewards(client, legacy_admin, admin_login):
    owner, uid = legacy_admin
    operator, _ = admin_login("feedback_operator")
    _api(client, operator, "PUT", "admin/growth", {"feedback_required": 1})
    content = "题目勘误：这里的导数少写了一项"
    assert _api(client, owner, "POST", "feedback", {"content": content})["ok"] is True
    mine, = _api(client, owner, "GET", "feedback")["items"]
    fid = mine["id"]
    _anonymous(mine, fid)
    for path in ("admin/feedback", "admin/feedback?status=pending"):
        row, = _api(client, operator, "GET", path)["items"]
        _anonymous(row, fid)
        assert row["content"] == content
    result = _api(client, operator, "POST", f"admin/feedback/{fid}/decision", {"accept": True})
    assert result["ok"] is True
    _no_identity(result)
    row, = _api(client, operator, "GET", "admin/feedback?status=accepted")["items"]
    _anonymous(row, fid)
    assert row["reward_percent"] == 0 and row["status"] == "accepted"
    with connect() as conn:
        assert conn.execute("SELECT user_id FROM feedback WHERE id = ?", (fid,)).fetchone()[0] == uid
    _unchanged(client, owner)


def test_ticket_responses_and_anonymous_exports(client, tmp_path, capsys, legacy_admin, admin_login):
    from app.ticket_privacy import main

    owner, uid = legacy_admin
    operator, _ = admin_login("ticket_operator")
    student, person = _student(client, "ticket_student")
    data = {"title": "勘误请求", "raw_text": "练习题提示有误", "markdown": "# 题号与说明"}
    ticket = _api(client, owner, "POST", "support/tickets", data)["ticket"]
    tid = ticket["id"]
    _anonymous(ticket, tid)
    mine, = _api(client, owner, "GET", "support/tickets")["items"]
    _anonymous(mine, tid)
    _anonymous(_api(client, owner, "GET", f"support/tickets/{tid}")["ticket"], tid)
    _api(client, student, "GET", f"support/tickets/{tid}", expected=404)
    _api(client, operator, "GET", f"support/tickets/{tid}", expected=404)
    normal = _api(client, student, "POST", "support/tickets", data)["ticket"]
    for path in ("admin/support/tickets", "admin/support/tickets?status=pending"):
        rows = {r["id"]: r for r in _api(client, operator, "GET", path)["items"]}
        _anonymous(rows[tid], tid)
        assert rows[tid]["organized_md"] == data["markdown"]
        assert rows[normal["id"]]["user_id"] == person["id"]
        assert rows[normal["id"]]["username"] == person["username"]
    status = {"status": "resolved", "note": "已更正"}
    result = _api(client, operator, "POST", f"admin/support/tickets/{tid}/status", status)
    _no_identity(result)
    _anonymous(result["ticket"], tid)
    assert result["ticket"]["status"] == "resolved" and result["ticket"]["admin_note"] == "已更正"

    path = tmp_path / "support" / f"ticket_{tid}.md"
    submitted = path.read_text(encoding="utf-8")
    _no_identity(submitted)
    assert "匿名用户" in submitted and "user_id" not in submitted and data["raw_text"] in submitted
    # 复现旧版原件；工具只能从库中重建，不得覆盖原件、复制其中的个人信息。
    original = f"提交人：private_owner（user_id={uid}）"
    path.write_text(original, encoding="utf-8")
    root = tmp_path / "support_redacted"
    assert main(["check"]) == 0
    assert not root.exists()
    assert main(["export"]) == 0
    first, = root.iterdir()
    copy, = first.iterdir()
    assert copy.name == path.name
    rebuilt = copy.read_text(encoding="utf-8")
    _no_identity(rebuilt)
    for text in ("匿名用户", f"#{tid}", data["raw_text"], data["markdown"], "已解决", "已更正"):
        assert text in rebuilt
    assert "user_id" not in rebuilt
    assert main(["export", "--all"]) == 0
    second, = set(root.iterdir()) - {first}
    assert {p.name for p in second.iterdir()} == {path.name, f"ticket_{normal['id']}.md"}
    for exported in second.iterdir():
        text = exported.read_text(encoding="utf-8")
        _no_identity(text)
        assert "匿名用户" in text and "user_id" not in text and person["username"] not in text
    assert path.read_text(encoding="utf-8") == original and copy.read_text(encoding="utf-8") == rebuilt
    _no_identity(capsys.readouterr().out)
