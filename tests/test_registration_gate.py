"""注册前分享门槛：匿名凭证、3 位独立访客、单次消费与转移、过期和并发。"""
import threading
import uuid
from contextlib import closing
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app import config
from app.db import connect
from app.main import app

API_BASE = "https://testserver"
REG_COOKIE = "gs_registration"


def _browser():
    return TestClient(app, base_url=API_BASE)


def _payload(username, **extra):
    payload = {
        "username": username,
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "注册门槛测试设备",
        "recovery_question": "问题",
        "recovery_answer": "答案",
    }
    payload.update(extra)
    return payload


def _join_path(share_link):
    path = urlsplit(share_link).path
    assert path.startswith("/join/"), share_link
    return path


def _code(share_link):
    return _join_path(share_link).split("/join/", 1)[1]


def _visit(share_link):
    visitor = _browser()
    try:
        r = visitor.get(_join_path(share_link), follow_redirects=False)
        assert r.status_code == 302, r.text
        return r
    finally:
        visitor.close()


def _three_visitors(share_link):
    for _ in range(3):
        _visit(share_link)


def _start(client):
    r = client.post("/api/auth/registration/start")
    assert r.status_code == 200, r.text
    data = r.json()
    assert set(data) == {"share_link", "share_visits", "share_required", "share_done", "expires_at"}
    assert data["share_required"] == 3
    assert data["expires_at"]
    return r, data


def _status(client):
    return client.get("/api/auth/registration/status")


def _register(client, username, **extra):
    return client.post("/api/auth/register", json=_payload(username, **extra))


def _complete(client, username, **extra):
    _, data = _start(client)
    _three_visitors(data["share_link"])
    r = _register(client, username, **extra)
    assert r.status_code == 200, r.text
    return data, r.json()


def test_start_resumes_private_cookie_and_status_requires_credential(raw_client):
    # 没有私有凭证：状态 410，注册 403 share_required（即使没有成功发起过注册）
    r = _status(raw_client)
    assert r.status_code == 410
    assert r.json()["detail"]["code"] == "registration_expired"
    r = _register(raw_client, "no_credential_user")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "share_required"
    forged = raw_client.get(
        "/api/auth/registration/status", headers={"Cookie": f"{REG_COOKIE}=forged-token"}
    )
    assert forged.status_code == 410

    first = raw_client.post("/api/auth/registration/start")
    assert first.status_code == 200, first.text
    data = first.json()
    assert set(data) == {"share_link", "share_visits", "share_required", "share_done", "expires_at"}
    assert data["share_required"] == 3 and data["share_visits"] == 0 and data["share_done"] is False
    assert data["share_link"].startswith("/join/")
    cookie_header = first.headers.get("set-cookie", "")
    assert f"{REG_COOKIE}=" in cookie_header
    assert "httponly" in cookie_header.lower()
    assert first.headers.get("cache-control") == "no-store"
    assert raw_client.get("/api/auth/registration/status").headers.get("cache-control") == "no-store"
    assert forged.headers.get("cache-control") == "no-store"
    token = first.cookies.get(REG_COOKIE)
    assert token and len(token) >= 32
    # 响应 JSON 不暴露私密凭证，也不是可猜测的短码
    assert token not in first.text
    code = _code(data["share_link"])
    assert code not in (token,) and len(code) >= 12

    # 重复 start 恢复同一凭证与分享码，不重置进度
    second = raw_client.post("/api/auth/registration/start")
    assert second.status_code == 200
    assert second.json()["share_link"] == data["share_link"]
    assert second.cookies.get(REG_COOKIE) == token
    status = _status(raw_client)
    assert status.status_code == 200
    assert status.json() == data


