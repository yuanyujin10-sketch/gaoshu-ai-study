"""管理工具写协议 /api/admin-control/v1 集中回归（隔离临时库 + 合成账号）。"""
from __future__ import annotations
import json, uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from threading import Barrier
from urllib.parse import urlsplit
import pytest
from fastapi.testclient import TestClient
from app import db, study_link
from app.admin_accounts import create_admin, reset_password as admin_reset, revoke_admin
from app.main import app
from app.security import hash_password, sha256_hex, verify_password

BASE = "/api/admin-control/v1"
V1 = "/api/admin-directory"
IDENTITY = "/api/study-link/v1/identity"
FP = "X-Gaoshu-Instance-Fingerprint"
OLD = "X-Gaoshu-Instance"
ACTIONS = ["create", "update", "reset_password", "disable", "enable", "delete", "restore"]
USER_KEYS = {"id", "username", "email_masked", "status", "version", "restore_status"}
V1_KEYS = {"page", "page_size", "total", "as_of", "summary", "items"}
SUMMARY_KEYS = {"total", "admins", "ready", "pending", "expired", "inactive", "valid_sessions"}
V1_ITEM_KEYS = {"id", "username", "kind", "access", "created_at", "last_login_at", "plan_expires_at",
                "gate_required", "survey_done", "share_visits", "share_required", "has_session"}
AUDIT_COLUMNS = {"request_id", "actor_id", "target_id", "action", "reason", "created_at",
                 "before_version", "after_version", "before_status", "after_status", "changed_fields"}

@pytest.fixture(autouse=True)
def _reset_limits():
    from app.routers import directory
    directory.reset_login_rate_limits()
    yield
    directory.reset_login_rate_limits()

def _auth(t): return {"Authorization": f"Bearer {t}"}
def _strong(): return "Aa1!" + uuid.uuid4().hex + uuid.uuid4().hex[:8]
def _no_store(r): assert "no-store" in (r.headers.get("cache-control") or "").lower(), r.headers
def _no_fp(r): assert FP.lower() not in {k.lower() for k in r.headers}
def _h(fp, token=None): return {FP: fp, **({"Authorization": f"Bearer {token}"} if token else {})}
def _after(sec): return (datetime.now(timezone.utc) + timedelta(seconds=sec)).isoformat(timespec="seconds")
def _iso(v):
    assert isinstance(v, str) and v
    p = datetime.fromisoformat(v[:-1] + "+00:00" if v.endswith("Z") else v)
    assert p.tzinfo is not None
    return p
def _detail(r, code, status):
    assert r.status_code == status, r.text
    _no_store(r); body = r.json()
    assert set(body) == {"detail"} and set(body["detail"]) == {"code", "message"}, body
    d = body["detail"]
    assert d["code"] == code and any(0x4E00 <= ord(c) <= 0x9FFF for c in d["message"]), body
    return d
def _p(action, *, request_id=None, reason="测试操作原因", confirmed=True, **fields):
    return {"action": action, "request_id": request_id or str(uuid.uuid4()), "reason": reason, "confirmed": confirmed, **fields}
def _post(client, fp, token, body, headers=None, params=None):
    return client.post(BASE + "/actions", headers={**_h(fp, token), **(headers or {})}, json=body, params=params, follow_redirects=False)
def _fp(client):
    fp = client.get(IDENTITY).json()["fingerprint"]
    assert len(fp) == 64 and fp == fp.lower() and all(c in "0123456789abcdef" for c in fp)
    return fp
def _shape(u):
    assert set(u) == USER_KEYS and type(u["id"]) is int and u["id"] >= 1, u
    assert isinstance(u["username"], str) and u["username"] and u["email_masked"] in ("", "***@***", "***")
    assert u["status"] in ("active", "disabled", "deleted") and type(u["version"]) is int and u["version"] >= 1
    assert u["restore_status"] in ("active", "disabled") if u["status"] == "deleted" else u["restore_status"] is None
def _ok(client, fp, token, body, replayed=False):
    r = _post(client, fp, token, body)
    assert r.status_code == 200, r.text
    _no_store(r); assert r.headers.get(FP) == fp
    d = r.json()
    assert set(d) == {"ok", "action", "request_id", "user", "replayed"} and d["ok"] is True, d
    assert d["action"] == body["action"] and d["request_id"] == body["request_id"] and d["replayed"] is replayed
    _shape(d["user"]); return r, d
def _get(client, fp, token, uid, expected=200):
    r = client.get(f"{BASE}/users/{uid}", headers=_h(fp, token), follow_redirects=False)
    if expected == 200:
        assert r.status_code == 200, r.text
        _no_store(r); assert r.headers.get(FP) == fp
        _shape(r.json()); return r, r.json()
    assert r.status_code == expected, r.text
    _no_store(r); return r
def _trash(client, fp, token, params=None):
    return client.get(BASE + "/trash", headers=_h(fp, token), params=params, follow_redirects=False)
def _v1_users(client, v1, **params):
    r = client.get(V1 + "/users", headers=_auth(v1), params=params)
    assert r.status_code == 200, r.text
    _no_store(r); d = r.json()
    assert set(d) == V1_KEYS and set(d["summary"]) == SUMMARY_KEYS and all(set(i) == V1_ITEM_KEYS for i in d["items"])
    return d
def _v1_item(client, v1, uid):
    d = _v1_users(client, v1, page_size=100)
    found = [i for i in d["items"] if i["id"] == uid]
    assert len(found) <= 1
    return d, (found[0] if found else None)
def _v1_login(client, username, password, expected=200):
    r = client.post(V1 + "/login", json={"username": username, "password": password})
    assert r.status_code == expected, r.text
    _no_store(r); return r
def _web(client, username, password, expected=200):
    r = client.post("/api/auth/login", json={"username": username, "password": password,
        "device_id": str(uuid.uuid4()), "device_name": "回归网页端", "force": True})
    if expected == 200:
        assert r.status_code == 200, r.text
        return r.json()["token"]
    assert r.status_code == expected, r.text
    return r
def _login(client, fp, username, password):
    r = client.post(BASE + "/login", headers={FP: fp}, json={"username": username, "password": password}, follow_redirects=False)
    assert r.status_code == 200, r.text
    _no_store(r); assert r.headers.get(FP) == fp
    d = r.json()
    assert set(d) == {"token", "expires_at", "username", "version"} and d["version"] == 1
    assert d["username"] == username.strip() and len(d["token"]) >= 20 and password not in r.text
    assert datetime.now(timezone.utc) < _iso(d["expires_at"]) <= datetime.now(timezone.utc) + timedelta(seconds=602)
    return d
def _admin(client, username):
    password = _strong(); uid = create_admin(username, password); fp = _fp(client)
    v1 = _v1_login(client, username, password).json()["token"]
    c = _login(client, fp, username, password)
    return {"id": uid, "username": username, "password": password, "fp": fp, "v1": v1, "token": c["token"]}
