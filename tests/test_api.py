"""后端冒烟测试：覆盖账号、单设备、找回密码、Key 存储、考点、资料分析、收费与邀请。"""
import io
import uuid


def _register(client, username, **extra):
    payload = {
        "username": username,
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "测试设备",
        "recovery_question": "你小学叫什么？",
        "recovery_answer": "小明",
    }
    payload.update(extra)
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["is_admin"] is False
    return data["token"], payload["device_id"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_and_taxonomy(client):
    assert client.get("/api/health").json()["ok"] is True
    token, _, _ = _register(client, "taxuser")
    r = client.get("/api/taxonomy", headers=_auth(token))
    assert r.status_code == 200
    data = r.json()
    assert len(data["chapters"]) == 7
    assert any(c["title"].startswith("第一章") for c in data["chapters"])
    lectures = data["lectures"]
    assert client.get("/api/lectures", headers=_auth(token)).json()["lectures"] == lectures
    assert [lec["id"] for lec in lectures] == [
        "g01", "g02", "g04", "g05", "g06", "g07", "g08", "g09", "g10", "g11",
    ]
    assert data["stats"]["lectures"] == len(lectures) == 10
    assert all(lec["section_count"] == len(lec["sections"]) for lec in lectures)
    assert data["stats"]["lecture_topics"] == sum(lec["section_count"] for lec in lectures) == 137
    point_id = data["chapters"][0]["sections"][0]["id"]
    assert data.get("pdf_page_count", 0) > 0
    assert data["chapters"][0]["sections"][0]["pdf_page_start"]
    r = client.get("/api/source-page/textbook/16", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    r = client.get(f"/api/points/{point_id}", headers=_auth(token))
    assert r.status_code == 200
    p = r.json()
    assert p["exercise"] and p["exercise"]["total"] > 0
    assert p["knowledge"]
    # 考点阅读以原书扫描页为主：教材/习题页范围 + 拼接图接口
    assert p["scan_pages"]["textbook"] and p["scan_pages"]["exercise"]
    r = client.get(f"/api/points/{point_id}/scan", headers=_auth(token), params={"kind": "textbook"})
    assert r.status_code == 200, r.text
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_lecture_boundaries_and_references(client):
    token, _, _ = _register(client, "lectureuser")
    headers = _auth(token)
    for lecture_id in ("g03", "g12"):
        url = f"/api/lectures/{lecture_id}"
        r = client.get(url, headers=headers)
        assert r.status_code == 404 and r.json()["detail"]["code"] == "no_lecture"
        script = client.post(f"{url}/script", headers=headers, json={"mode": "explain"}).json()
        assert script["content"] == "" and script["ai_used"] is False
        related = client.get("/api/bank/topic", headers=headers, params={"lecture_id": lecture_id}).json()
        assert related["cards"] == [] and related["total"] == 0

    # 被移除的标题仍是原稿的分界；既不能吞掉上一讲末段，也不能拼入通知或结束语。
    for lecture_id, last, excluded in (
        ("g02", "结论：可去间断点", "本课程的配套电子讲义位于置顶评论处"),
        ("g11", "微分算子法", "课程到此结束"),
    ):
        detail = client.get(f"/api/lectures/{lecture_id}", headers=headers).json()
        assert last in detail["content"] and last in detail["sections"][-1]["content"]
        assert excluded not in detail["content"]
        assert all(excluded not in section["content"] for section in detail["sections"])

    # 第三讲仍沿用原稿 g04 和零基小节序号。
    assert client.get("/api/lectures/g04", headers=headers).json()["title"].startswith("第三讲：导数与微分")
    params = {"lecture_id": "g04", "topic_index": 0}
    related = client.get("/api/bank/topic", headers=headers, params=params).json()
    assert related["section_ids"] == ["ch2-s4", "ch2-s3"]
    assert related["total"] == 34 and related["cards"][0]["id"] == "tb-0082"


def test_single_device_login(client):
    token1, device1, _ = _register(client, "devuser")
    r = client.post(
        "/api/auth/login",
        json={"username": "devuser", "password": "pass1234", "device_id": str(uuid.uuid4()), "device_name": "第二台设备"},
    )
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "device_conflict"
    # 强制登录：旧会话失效
    r = client.post(
        "/api/auth/login",
        json={
            "username": "devuser",
            "password": "pass1234",
            "device_id": str(uuid.uuid4()),
            "device_name": "第二台设备",
            "force": True,
        },
    )
    assert r.status_code == 200
    token2 = r.json()["token"]
    assert client.get("/api/auth/me", headers=_auth(token1)).status_code == 401
    assert client.get("/api/auth/me", headers=_auth(token2)).status_code == 200


def test_recovery_and_change_password(client):
    token, _, _ = _register(client, "pwduser", referral_code=None)
    r = client.get("/api/auth/recovery", params={"username": "pwduser"})
    assert r.status_code == 200 and r.json()["question"] == "你小学叫什么？"
    r = client.post(
        "/api/auth/reset_password",
        json={"username": "pwduser", "answer": "错误答案", "new_password": "newpass1"},
    )
    assert r.status_code == 400
    r = client.post(
        "/api/auth/reset_password",
        json={"username": "pwduser", "answer": "小明", "new_password": "newpass1"},
    )
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=_auth(token)).status_code == 401
    r = client.post(
        "/api/auth/login",
        json={"username": "pwduser", "password": "newpass1", "device_id": str(uuid.uuid4())},
    )
    assert r.status_code == 200
    token2 = r.json()["token"]
    r = client.post(
        "/api/auth/change_password",
        headers=_auth(token2),
        json={"old_password": "newpass1", "new_password": "newpass2"},
    )
    assert r.status_code == 200
    # 旧密码不能再登录
    r = client.post(
        "/api/auth/login",
        json={"username": "pwduser", "password": "newpass1", "device_id": str(uuid.uuid4())},
    )
    assert r.status_code == 401
    # 新设备登录时旧会话仍在线 → 单设备冲突，可强制登录
    r = client.post(
        "/api/auth/login",
        json={"username": "pwduser", "password": "newpass2", "device_id": str(uuid.uuid4()), "force": True},
    )
    assert r.status_code == 200


def test_api_key_storage(client, monkeypatch):
    token, _, _ = _register(client, "keyuser")
    monkeypatch.setattr("app.llm.validate_config", lambda cfg: (True, "验证通过"))
    r = client.put(
        "/api/account/key",
        headers=_auth(token),
        json={"provider": "custom", "base_url": "https://example.com/v1", "model": "m1", "api_key": "sk-secret-123456"},
    )
    assert r.status_code == 200, r.text
    info = r.json()["api_key"]
    assert info["has_key"] is True
    assert info["key_masked"].endswith("3456")
    assert "sk-secret-123456" not in r.text
    r = client.post(
        "/api/account/key/validate",
        headers=_auth(token),
        json={"provider": "custom", "base_url": "https://example.com/v1", "model": "m1"},
    )
    assert r.status_code == 200 and r.json()["ok"] is True
    r = client.get("/api/account", headers=_auth(token))
    assert r.json()["api_key"]["provider"] == "custom"


def test_ai_features_offline_fallback(client):
    token, _, _ = _register(client, "aichuser")
    # 未配置 Key：问答、搜题、计划都走离线兜底
    r = client.post("/api/ai/ask", headers=_auth(token), json={"question": "等价无穷小替换怎么用"})
    assert r.status_code == 200 and r.json()["ai_used"] is False
    r = client.post("/api/solve/text", headers=_auth(token), json={"text": "求极限 lim_{x->0} sin x / x"})
    assert r.status_code == 200 and r.json()["exam_points"]
    r = client.post("/api/plans", headers=_auth(token), json={"focus": "极限计算", "section_ids": ["ch1-s3"]})
    assert r.status_code == 200 and r.json()["content"]
    # 速成课
    r = client.get("/api/lectures/g01", headers=_auth(token))
    assert r.status_code == 200 and r.json()["content"]
    r = client.post("/api/lectures/g01/script", headers=_auth(token), json={"mode": "explain"})
    assert r.status_code == 200 and r.json()["content"]
    # 普通用户不能调用视频分镜脚本（仅创作者/管理员可用）
    r = client.post("/api/lectures/g01/script", headers=_auth(token), json={"mode": "video"})
    assert r.status_code == 403


def test_material_upload_offline(client):
    token, _, _ = _register(client, "matuser")
    content = "# 模拟卷\n\n1. 求 lim_{x→0} sin x / x 的值。\n2. 讨论函数在 x=0 处的连续性。\n3. 用洛必达法则求极限。\n"
    files = {"file": ("mock.md", content.encode("utf-8"), "text/markdown")}
    r = client.post("/api/materials", headers=_auth(token), files=files)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["result"]["analysis"]["exam_points"]
    assert data["result"]["analysis"]["cram_plan"]
    mid = data["id"]
    assert client.get("/api/materials", headers=_auth(token)).json()["items"]
    assert client.delete(f"/api/materials/{mid}", headers=_auth(token)).status_code == 200
    # 不支持的类型
    r = client.post("/api/materials", headers=_auth(token), files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400


def test_preflight_checks(client, monkeypatch):
    monkeypatch.setattr("app.preflight._office_status", lambda: ("warn", "离线测试不探测本机 Office"))
    token, _, _ = _register(client, "preflightuser")
    r = client.post("/api/preflight", headers=_auth(token), json={"deep": False})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["deep"] is False and data["items"]
    assert sum(data["summary"].values()) == len(data["items"])
    ids = {it["id"] for it in data["items"]}
    assert {"account", "api_key", "bank", "kb", "ocr", "pdf_generation"} <= ids
    assert next(it for it in data["items"] if it["id"] == "account")["status"] == "ok"
    assert next(it for it in data["items"] if it["id"] == "api_key")["status"] == "fail"
    assert next(it for it in data["items"] if it["id"] == "data_dir")["status"] == "ok"


def test_voice_route_uses_only_isolated_model_and_synthetic_audio(client, tmp_path, monkeypatch):
    import sys
    import wave
    from types import SimpleNamespace

    from app.routers import voice

    assert voice._model_dir() == tmp_path / "voice-model"
    token, _, _ = _register(client, "voice_student")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(320))
    files = {"audio": ("silence.wav", buf.getvalue(), "audio/wav")}
    path = "/api/voice/transcribe"
    assert client.post(path, files=files).status_code == 401
    monkeypatch.setitem(sys.modules, "vosk", None)
    unavailable = client.post(path, headers=_auth(token), files=files)
    assert unavailable.status_code == 503 and unavailable.json()["detail"]["code"] == "voice_unavailable"

    class FakeRecognizer:
        def __init__(self, model, rate):
            assert model is voice._MODEL and rate == 16000

        def AcceptWaveform(self, frames):
            assert frames == bytes(320)

        def FinalResult(self):
            return '{"text": "测 试"}'

    monkeypatch.setattr(voice, "_MODEL", object())
    monkeypatch.setitem(sys.modules, "vosk", SimpleNamespace(KaldiRecognizer=FakeRecognizer))
    r = client.post(path, headers=_auth(token), files=files)
    assert r.status_code == 200 and r.json() == {"text": "测试"}


def test_billing_closed_and_feedback_history_readonly(client, admin_login):
    from app.db import connect

    admin_token, _ = admin_login("admin_flow")
    token, _, user = _register(client, "buyer")
    headers = _auth(token)

    # 本体永久免费：套餐列表兼容返回空数组，新用户无到期、无折扣。
    r = client.get("/api/billing/plans", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["plans"] == []
    assert data["user"]["is_admin"] is False
    assert data["user"]["plan"] == "forever"
    assert data["user"]["plan_expires_at"] is None
    assert data["user"]["discount_percent"] == 0
    assert data["user"]["is_active"] is True
    assert data["growth"]["share_required"] == 3
    assert data["growth"]["gate_required"] is True
    assert data["growth"]["gate_done"] is True

    # 旧收费写接口：未登录 401；管理员沿用 admin_billing 403；普通用户 410，不产生订单/兑换记录。
    writes = (
        ("/api/billing/order", {"plan_id": "month"}),
        ("/api/billing/redeem", {"code": "OLDCODE"}),
    )
    for path, payload in writes:
        r = client.post(path, json=payload)
        assert r.status_code == 401, (path, r.text)
        r = client.post(path, headers=_auth(admin_token), json=payload)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "admin_billing"
        r = client.post(path, headers=headers, json=payload)
        assert r.status_code == 410, (path, r.text)
        assert r.json()["detail"]["code"] == "billing_closed"

    # 旧管理员收费写入口：未登录 401、普通用户 403、管理员 410，且无任何写入。
    admin_writes = (
        ("/api/admin/orders/1/paid", None),
        ("/api/admin/codes", {"kind": "days", "value": 7, "max_uses": 2, "note": "test"}),
        (f"/api/admin/users/{user['id']}/grant", {"days": 7, "discount_percent": 15}),
        (f"/api/admin/users/{user['id']}/to-normal", None),
        ("/api/admin/test-users/convert", None),
    )
    for path, payload in admin_writes:
        kwargs = {} if payload is None else {"json": payload}
        r = client.post(path, **kwargs)
        assert r.status_code == 401, (path, r.text)
        r = client.post(path, headers=headers, **kwargs)
        assert r.status_code == 403, (path, r.text)
        r = client.post(path, headers=_auth(admin_token), **kwargs)
        assert r.status_code == 410, (path, r.text)
        assert r.json()["detail"]["code"] == "billing_closed"

    # 历史只读端点保留。
    assert client.get("/api/billing/orders", headers=headers).json() == {"orders": []}
    referral = client.get("/api/billing/referral", headers=headers).json()
    assert referral["referral_code"] == user["referral_code"] and referral["invited"] == []
    assert client.get("/api/admin/orders", headers=_auth(admin_token)).json() == {"orders": []}
    assert client.get("/api/admin/codes", headers=_auth(admin_token)).json() == {"codes": []}

    # 反馈保留提交与审核，但采纳不再发折扣或永久免费。
    r = client.post("/api/feedback", headers=headers, json={"content": "建议增加错题本"})
    assert r.status_code == 200
    fb = client.get("/api/admin/feedback", headers=_auth(admin_token)).json()["items"][0]
    r = client.post(
        f"/api/admin/feedback/{fb['id']}/decision",
        headers=_auth(admin_token),
        json={"accept": True},
    )
    assert r.status_code == 200, r.text
    accepted = client.get("/api/admin/feedback?status=accepted", headers=_auth(admin_token)).json()["items"]
    assert accepted and accepted[0]["reward_percent"] == 0 and accepted[0]["status"] == "accepted"
    me = client.get("/api/account", headers=headers).json()["user"]
    assert me["plan"] == "forever" and me["plan_expires_at"] is None and me["discount_percent"] == 0

    # 邀请码不再给新用户欢迎折扣，也不为邀请人建历史奖励关系。
    ref_token, _, ref_user = _register(client, "invited1", referral_code=user["referral_code"])
    assert ref_user["plan"] == "forever" and ref_user["discount_percent"] == 0
    inviter = client.get("/api/account", headers=headers).json()["user"]
    assert inviter["discount_percent"] == 0
    assert client.get("/api/billing/orders", headers=_auth(ref_token)).json() == {"orders": []}
    with connect() as conn:
        assert not conn.execute("SELECT 1 FROM orders").fetchone()
        assert not conn.execute("SELECT 1 FROM redeem_codes").fetchone()
        assert not conn.execute("SELECT 1 FROM redemptions").fetchone()
        assert not conn.execute("SELECT 1 FROM referrals").fetchone()


def test_admin_permission(client):
    token, _, _ = _register(client, "plainuser")
    r = client.get("/api/admin/overview", headers=_auth(token))
    assert r.status_code == 403