def test_share_progress_0_to_3_with_self_and_duplicate_visits(raw_client):
    _, data = _start(raw_client)
    code = _code(data["share_link"])
    join_path = f"/join/{code}"

    # 本人浏览器打开自己的分享链接：302 但不计数
    r = raw_client.get(join_path, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/intro"
    assert _status(raw_client).json()["share_visits"] == 0

    # 同一访客重复打开只计一次
    visitor1 = _browser()
    try:
        first_visit = visitor1.get(join_path, follow_redirects=False)
        assert first_visit.status_code == 302 and first_visit.headers["location"] == "/intro"
        assert first_visit.headers.get("cache-control") == "no-store"
        visitor_cookie = first_visit.headers.get("set-cookie", "").lower()
        assert "gs_share_visitor=" in visitor_cookie
        assert "httponly" in visitor_cookie and "secure" in visitor_cookie
        r = visitor1.get(join_path, follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == "/intro"
        assert _status(raw_client).json()["share_visits"] == 1
    finally:
        visitor1.close()

    _visit(data["share_link"])
    status = _status(raw_client).json()
    assert status["share_visits"] == 2 and status["share_done"] is False
    # 未满 3 人不能注册，失败不消费已有进度
    r = _register(raw_client, "too_early_user")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "share_required"
    assert _status(raw_client).json()["share_visits"] == 2
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users WHERE username = 'too_early_user'").fetchone()[0] == 0

    _visit(data["share_link"])
    status = _status(raw_client).json()
    assert status["share_visits"] == 3 and status["share_done"] is True
    # 满 3 人后更多访客不会让计数超出上限
    _visit(data["share_link"])
    assert _status(raw_client).json()["share_visits"] == 3
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 3

    r = _register(raw_client, "just_enough_user")
    assert r.status_code == 200, r.text


def test_borrowed_link_and_visitor_without_credential_get_no_progress(raw_client):
    _, a = _start(raw_client)
    code_a = _code(a["share_link"])
    other = _browser()
    visitor = _browser()
    try:
        _, b = _start(other)
        code_b = _code(b["share_link"])
        # 访客打开 A 的链接：A 计数，但访客自己没有注册凭证或进度
        for _ in range(2):
            assert visitor.get(f"/join/{code_a}", follow_redirects=False).status_code == 302
        assert _status(visitor).status_code == 410
        assert _register(visitor, "visitor_no_credential").status_code == 403
        assert _status(raw_client).json()["share_visits"] == 1
        assert _status(other).json()["share_visits"] == 0
        # B 的凭证打开 A 的链接，只会作为新访客计入 A，不会推进 B 自己
        assert other.get(f"/join/{code_a}", follow_redirects=False).status_code == 302
        assert _status(raw_client).json()["share_visits"] == 2
        assert _status(other).json()["share_visits"] == 0
        assert other.get(f"/join/{code_b}", follow_redirects=False).status_code == 302  # 自访不计
        assert _status(other).json()["share_visits"] == 0
        r = _register(other, "borrower")
        assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
        # 旧邀请分享链接 /s/ 与注册前门槛无关，不推进任何人的注册进度
        # 用已注册账号的分享码验证旧链接不提供匿名注册证明（另起独立浏览器完成注册）
        owner = _browser()
        try:
            _, owner_reg = _complete(owner, "legacy_link_owner")
            old_code = owner_reg["user"]["referral_code"]
        finally:
            owner.close()
        visitor.get(f"/s/{old_code}", follow_redirects=False)
        assert _status(visitor).status_code == 410
        assert _status(raw_client).json()["share_visits"] == 2
    finally:
        other.close()
        visitor.close()


def test_expired_credential_is_rejected_cleaned_and_never_creates_account(raw_client):
    started, data = _start(raw_client)
    code = _code(data["share_link"])
    token = started.cookies.get(REG_COOKIE)
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE registration_shares SET expires_at = '2000-01-01T00:00:00+00:00' WHERE share_code = ?",
            (code,),
        )
    r = _status(raw_client)
    assert r.status_code == 410 and r.json()["detail"]["code"] == "registration_expired"
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM registration_shares").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 0
    # 过期后公开链接为 404 no_share；过期后注册一律 403 share_required
    visitor = _browser()
    try:
        r = visitor.get(f"/join/{code}", follow_redirects=False)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "no_share"
    finally:
        visitor.close()
    r = raw_client.post(
        "/api/auth/register",
        json=_payload("expired_user"),
        headers={"Cookie": f"{REG_COOKIE}={token}"},
    )
    assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0

    # 已满 3 人后过期也同样不能注册，且不产生半写入
    browser = _browser()
    try:
        started2, data2 = _start(browser)
        _three_visitors(data2["share_link"])
        code2 = _code(data2["share_link"])
        token2 = started2.cookies.get(REG_COOKIE)
        assert _status(browser).json()["share_done"] is True
        with closing(connect()) as conn, conn:
            conn.execute(
                "UPDATE registration_shares SET expires_at = '2000-01-01T00:00:00+00:00' WHERE share_code = ?",
                (code2,),
            )
        r = _register(browser, "expired_complete_user")
        assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
        replay = _browser()
        try:
            r = replay.post(
                "/api/auth/register",
                json=_payload("expired_complete_user"),
                headers={"Cookie": f"{REG_COOKIE}={token2}"},
            )
            assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
        finally:
            replay.close()
        with closing(connect()) as conn:
            assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM share_visits").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM registration_gates").fetchone()[0] == 0
        # 过期凭证再次查询状态返回 410，并清理过期行及访客记录
        assert _status(browser).status_code == 410
        with closing(connect()) as conn:
            assert conn.execute("SELECT COUNT(*) FROM registration_shares").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 0
    finally:
        browser.close()