def _register_auto(client, username, password):
    r = client.post("/api/auth/register", json={"username": username, "password": password,
        "device_id": str(uuid.uuid4()), "device_name": "回归学生端"})
    assert r.status_code == 200, r.text
    return r.json()["token"], r.json()["user"]
def _share_done(client):
    started = client.post("/api/auth/registration/start")
    assert started.status_code == 200, started.text
    path = urlsplit(started.json()["share_link"]).path
    path = "/join/" + path.split("/join/", 1)[1]
    for _ in range(3):
        visitor = TestClient(app, base_url="https://testserver")
        try:
            assert visitor.get(path, follow_redirects=False).status_code == 302
        finally:
            visitor.close()
def _q(sql, params=()):
    with closing(db.connect()) as conn:
        return conn.execute(sql, params).fetchall()
def _x(sql, params=()):
    with closing(db.connect()) as conn, conn:
        conn.execute(sql, params)
def _row(uid): return dict(_q("SELECT * FROM users WHERE id = ?", (uid,))[0])
def _scalar(sql, params=()): return _q(sql, params)[0][0]
def _audits(): return [dict(r) for r in _q("SELECT * FROM admin_control_audit ORDER BY rowid")]
def _audit(rid):
    rows = [r for r in _audits() if r["request_id"] == rid]
    assert len(rows) == 1, rows
    return rows[0]
def _audit_ok(row, *, actor, target, action, rid, reason, before_v, after_v, before_s, after_s, fields):
    assert set(row) == AUDIT_COLUMNS
    _iso(row["created_at"])
    assert (row["actor_id"], row["target_id"], row["action"], row["request_id"], row["reason"]) == (actor, target, action, rid, reason)
    assert (row["before_version"], row["after_version"], row["before_status"], row["after_status"]) == (before_v, after_v, before_s, after_s)
    assert json.loads(row["changed_fields"]) == fields
def _fail_trigger(drop=False):
    _x("DROP TRIGGER IF EXISTS fail_audit" if drop else
       "CREATE TRIGGER fail_audit BEFORE INSERT ON admin_control_audit BEGIN SELECT RAISE(ABORT, \'audit failure\'); END")
def _concurrent(calls):
    barrier = Barrier(len(calls))
    def run(i):
        local = TestClient(app, base_url="https://testserver")
        try:
            barrier.wait(timeout=15)
            c = calls[i]
            return local.request(c[0], c[1], headers=c[2], json=c[3])
        finally:
            local.close()
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run, range(len(calls))))

def test_protocol_fingerprint_transport_and_errors(client):
    fp = _fp(client)
    _detail(client.get(BASE + "/info"), "instance_mismatch", 409)
    r = client.get(BASE + "/info", headers={FP: fp}, follow_redirects=False)
    assert r.status_code == 200 and r.json() == {"service": "gaoshu-ai-study", "version": 1, "actions": ACTIONS}
    assert r.headers.get(FP) == fp; _no_store(r)
    a = _admin(client, "管理员甲"); token = a["token"]
    _, created = _ok(client, fp, token, _p("create", username="协议学生", password="Proto!Pass123"))
    sid = created["user"]["id"]
    code = _scalar("SELECT instance_id FROM study_instance WHERE id = 1")
    wrong = "0" * 64 if fp != "0" * 64 else "f" * 64
    for headers in ({}, {OLD: code}, {FP: fp, OLD: code}, {FP: wrong}, {FP: "A" * 64}, {FP: fp[:-1]}, [(FP, fp), (FP, fp)]):
        r = client.get(BASE + "/info", headers=headers, follow_redirects=False)
        _detail(r, "instance_mismatch", 409); _no_fp(r)
        assert a["password"] not in r.text and token not in r.text
    for bad in (None, wrong):
        hs = _auth(token) if bad is None else _h(bad, token)
        r = client.post(BASE + "/login", headers=({} if bad is None else {FP: bad}), json={"username": a["username"], "password": a["password"]})
        _detail(r, "instance_mismatch", 409); _no_fp(r)
        for method, path, kwargs in (("GET", f"{BASE}/users/{sid}", {}), ("GET", BASE + "/trash", {}),
            ("POST", BASE + "/logout", {}), ("POST", BASE + "/actions", {"json": _p("disable", user_id=sid, expected_version=1)})):
            _detail(client.request(method, path, headers=hs, **kwargs), "instance_mismatch", 409)
    ok_create = _p("create", username="合法名", password="Abcd1234")
    for r, code_name, status in (
        (client.get(BASE + "/info/", headers={FP: fp}, follow_redirects=False), "not_found", 404),
        (client.get(BASE + "/nope", headers={FP: fp}), "not_found", 404),
        (client.post(BASE + "/info", headers={FP: fp}, json={}), "method_not_allowed", 405),
        (client.get(BASE + "/info", headers={FP: fp}, params={"x": 1}), "invalid_request", 422),
        (client.get(BASE + "/info", headers={FP: fp, "Authorization": "Bearer abc"}), "invalid_request", 422),
        (client.post(BASE + "/actions", headers={FP: fp, "Content-Type": "text/plain"}, content=json.dumps(ok_create)), "invalid_request", 422),
        (client.post(BASE + "/actions", headers={FP: fp, "Content-Type": "application/json"}, content="{\"password\": \"LeakPass123\""), "invalid_request", 422),
    ):
        _detail(r, code_name, status); _no_fp(r)
        assert "LeakPass123" not in r.text and "Abcd1234" not in r.text and a["password"] not in r.text
    for path in (BASE + "/info", BASE + "/info/", BASE + "/actions/", BASE + "/trash/"):
        r = client.get(path, headers={FP: fp}, follow_redirects=False)
        assert r.status_code not in (301, 302, 303, 307, 308) and "location" not in {k.lower() for k in r.headers}
        _no_store(r)
    plain = TestClient(app, base_url="http://testserver")
    try:
        for method, path, kwargs in (("GET", BASE + "/info", {"headers": {FP: fp}}),
            ("POST", BASE + "/login", {"headers": {FP: fp}, "json": {"username": a["username"], "password": a["password"]}}),
            ("GET", f"{BASE}/users/{sid}", {"headers": _h(fp, token)}),
            ("POST", BASE + "/actions", {"headers": _h(fp, token), "json": _p("disable", user_id=sid, expected_version=1)})):
            r = plain.request(method, path, **kwargs)
            _detail(r, "https_required", 403); _no_fp(r); assert token not in r.text and a["password"] not in r.text
    finally:
        plain.close()
    forged = TestClient(app, base_url="http://example.test", client=("203.0.113.10", 50000))
    try:
        for headers in ({"Host": "127.0.0.1:8002"}, {"Host": "localhost:8002", "X-Forwarded-Proto": "https"},
                        {"Forwarded": "for=127.0.0.1;proto=https;host=localhost"}, {"X-Real-IP": "127.0.0.1", "X-Forwarded-Proto": "https"}):
            _detail(forged.get(BASE + "/info", headers={**headers, FP: fp}), "https_required", 403)
    finally:
        forged.close()
    secure = TestClient(app, base_url="https://study.example.test", client=("203.0.113.10", 50000))
    try:
        r = secure.get(BASE + "/info", headers={FP: fp})
        assert r.status_code == 200 and r.headers.get(FP) == fp; _no_store(r)
    finally:
        secure.close()
    for url, peer in (("http://127.0.0.1:8002", ("127.0.0.1", 50000)), ("http://[::1]:8002", ("::1", 50000))):
        local = TestClient(app, base_url=url, client=peer)
        try:
            r = local.get(BASE + "/info", headers={FP: fp})
            assert r.status_code == 200 and r.headers.get(FP) == fp and r.json()["actions"] == ACTIONS
        finally:
            local.close()
    marker = study_link.marker_path(); original = marker.read_text(encoding="ascii").strip()
    try:
        marker.unlink()
        for method, path, headers, body in (("GET", BASE + "/info", {FP: fp}, None),
            ("GET", f"{BASE}/users/{sid}", _h(fp, token), None),
            ("POST", BASE + "/actions", _h(fp, token), _p("disable", user_id=sid, expected_version=1)),
            ("POST", BASE + "/login", {FP: fp}, {"username": a["username"], "password": a["password"]})):
            r = client.request(method, path, headers=headers, **({"json": body} if body is not None else {}))
            _detail(r, "instance_unavailable", 503); _no_fp(r)
            assert a["password"] not in r.text and token not in r.text and "Traceback" not in r.text
    finally:
        marker.write_text(original, encoding="ascii")
    still = _get(client, fp, token, sid)[1]
    assert still["status"] == "active" and still["version"] == 1

def test_login_binding_rate_limit_and_logout(client, monkeypatch):
    from app.routers import directory
    username, password = "登录管理员", _strong()
    admin_id = create_admin(username, password); fp = _fp(client)
    r = client.post(BASE + "/login", headers={FP: fp}, json={"username": username, "password": password})
    _detail(r, "login_failed", 401); _no_fp(r); assert password not in r.text
    v1 = _v1_login(client, username, password)
    assert set(v1.json()) == {"token", "expires_at", "username", "version"}
    v1_token = v1.json()["token"]
    wrong = _strong()
    r = client.post(BASE + "/login", headers={FP: fp}, json={"username": username, "password": wrong})
    _detail(r, "login_failed", 401); _no_fp(r); assert wrong not in r.text and password not in r.text
    assert client.get(V1 + "/users", headers=_auth(v1_token)).status_code == 200
    for r in (client.post(BASE + "/login", headers={FP: fp}, params={"x": "1"}, json={"username": username, "password": password}),
        client.post(BASE + "/login", headers={FP: fp, "Authorization": f"Bearer {v1_token}"}, json={"username": username, "password": password}),
        client.post(BASE + "/login", headers={FP: fp, "Content-Type": "text/plain"}, content=json.dumps({"username": username, "password": password})),
        client.get(BASE + "/login", headers={FP: fp})):
        _no_store(r); _no_fp(r); assert r.status_code in (405, 422) and password not in r.text
        assert r.json()["detail"]["code"] == ("method_not_allowed" if r.status_code == 405 else "invalid_request")
    data = _login(client, fp, username, password); token = data["token"]
    _detail(_get(client, fp, token, admin_id, expected=403), "forbidden", 403)
    row = dict(_q("SELECT * FROM admin_control_sessions WHERE user_id = ?", (admin_id,))[0])
    assert row["token_hash"] == sha256_hex(token) and row["directory_hash"] == sha256_hex(v1_token)
    assert _iso(row["expires_at"]) == _iso(data["expires_at"])
    r = client.post(BASE + "/login", headers={FP: fp}, json={"username": " " + username + " ", "password": password})
    assert r.status_code == 200 and r.json()["username"] == username and r.headers.get(FP) == fp
    _detail(_trash(client, fp, token), "unauthorized", 401)
    assert _scalar("SELECT COUNT(*) FROM admin_control_sessions WHERE user_id = ?", (admin_id,)) == 1
    v1_expiry = _after(120)
    _x("UPDATE admin_directory_sessions SET expires_at = ? WHERE user_id = ?", (v1_expiry, admin_id))
    bound = _login(client, fp, username, password)
    assert _iso(bound["expires_at"]) <= _iso(v1_expiry)
    _x("UPDATE admin_control_sessions SET expires_at = ? WHERE user_id = ?", (_after(-5), admin_id))
    _detail(_trash(client, fp, bound["token"]), "unauthorized", 401)
    bound = _login(client, fp, username, password)
    _x("UPDATE admin_directory_sessions SET expires_at = ? WHERE user_id = ?", (_after(-5), admin_id))
    _detail(_trash(client, fp, bound["token"]), "unauthorized", 401)
    _detail(client.post(BASE + "/login", headers={FP: fp}, json={"username": username, "password": password}), "login_failed", 401)
    new_v1 = _v1_login(client, username, password).json()["token"]
    assert client.get(V1 + "/users", headers=_auth(v1_token)).status_code == 401
    _detail(_trash(client, fp, bound["token"]), "unauthorized", 401)
    final = _login(client, fp, username, password)
    assert _scalar("SELECT directory_hash FROM admin_control_sessions WHERE user_id = ?", (admin_id,)) == sha256_hex(new_v1)
    r = client.post(BASE + "/logout", headers=_h(fp, final["token"]), follow_redirects=False)
    assert r.status_code == 200 and r.json() == {"ok": True} and r.headers.get(FP) == fp; _no_store(r)
    _detail(_trash(client, fp, final["token"]), "unauthorized", 401)
    assert client.get(V1 + "/users", headers=_auth(new_v1)).status_code == 200
    again = _login(client, fp, username, password)["token"]
    _detail(client.post(BASE + "/logout", headers=_h(fp, again), json={"x": 1}), "invalid_request", 422)
    _detail(client.post(BASE + "/logout", headers=_h(fp, "bad-token")), "unauthorized", 401)
    assert client.post(BASE + "/logout", headers=_h(fp, again)).json() == {"ok": True}
    clock = [10000.0]; monkeypatch.setattr(directory, "_monotonic", lambda: clock[0])
    _v1_login(client, username, password)
    for _ in range(directory.LOGIN_ACCOUNT_MAX_FAILURES):
        _detail(client.post(BASE + "/login", headers={FP: fp}, json={"username": username, "password": _strong()}), "login_failed", 401)
    r = client.post(BASE + "/login", headers={FP: fp}, json={"username": username, "password": password})
    _detail(r, "rate_limited", 429); _no_fp(r); assert int(r.headers["retry-after"]) >= 1
    rv1 = client.post(V1 + "/login", json={"username": username, "password": password})
    assert rv1.status_code == 429 and rv1.json()["detail"]["code"] == "rate_limited"
    clock[0] += directory.LOGIN_ACCOUNT_WINDOW_SECONDS + 1; _login(client, fp, username, password)