def test_complete_registration_creates_forever_user_and_transfers_exactly_three_visits(raw_client):
    started, data = _start(raw_client)
    token = started.cookies.get(REG_COOKIE)
    _three_visitors(data["share_link"])
    with closing(connect()) as conn:
        before = [
            (row["visitor_token"], row["created_at"])
            for row in conn.execute(
                "SELECT visitor_token, created_at FROM registration_share_visits ORDER BY id"
            ).fetchall()
        ]
    assert len(before) == 3
    assert all(len(tok) == 64 and all(ch in "0123456789abcdef" for ch in tok) for tok, _ in before)
    r = _register(raw_client, "fresh_forever_user")
    assert r.status_code == 200, r.text
    assert r.headers.get("cache-control") == "no-store"
    registered = r.json()
    user = registered["user"]
    assert user["is_admin"] is False
    assert user["plan"] == "forever" and user["plan_expires_at"] is None
    assert user["discount_percent"] == 0 and user["is_active"] is True
    # 注册成功清理私密 Cookie，不能再次用于注册
    assert REG_COOKIE not in raw_client.cookies
    assert _status(raw_client).status_code == 410
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        assert row["plan"] == "forever" and row["plan_expires_at"] is None
        assert row["discount_percent"] == 0 and row["referred_by"] is None
        visits = conn.execute(
            "SELECT visitor_token, created_at FROM share_visits WHERE user_id = ? ORDER BY id",
            (user["id"],),
        ).fetchall()
        assert [(v["visitor_token"], v["created_at"]) for v in visits] == before
        assert conn.execute(
            "SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (user["id"],)
        ).fetchone()[0] == 3
        gate = conn.execute(
            "SELECT public_code FROM registration_gates WHERE user_id = ?", (user["id"],)
        ).fetchone()
        assert gate is not None and gate["public_code"] == _code(data["share_link"])
        assert conn.execute("SELECT COUNT(*) FROM registration_shares").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 0
    assert token not in r.text
    # 已消费的公开分享链接仍静态跳到落地页，不计数、不写库。
    visitor = _browser()
    try:
        consumed = visitor.get(f"/join/{_code(data['share_link'])}", follow_redirects=False)
        assert consumed.status_code == 302 and consumed.headers["location"] == "/intro"
        assert consumed.headers.get("cache-control") == "no-store"
    finally:
        visitor.close()
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (user["id"],)).fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM registration_shares").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 0


def test_duplicate_username_rolls_back_and_credential_remains_usable(raw_client):
    first = _browser()
    try:
        _, first_reg = _complete(first, "taken_username")
        first_user = first_reg["user"]
    finally:
        first.close()
    second = _browser()
    try:
        started, data = _start(second)
        code = _code(data["share_link"])
        _three_visitors(data["share_link"])
        r = _register(second, "taken_username")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "user_exists"
        with closing(connect()) as conn:
            assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
            # 失败事务回滚：凭证与 3 份访客记录仍保留，未重复转移
            assert conn.execute(
                "SELECT COUNT(*) FROM registration_shares WHERE share_code = ?", (code,)
            ).fetchone()[0] == 1
            assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 3
            assert conn.execute(
                "SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (first_user["id"],)
            ).fetchone()[0] == 3
            assert conn.execute("SELECT COUNT(*) FROM registration_gates").fetchone()[0] == 1
        # 同一凭证换用户名可继续完成注册
        r = _register(second, "renamed_username")
        assert r.status_code == 200, r.text
        second_user = r.json()["user"]
        assert second_user["id"] != first_user["id"] and second_user["plan"] == "forever"
        with closing(connect()) as conn:
            assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2
            assert conn.execute("SELECT COUNT(*) FROM registration_shares").fetchone()[0] == 0
            assert conn.execute("SELECT COUNT(*) FROM registration_share_visits").fetchone()[0] == 0
            for uid in (first_user["id"], second_user["id"]):
                assert conn.execute(
                    "SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (uid,)
                ).fetchone()[0] == 3
            assert conn.execute("SELECT COUNT(*) FROM registration_gates").fetchone()[0] == 2
            assert conn.execute("SELECT COUNT(*) FROM share_visits").fetchone()[0] == 6
    finally:
        second.close()