def test_lifecycle_state_machine_and_v1_directory(client):
    a = _admin(client, "管理员甲"); fp, token, v1 = a["fp"], a["token"], a["v1"]
    for bad, code_name, status in (("9999", "not_found", 404), ("abc", "invalid_request", 422), ("0", "invalid_request", 422)):
        _detail(client.get(f"{BASE}/users/{bad}", headers=_h(fp, token)), code_name, status)
    pw1, email1 = "Start!Pass1234", "secret.student@example.invalid"
    rid = str(uuid.uuid4())
    r, data = _ok(client, fp, token, _p("create", request_id=rid, reason="  新增学生  ", username="学生甲", password=pw1, email=email1))
    s1 = data["user"]; sid = s1["id"]
    assert s1 == {"id": sid, "username": "学生甲", "email_masked": "***@***", "status": "active", "version": 1, "restore_status": None}
    assert email1 not in r.text and pw1 not in r.text and "pbkdf2" not in r.text
    row = _row(sid)
    assert verify_password(pw1, row["password_hash"]) and row["email"] == email1 and row["is_admin"] == 0
    assert (row["plan"], row["account_status"], row["account_version"], row["deleted_from"]) == ("forever", "active", 1, None)
    assert all(_scalar(f"SELECT COUNT(*) FROM {t} WHERE user_id = ?", (sid,)) == 0 for t in ("registration_gates", "questionnaire_responses", "share_visits"))
    assert _get(client, fp, token, sid)[1] == s1
    _audit_ok(_audit(rid), actor=a["id"], target=sid, action="create", rid=rid, reason="新增学生",
              before_v=None, after_v=1, before_s=None, after_s="active", fields=["email", "password", "username"])
    _, data2 = _ok(client, fp, token, _p("create", username="学生乙", password="Second!Pass1234"))
    assert data2["user"]["email_masked"] == "" and _row(data2["user"]["id"])["email"] is None
    email2 = "changed.mail@example.invalid"
    for expected, fields, after, changed, masked in ((1, {"username": "学生甲改"}, 2, ["username"], "***@***"),
        (2, {"email": email2}, 3, ["email"], "***@***"), (3, {"username": "学生甲终", "email": ""}, 4, ["email", "username"], "")):
        r, data = _ok(client, fp, token, _p("update", user_id=sid, expected_version=expected, reason="修改资料", **fields))
        assert (data["user"]["version"], data["user"]["email_masked"]) == (after, masked)
        assert email1 not in r.text and email2 not in r.text
        _audit_ok(_audit(data["request_id"]), actor=a["id"], target=sid, action="update", rid=data["request_id"],
                  reason="修改资料", before_v=expected, after_v=after, before_s="active", after_s="active", fields=changed)
    assert _row(sid)["username"] == "学生甲终" and _row(sid)["email"] is None
    count = len(_audits())
    _detail(_post(client, fp, token, _p("update", user_id=sid, expected_version=4, username="学生乙")), "duplicate_username", 409)
    for body in (_p("update", user_id=sid, expected_version=4), _p("update", user_id=sid, expected_version=4, username="a"),
        _p("update", user_id=sid, expected_version=4, email="a@b"), _p("update", user_id=sid, expected_version=4, email="ok@example.invalid", is_admin=True),
        _p("update", user_id=sid, expected_version=4, email="ok@example.invalid", account_version=9),
        _p("reset_password", user_id=sid, expected_version=4, password="short77"),
        _p("reset_password", user_id=sid, expected_version=4, password="Long!Pass123", reason="含口令Long!Pass123"),
        _p("promote", user_id=sid, expected_version=4), {**_p("disable", user_id=sid, expected_version=4), "confirmed": 1},
        {**_p("disable", user_id=sid, expected_version=4), "request_id": str(uuid.uuid4()).upper()}):
        _detail(_post(client, fp, token, body), "invalid_request", 422)
    assert _row(sid)["account_version"] == 4 and len(_audits()) == count
    _x("UPDATE users SET recovery_question = ?, recovery_answer_hash = ? WHERE id = ?", ("旧密保问题", hash_password("旧密保答案-秘密"), sid))
    old_web = _web(client, "学生甲终", pw1)
    rid = str(uuid.uuid4()); pw_new = "Reset!Pass" + uuid.uuid4().hex[:8]
    r, data = _ok(client, fp, token, _p("reset_password", request_id=rid, user_id=sid, expected_version=4, password=pw_new, reason="重置口令"))
    assert data["user"]["version"] == 5 and pw_new not in r.text and pw1 not in r.text
    row = _row(sid)
    assert verify_password(pw_new, row["password_hash"]) and row["recovery_question"] is None and row["recovery_answer_hash"] is None
    assert _scalar("SELECT COUNT(*) FROM sessions WHERE user_id = ? AND revoked = 0", (sid,)) == 0
    _audit_ok(_audit(rid), actor=a["id"], target=sid, action="reset_password", rid=rid, reason="重置口令",
              before_v=4, after_v=5, before_s="active", after_s="active", fields=["password", "recovery_question", "recovery_answer"])
    assert client.get("/api/auth/me", headers=_auth(old_web)).status_code == 401
    r = _web(client, "学生甲终", pw1, expected=401)
    assert r.json()["detail"]["code"] == "bad_credentials" and pw1 not in r.text
    data, item = _v1_item(client, v1, sid)
    assert (item["access"], item["has_session"], item["kind"], item["gate_required"]) == ("ready", False, "forever", False)
    assert (data["summary"]["ready"], data["summary"]["inactive"], data["summary"]["valid_sessions"]) == (3, 0, 0)
    web = _web(client, "学生甲终", pw_new)
    data, item = _v1_item(client, v1, sid)
    assert item["has_session"] is True and data["summary"]["valid_sessions"] == 1
    rid = str(uuid.uuid4())
    _, data = _ok(client, fp, token, _p("disable", request_id=rid, user_id=sid, expected_version=5, reason="停用"))
    assert (data["user"]["status"], data["user"]["version"]) == ("disabled", 6)
    _audit_ok(_audit(rid), actor=a["id"], target=sid, action="disable", rid=rid, reason="停用",
              before_v=5, after_v=6, before_s="active", after_s="disabled", fields=["account_status"])
    assert client.get("/api/auth/me", headers=_auth(web)).status_code == 401
    assert _web(client, "学生甲终", pw_new, expected=401).json()["detail"]["code"] == "bad_credentials"
    data, item = _v1_item(client, v1, sid)
    assert item["access"] == "inactive" and item["has_session"] is False
    assert (data["summary"]["total"], data["summary"]["ready"], data["summary"]["inactive"], data["summary"]["valid_sessions"]) == (3, 2, 1, 0)
    assert [row["id"] for row in _v1_users(client, v1, access="inactive")["items"]] == [sid]
    for body in (_p("disable", user_id=sid, expected_version=6), _p("restore", user_id=sid, expected_version=6)):
        _detail(_post(client, fp, token, body), "invalid_state", 409)
    _, data = _ok(client, fp, token, _p("update", user_id=sid, expected_version=6, email="paused@example.invalid", reason="停用期改资料"))
    assert (data["user"]["status"], data["user"]["version"]) == ("disabled", 7)
    assert _audit(data["request_id"])["before_status"] == "disabled" and json.loads(_audit(data["request_id"])["changed_fields"]) == ["email"]
    _, data = _ok(client, fp, token, _p("enable", user_id=sid, expected_version=7))
    assert (data["user"]["status"], data["user"]["version"]) == ("active", 8)
    _detail(_post(client, fp, token, _p("enable", user_id=sid, expected_version=8)), "invalid_state", 409)
    _detail(_post(client, fp, token, _p("delete", user_id=sid, expected_version=1)), "stale_version", 409)
    web2 = _web(client, "学生甲终", pw_new)
    rid = str(uuid.uuid4())
    _, data = _ok(client, fp, token, _p("delete", request_id=rid, user_id=sid, expected_version=8, reason="删除"))
    deleted = data["user"]
    assert (deleted["status"], deleted["restore_status"], deleted["version"]) == ("deleted", "active", 9)
    _audit_ok(_audit(rid), actor=a["id"], target=sid, action="delete", rid=rid, reason="删除",
              before_v=8, after_v=9, before_s="active", after_s="deleted", fields=["account_status"])
    assert client.get("/api/auth/me", headers=_auth(web2)).status_code == 401
    data, item = _v1_item(client, v1, sid)
    assert item is None and data["summary"]["total"] == 2 and data["summary"]["ready"] == 2 and data["summary"]["valid_sessions"] == 0
    assert _get(client, fp, token, sid)[1] == deleted
    r = _trash(client, fp, token)
    assert r.status_code == 200 and r.headers.get(FP) == fp and r.json() == {"page": 1, "total": 1, "items": [deleted]}
    assert _trash(client, fp, token, {"page": 2}).json() == {"page": 2, "total": 1, "items": []}
    for body in (_p("update", user_id=sid, expected_version=9, email="x@example.invalid"), _p("reset_password", user_id=sid, expected_version=9, password="AnotherPass123!"),
                 _p("disable", user_id=sid, expected_version=9), _p("enable", user_id=sid, expected_version=9), _p("delete", user_id=sid, expected_version=9)):
        _detail(_post(client, fp, token, body), "invalid_state", 409)
    _detail(_post(client, fp, token, _p("restore", user_id=sid, expected_version=8)), "stale_version", 409)
    rid = str(uuid.uuid4())
    _, data = _ok(client, fp, token, _p("restore", request_id=rid, user_id=sid, expected_version=9, reason="还原"))
    assert (data["user"]["status"], data["user"]["restore_status"], data["user"]["version"]) == ("active", None, 10)
    _audit_ok(_audit(rid), actor=a["id"], target=sid, action="restore", rid=rid, reason="还原",
              before_v=9, after_v=10, before_s="deleted", after_s="active", fields=["account_status"])
    assert _v1_item(client, v1, sid)[1]["access"] == "ready" and _trash(client, fp, token).json()["total"] == 0
    _web(client, "学生甲终", pw_new)
    _ok(client, fp, token, _p("disable", user_id=sid, expected_version=10))
    rid = str(uuid.uuid4())
    _, d2 = _ok(client, fp, token, _p("delete", request_id=rid, user_id=sid, expected_version=11))
    assert (d2["user"]["status"], d2["user"]["restore_status"], d2["user"]["version"]) == ("deleted", "disabled", 12)
    assert (_audit(rid)["before_status"], _audit(rid)["after_status"]) == ("disabled", "deleted")
    rid = str(uuid.uuid4())
    _, d3 = _ok(client, fp, token, _p("restore", request_id=rid, user_id=sid, expected_version=12))
    assert (d3["user"]["status"], d3["user"]["restore_status"], d3["user"]["version"]) == ("disabled", None, 13)
    assert _audit(rid)["after_status"] == "disabled"
    data, item = _v1_item(client, v1, sid)
    assert item["access"] == "inactive" and data["summary"]["inactive"] == 1
    assert _web(client, "学生甲终", pw_new, expected=401).json()["detail"]["code"] == "bad_credentials"
    _, d4 = _ok(client, fp, token, _p("enable", user_id=sid, expected_version=13))
    assert (d4["user"]["status"], d4["user"]["version"]) == ("active", 14)
    _web(client, "学生甲终", pw_new)
    with closing(db.connect()) as conn, conn:
        for i in range(52):
            conn.execute("INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at, account_status, deleted_from) "
                         "VALUES (?, 'x', 0, ?, 'forever', ?, 'deleted', 'active')", (f"回收站批量{i}", f"TRASH{i:05d}", "2026-01-01T00:00:00+00:00"))
    page1 = _trash(client, fp, token, {"page": 1}).json()
    assert page1["page"] == 1 and page1["total"] == 52 and len(page1["items"]) == 50
    ids = [item["id"] for item in page1["items"]]
    assert ids == sorted(ids, reverse=True) and len(_trash(client, fp, token, {"page": 2}).json()["items"]) == 2
    allowed = {"username", "email", "password", "account_status", "recovery_question", "recovery_answer"}
    secrets = [pw1, pw_new, email1, email2, "旧密保答案-秘密", "pbkdf2", a["password"], a["v1"], a["token"], old_web, sha256_hex(old_web)]
    for row in _audits():
        text = json.dumps(row, ensure_ascii=False)
        assert all(secret not in text for secret in secrets) and set(json.loads(row["changed_fields"])) <= allowed
    assert client.get(V1 + "/info").json() == {"service": "gaoshu-ai-study", "version": 1}
    assert client.post(V1 + "/logout", headers=_auth(v1)).json() == {"ok": True}
    _detail(_trash(client, fp, token), "unauthorized", 401)
    assert client.get(V1 + "/users", headers=_auth(v1)).status_code == 401

def test_token_boundaries_and_admin_protection(client):
    a, b = _admin(client, "管理员甲"), _admin(client, "管理员乙")
    fp, token = a["fp"], a["token"]
    sid = _ok(client, fp, token, _p("create", username="边界学生", password="Boundary123!"))[1]["user"]["id"]
    student_token, _ = _register_auto(client, "网页学生", "WebPass123!")
    w_admin = _web(client, a["username"], a["password"])
    assert client.get(V1 + "/users", headers=_h(fp, token)).status_code == 401
    assert client.post(V1 + "/logout", headers=_auth(token)).status_code == 401
    for path in ("/api/auth/me", "/api/account", "/api/admin/overview", "/api/admin/users", "/api/access/status", "/api/taxonomy"):
        assert client.get(path, headers=_auth(token)).status_code == 401
    assert client.post("/api/auth/logout", headers=_auth(token)).status_code == 401
    for tok in (a["v1"], b["v1"], w_admin, student_token):
        _detail(_get(client, fp, tok, sid, expected=401), "unauthorized", 401)
        _detail(_trash(client, fp, tok), "unauthorized", 401)
        _detail(client.post(BASE + "/logout", headers=_h(fp, tok)), "unauthorized", 401)
        _detail(_post(client, fp, tok, _p("disable", user_id=sid, expected_version=1)), "unauthorized", 401)
        _detail(client.post(BASE + "/login", headers={FP: fp, "Authorization": f"Bearer {tok}"}, json={"username": a["username"], "password": a["password"]}), "invalid_request", 422)
    assert client.get(V1 + "/users", headers=_auth(student_token)).status_code == 401
    audit_count = len(_audits())
    for target in (a["id"], b["id"]):
        _detail(_get(client, fp, token, target, expected=403), "forbidden", 403)
        for body in (_p("update", user_id=target, expected_version=1, email="x@example.invalid"),
                     _p("reset_password", user_id=target, expected_version=1, password="Hijack!Pass123"),
                     _p("disable", user_id=target, expected_version=1), _p("enable", user_id=target, expected_version=1),
                     _p("delete", user_id=target, expected_version=1), _p("restore", user_id=target, expected_version=1)):
            _detail(_post(client, fp, token, body), "forbidden", 403)
    assert _row(a["id"])["account_version"] == 1 and _row(b["id"])["account_version"] == 1 and len(_audits()) == audit_count
    _detail(_post(client, fp, token, _p("create", username=b["username"], password="NewStudent123!")), "duplicate_username", 409)
    _detail(_post(client, fp, token, _p("update", user_id=sid, expected_version=1, username=b["username"])), "duplicate_username", 409)
    for extra in ({"is_admin": True}, {"account_status": "disabled"}, {"account_version": 99}, {"deleted_from": "disabled"}):
        _detail(_post(client, fp, token, _p("create", username="伪造学生", password="Forged!123", **extra)), "invalid_request", 422)
    for action in ("create_admin", "promote"):
        _detail(_post(client, fp, token, _p(action, username="伪造学生", password="Forged!123")), "invalid_request", 422)
    for path in (BASE + "/admins", BASE + "/users"):
        assert client.get(path, headers=_h(fp, token)).status_code == 404
    with pytest.raises(ValueError):
        create_admin("管理员丙", _strong())
    assert _scalar("SELECT COUNT(*) FROM users WHERE is_admin = 1") == 2
    assert _scalar("SELECT COUNT(*) FROM users WHERE username = '伪造学生'") == 0
    assert _get(client, fp, token, sid)[1]["version"] == 1 and len(_audits()) == audit_count