def test_single_use_replay_is_rejected(raw_client):
    started, data = _start(raw_client)
    token = started.cookies.get(REG_COOKIE)
    _three_visitors(data["share_link"])
    r = _register(raw_client, "single_use_user")
    assert r.status_code == 200, r.text
    replay = _browser()
    try:
        r = replay.post(
            "/api/auth/register",
            json=_payload("replayed_user"),
            headers={"Cookie": f"{REG_COOKIE}={token}"},
        )
        assert r.status_code == 403 and r.json()["detail"]["code"] == "share_required"
    finally:
        replay.close()
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM share_visits").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM registration_gates").fetchone()[0] == 1


def test_concurrent_registration_with_same_credential_creates_one_account(raw_client):
    started, data = _start(raw_client)
    token = started.cookies.get(REG_COOKIE)
    _three_visitors(data["share_link"])
    barrier = threading.Barrier(2)
    results = []
    lock = threading.Lock()

    def worker(username):
        c = _browser()
        try:
            barrier.wait(timeout=10)
            r = c.post(
                "/api/auth/register",
                json=_payload(username),
                headers={"Cookie": f"{REG_COOKIE}={token}"},
            )
            with lock:
                results.append((r.status_code, r.json()))
        finally:
            c.close()

    threads = [threading.Thread(target=worker, args=(name,)) for name in ("race_user_a", "race_user_b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert all(not thread.is_alive() for thread in threads)
    statuses = sorted(code for code, _ in results)
    assert statuses == [200, 403], results
    rejected = next(body for code, body in results if code == 403)
    assert rejected["detail"]["code"] == "share_required"
    with closing(connect()) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM share_visits").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM registration_gates").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM registration_shares").fetchone()[0] == 0


def test_referral_code_and_forged_fields_do_not_grant_discount_or_role(raw_client):
    referrer_client = _browser()
    try:
        _, referrer_reg = _complete(referrer_client, "referrer_account")
        referrer = referrer_reg["user"]
    finally:
        referrer_client.close()
    ref_code = referrer["referral_code"]
    assert ref_code
    _start(raw_client)
    with closing(connect()) as conn:
        code = conn.execute("SELECT share_code FROM registration_shares").fetchone()[0]
    _three_visitors(f"/join/{code}")
    r = _register(
        raw_client,
        "invited_free_user",
        referral_code=ref_code,
        discount_percent=80,
        plan="admin",
        is_admin=True,
    )
    assert r.status_code == 200, r.text
    user = r.json()["user"]
    assert user["is_admin"] is False and user["plan"] == "forever"
    assert user["plan_expires_at"] is None and user["discount_percent"] == 0
    assert user["referral_code"] != ref_code
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        assert row["referred_by"] is None and row["discount_percent"] == 0
        assert row["is_admin"] == 0 and row["plan"] == "forever" and row["plan_expires_at"] is None
        assert conn.execute("SELECT COUNT(*) FROM referrals").fetchone()[0] == 0
        old = conn.execute("SELECT discount_percent, plan FROM users WHERE id = ?", (referrer["id"],)).fetchone()
        assert old["discount_percent"] == 0
        assert conn.execute("SELECT COUNT(*) FROM share_visits WHERE user_id = ?", (referrer["id"],)).fetchone()[0] == 3


def test_public_base_url_controls_share_link_but_not_credential(raw_client):
    _, data = _start(raw_client)
    assert data["share_link"].startswith("/join/")
    pricing = config.load_pricing()
    pricing["growth"]["public_base_url"] = "https://public.example.test/"
    config.save_pricing(pricing)
    browser = _browser()
    try:
        started, configured = _start(browser)
        code = _code(configured["share_link"])
        assert configured["share_link"] == f"https://public.example.test/join/{code}"
        # 分享链接可以指向公开根地址；计数仍按同码在本服务完成
        _three_visitors(configured["share_link"])
        r = _register(browser, "configured_base_user")
        assert r.status_code == 200, r.text
        assert r.json()["user"]["plan"] == "forever"
    finally:
        browser.close()