def test_idempotency_conflicts_and_concurrency(client):
    a, b = _admin(client, "管理员甲"), _admin(client, "管理员乙")
    fp, token = a["fp"], a["token"]
    rid = str(uuid.uuid4())
    create = _p("create", request_id=rid, reason="新增学生", username="幂等学生", password="Idem!Pass123", email="idem@example.invalid")
    _, first = _ok(client, fp, token, create); sid = first["user"]["id"]
    assert _ok(client, fp, token, create, replayed=True)[1]["user"] == first["user"] and len(_audits()) == 1
    for body in ({**create, "reason": "换原因"}, {**create, "username": "幂等学生二"}, {**create, "password": "Other!Pass123"},
                 {**create, "email": "other@example.invalid"}, _p("disable", request_id=rid, reason=create["reason"], user_id=sid, expected_version=1)):
        _detail(_post(client, fp, token, body), "idempotency_conflict", 409)
    _detail(_post(client, b["fp"], b["token"], create), "idempotency_conflict", 409)
    assert _row(sid)["account_version"] == 1 and len(_audits()) == 1
    update = _p("update", user_id=sid, expected_version=1, username="幂等学生改", reason="改名")
    _ok(client, fp, token, update)
    _detail(_post(client, fp, token, create), "idempotency_conflict", 409)
    _ok(client, fp, token, update, replayed=True)
    reset = _p("reset_password", user_id=sid, expected_version=2, password="Replay!Pass123", reason="重置")
    _, r1 = _ok(client, fp, token, reset); hash1 = _row(sid)["password_hash"]
    assert _ok(client, fp, token, reset, replayed=True)[1]["user"] == r1["user"] and _row(sid)["password_hash"] == hash1
    _detail(_post(client, fp, token, {**reset, "password": "Other!Pass123"}), "idempotency_conflict", 409)
    assert _row(sid)["password_hash"] == hash1
    cid = _ok(client, fp, token, _p("create", username="并发学生", password="Concurrent123!"))[1]["user"]["id"]
    bodies = [_p("update", user_id=cid, expected_version=1, username=f"并发名{i}") for i in (1, 2)]
    results = _concurrent([("POST", BASE + "/actions", _h(fp, token), body) for body in bodies])
    assert sorted(r.status_code for r in results) == [200, 409] and [r.json()["detail"]["code"] for r in results if r.status_code == 409] == ["stale_version"]
    winner = next(body["username"] for body, r in zip(bodies, results) if r.status_code == 200)
    assert _row(cid)["account_version"] == 2 and _row(cid)["username"] == winner
    assert _scalar("SELECT COUNT(*) FROM admin_control_audit WHERE target_id = ? AND action = 'update'", (cid,)) == 1
    bodies = [_p("create", username="并发同名", password="SameName123!") for _ in range(2)]
    results = _concurrent([("POST", BASE + "/actions", _h(fp, token), body) for body in bodies])
    assert sorted(r.status_code for r in results) == [200, 409] and [r.json()["detail"]["code"] for r in results if r.status_code == 409] == ["duplicate_username"]
    assert _scalar("SELECT COUNT(*) FROM users WHERE username = '并发同名'") == 1
    body = _p("create", username="并发同请求", password="SameReq123!")
    results = _concurrent([("POST", BASE + "/actions", _h(fp, token), body) for _ in range(2)])
    datas = [r.json() for r in results]
    assert [r.status_code for r in results] == [200, 200] and sorted(d["replayed"] for d in datas) == [False, True]
    assert datas[0]["user"]["id"] == datas[1]["user"]["id"] and _scalar("SELECT COUNT(*) FROM users WHERE username = '并发同请求'") == 1
    assert _scalar("SELECT COUNT(*) FROM admin_control_audit WHERE request_id = ?", (body["request_id"],)) == 1
    rid_same = str(uuid.uuid4())
    bodies = [_p("create", request_id=rid_same, username=f"并发冲突{i}", password="Conflict123!") for i in (1, 2)]
    results = _concurrent([("POST", BASE + "/actions", _h(fp, token), body) for body in bodies])
    assert sorted(r.status_code for r in results) == [200, 409] and [r.json()["detail"]["code"] for r in results if r.status_code == 409] == ["idempotency_conflict"]
    assert _scalar("SELECT COUNT(*) FROM admin_control_audit WHERE request_id = ?", (rid_same,)) == 1
    assert _scalar("SELECT COUNT(*) FROM users WHERE username LIKE '并发冲突%'") == 1

def test_operator_state_revocation_and_old_tokens(client):
    a, b = _admin(client, "管理员甲"), _admin(client, "管理员乙")
    fp = a["fp"]
    _ok(client, fp, a["token"], _p("create", username="操作学生", password="Operator123!"))
    _x("UPDATE admin_control_sessions SET expires_at = ? WHERE user_id = ?", (_after(-5), a["id"]))
    _detail(_trash(client, fp, a["token"]), "unauthorized", 401)
    assert _trash(client, fp, b["token"]).status_code == 200
    a["token"] = _login(client, fp, a["username"], a["password"])["token"]
    _x("UPDATE admin_directory_sessions SET expires_at = ? WHERE user_id = ?", (_after(-5), a["id"]))
    _detail(_trash(client, fp, a["token"]), "unauthorized", 401)
    _detail(client.post(BASE + "/login", headers={FP: fp}, json={"username": a["username"], "password": a["password"]}), "login_failed", 401)
    assert _trash(client, fp, b["token"]).status_code == 200
    a["v1"] = _v1_login(client, a["username"], a["password"]).json()["token"]
    _detail(_trash(client, fp, a["token"]), "unauthorized", 401)
    a["token"] = _login(client, fp, a["username"], a["password"])["token"]
    _x("UPDATE users SET account_status = 'disabled' WHERE id = ?", (a["id"],))
    _detail(_trash(client, fp, a["token"]), "unauthorized", 401)
    assert client.get(V1 + "/users", headers=_auth(a["v1"])).status_code == 401
    assert _trash(client, fp, b["token"]).status_code == 200
    _x("UPDATE users SET account_status = 'active' WHERE id = ?", (a["id"],))
    a["v1"] = _v1_login(client, a["username"], a["password"]).json()["token"]
    a["token"] = _login(client, fp, a["username"], a["password"])["token"]
    assert client.post(BASE + "/logout", headers=_h(fp, a["token"])).json() == {"ok": True}
    _detail(_trash(client, fp, a["token"]), "unauthorized", 401)
    assert _trash(client, fp, b["token"]).status_code == 200
    a["token"] = _login(client, fp, a["username"], a["password"])["token"]
    rid_b = str(uuid.uuid4())
    _ok(client, b["fp"], b["token"], _p("create", request_id=rid_b, username="乙新增", password="BAdmin123!"))
    assert _audit(rid_b)["actor_id"] == b["id"]
    w_b = _web(client, b["username"], b["password"])
    revoke_admin(b["username"], fallback="test")
    assert _row(b["id"])["is_admin"] == 0 and _row(b["id"])["account_version"] == 2
    for table in ("admin_directory_sessions", "admin_control_sessions"):
        assert _scalar(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (b["id"],)) == 0
    _detail(_v1_login(client, b["username"], b["password"], expected=401), "login_failed", 401)
    _detail(client.post(BASE + "/login", headers={FP: fp}, json={"username": b["username"], "password": b["password"]}), "login_failed", 401)
    assert client.get(V1 + "/users", headers=_auth(b["v1"])).status_code == 401
    _detail(_trash(client, b["fp"], b["token"]), "unauthorized", 401)
    assert client.get("/api/auth/me", headers=_auth(w_b)).status_code == 401
    assert _trash(client, fp, a["token"]).status_code == 200
    w_a = _web(client, a["username"], a["password"])
    new_pw = _strong()
    admin_reset(a["username"], new_pw, admin=True)
    assert client.get(V1 + "/users", headers=_auth(a["v1"])).status_code == 401
    _detail(_trash(client, fp, a["token"]), "unauthorized", 401)
    assert client.get("/api/auth/me", headers=_auth(w_a)).status_code == 401
    for table in ("admin_directory_sessions", "admin_control_sessions"):
        assert _scalar(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (a["id"],)) == 0
    _detail(_v1_login(client, a["username"], a["password"], expected=401), "login_failed", 401)
    _detail(client.post(BASE + "/login", headers={FP: fp}, json={"username": a["username"], "password": a["password"]}), "login_failed", 401)
    a["v1"] = _v1_login(client, a["username"], new_pw).json()["token"]
    a["token"] = _login(client, fp, a["username"], new_pw)["token"]
    assert _trash(client, fp, a["token"]).status_code == 200

def test_student_gate_unchanged_and_admin_created_direct(raw_client):
    payload = {"username": "自注册学生", "password": "GatePass123!", "device_id": str(uuid.uuid4()), "device_name": "回归端"}
    _detail(raw_client.post("/api/auth/register", json=payload), "share_required", 403)
    assert _scalar("SELECT COUNT(*) FROM users WHERE username = '自注册学生'") == 0
    _share_done(raw_client)
    payload.update(recovery_question="旧问题", recovery_answer="旧答案")
    r = raw_client.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.text
    st_token, st_user = r.json()["token"], r.json()["user"]
    status = raw_client.get("/api/access/status", headers=_auth(st_token)).json()
    assert (status["gate_required"], status["share_visits"], status["survey_done"]) == (True, 3, False)
    for path in ("/api/taxonomy", "/api/bank/pool"):
        r = raw_client.get(path, headers=_auth(st_token))
        assert r.status_code == 403 and r.json()["detail"]["code"] == "access_gate"
    a = _admin(raw_client, "流程管理员"); fp, token, v1 = a["fp"], a["token"], a["v1"]
    _, item = _v1_item(raw_client, v1, st_user["id"])
    assert (item["access"], item["gate_required"], item["survey_done"]) == ("pending", True, False)
    answers = {q["id"]: (q.get("options") or ["很好"])[0] for q in raw_client.get("/api/access/status", headers=_auth(st_token)).json()["survey_questions"]}
    r = raw_client.post("/api/access/survey", headers=_auth(st_token), json={"answers": answers})
    assert r.status_code == 200 and r.json()["gate_done"] is True
    assert raw_client.get("/api/taxonomy", headers=_auth(st_token)).status_code == 200
    _, item = _v1_item(raw_client, v1, st_user["id"])
    assert (item["access"], item["survey_done"]) == ("ready", True)
    _, created = _ok(raw_client, fp, token, _p("create", username="直通学生", password="Direct!Pass123"))
    sid = created["user"]["id"]
    for table in ("registration_gates", "share_visits", "questionnaire_responses"):
        assert _scalar(f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (sid,)) == 0
    d_token = _web(raw_client, "直通学生", "Direct!Pass123")
    status = raw_client.get("/api/access/status", headers=_auth(d_token)).json()
    assert (status["gate_required"], status["gate_done"]) == (False, True)
    assert raw_client.get("/api/taxonomy", headers=_auth(d_token)).status_code == 200
    _detail(_post(raw_client, fp, token, _p("create", username="自注册学生", password="Duplicate123!")), "duplicate_username", 409)
    _share_done(raw_client)
    r = raw_client.post("/api/auth/register", json={"username": "直通学生", "password": "NewPass123!", "device_id": str(uuid.uuid4())})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "user_exists"
    _detail(_post(raw_client, fp, token, _p("update", user_id=st_user["id"], expected_version=1, username="直通学生")), "duplicate_username", 409)
    _detail(_post(raw_client, fp, token, _p("update", user_id=sid, expected_version=1, username="自注册学生")), "duplicate_username", 409)

def test_validation_rollback_and_audit_privacy(client):
    a = _admin(client, "管理员甲"); fp, token = a["fp"], a["token"]
    pw = "Valid!Pass1234"
    sid = _ok(client, fp, token, _p("create", username="校验学生", password=pw, email="v@example.invalid"))[1]["user"]["id"]
    assert len(_audits()) == 1
    ok_body = _p("update", user_id=sid, expected_version=1, email="v2@example.invalid", reason="改邮箱")
    invalid = [
        {**_p("create", username="新名字", password="Abcd1234"), "confirmed": False},
        {**_p("create", username="新名字", password="Abcd1234"), "confirmed": 1},
        {**_p("disable", user_id=sid, expected_version=1), "is_admin": True},
        {**_p("create", username="新名字", password="Abcd1234"), "request_id": str(uuid.uuid4()).upper()},
        {**_p("create", username="新名字", password="Abcd1234"), "request_id": uuid.uuid4().hex},
        _p("create", username="新名字", password="Abcd1234", reason="含@原因"),
        _p("create", username="新名字", password="Abcd1234", reason="Bearer abc"),
        _p("create", username="新名字", password="Abcd1234", reason="第一行\n第二行"),
        _p("create", username="新名字", password="Abcd1234", reason="a" * 121),
        _p("create", username="新名字", password="Abcd1234", reason="口令Abcd1234"),
        _p("create", username="新名字", password="Abcd1234", email="a@b"),
        _p("create", username="新名字", password="short77"),
        _p("update", user_id=sid, expected_version=1),
        _p("update", user_id=sid, expected_version=1, email="ok@example.invalid", password="Abcd1234"),
        _p("reset_password", user_id=sid, expected_version=1),
        _p("disable", user_id=sid, expected_version=1, username="额外"),
        _p("enable", user_id=sid, expected_version="1"),
        _p("create_admin", username="新名字", password="Abcd1234"),
    ]
    for body in invalid:
        r = _post(client, fp, token, body)
        _detail(r, "invalid_request", 422); _no_fp(r)
        assert "Abcd1234" not in r.text and "short77" not in r.text
    r = client.post(BASE + "/actions", headers={FP: fp, "Content-Type": "text/plain"}, content=json.dumps(ok_body))
    _detail(r, "invalid_request", 422); assert "v2@example.invalid" not in r.text
    for r in (_post(client, fp, token, ok_body, params={"x": 1}), client.get(f"{BASE}/users/{sid}", headers=_h(fp, token), params={"x": 1}),
              _trash(client, fp, token, {"page": 0}), _trash(client, fp, token, {"page": "abc"}), _trash(client, fp, token, {"foo": 1}),
              client.post(BASE + "/logout", headers=_h(fp, token), json={"x": 1})):
        _detail(r, "invalid_request", 422)
    assert _row(sid)["account_version"] == 1 and len(_audits()) == 1
    r = client.post(BASE + "/actions", headers={**_h(fp, token), "Content-Type": "application/json; charset=utf-8"}, content=json.dumps(ok_body))
    assert r.status_code == 200 and r.json()["user"]["version"] == 2 and len(_audits()) == 2
    _x("UPDATE users SET recovery_question = ?, recovery_answer_hash = ? WHERE id = ?", ("旧密保问题", hash_password("旧密保答案-秘密"), sid))
    web = _web(client, "校验学生", pw)
    def retry(body, unchanged):
        before = len(_audits())
        _fail_trigger()
        try:
            r = _post(client, fp, token, body)
            _detail(r, "instance_unavailable", 503); _no_fp(r)
            assert "audit failure" not in r.text and "Traceback" not in r.text and len(_audits()) == before
            unchanged()
        finally:
            _fail_trigger(drop=True)
        _, result = _ok(client, fp, token, body)
        assert len(_audits()) == before + 1 and result["replayed"] is False
        return result["user"]
    assert retry(_p("create", username="回滚新同学", password="Rollback123!"), lambda: _scalar("SELECT COUNT(*) FROM users WHERE username = '回滚新同学'") == 0)["version"] == 1
    def update_unchanged():
        row = _row(sid)
        assert (row["username"], row["email"], row["account_version"]) == ("校验学生", "v2@example.invalid", 2)
    u = retry(_p("update", user_id=sid, expected_version=2, username="回滚改名", email="roll@example.invalid"), update_unchanged)
    assert (u["username"], u["email_masked"], u["version"]) == ("回滚改名", "***@***", 3)
    web = _web(client, "回滚改名", pw)
    hash_before = _row(sid)["password_hash"]
    def reset_unchanged():
        row = _row(sid)
        assert row["password_hash"] == hash_before and row["account_version"] == 3 and row["recovery_question"] == "旧密保问题"
        assert _scalar("SELECT COUNT(*) FROM sessions WHERE user_id = ? AND revoked = 0", (sid,)) == 1
        assert client.get("/api/auth/me", headers=_auth(web)).status_code == 200
    u = retry(_p("reset_password", user_id=sid, expected_version=3, password="Rollback!Pass9"), reset_unchanged)
    assert u["version"] == 4 and _row(sid)["recovery_question"] is None
    assert _scalar("SELECT COUNT(*) FROM sessions WHERE user_id = ? AND revoked = 0", (sid,)) == 0
    assert client.get("/api/auth/me", headers=_auth(web)).status_code == 401
    def delete_unchanged():
        row = _row(sid)
        assert (row["account_status"], row["deleted_from"], row["account_version"]) == ("active", None, 4)
    u = retry(_p("delete", user_id=sid, expected_version=4), delete_unchanged)
    assert (u["status"], u["restore_status"], u["version"]) == ("deleted", "active", 5)
    def restore_unchanged():
        row = _row(sid)
        assert (row["account_status"], row["deleted_from"], row["account_version"]) == ("deleted", "active", 5)
    u = retry(_p("restore", user_id=sid, expected_version=5), restore_unchanged)
    assert (u["status"], u["restore_status"], u["version"]) == ("active", None, 6)
    allowed = {"username", "email", "password", "account_status", "recovery_question", "recovery_answer"}
    canaries = [pw, "Rollback123!", "Rollback!Pass9", "v@example.invalid", "v2@example.invalid", "roll@example.invalid",
                "旧密保问题", "旧密保答案-秘密", "pbkdf2", a["password"], a["v1"], a["token"], web]
    for row in _audits():
        text = json.dumps(row, ensure_ascii=False)
        fields = json.loads(row["changed_fields"])
        assert all(secret not in text for secret in canaries) and isinstance(fields, list) and fields and set(fields) <= allowed
    assert len(_audits()) == 7
