"""使用前门槛：必须分享给 3 位访客并填写简单问卷。"""
import uuid
from contextlib import closing

from app.db import connect
from app.security import hash_password


def _register(client, username, **extra):
    payload = {
        "username": username,
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "门槛测试设备",
        "recovery_question": "问题",
        "recovery_answer": "答案",
    }
    payload.update(extra)
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _survey_answers(status):
    return {q["id"]: (q.get("options") or ["很好"])[0] for q in status["survey_questions"]}


def test_access_gate_requires_share_and_survey(client, monkeypatch, admin_login):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    token, user = _register(client, "gateuser_" + uuid.uuid4().hex[:8])
    assert user["plan"] == "test" and user["is_admin"] is False
    headers = _auth(token)

    # 未完成门槛：正常内容入口被锁，但门槛状态页可用
    r = client.get("/api/taxonomy", headers=headers)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "access_gate"
    status = client.get("/api/access/status", headers=headers).json()
    assert status["gate_required"] is True and status["gate_done"] is False
    assert status["gate_enabled"] is True
    assert status["share_required"] == 3
    assert status["share_visits"] == 0 and status["share_done"] is False
    assert status["survey_done"] is False
    assert status["survey_questions"]
    assert any(
        q["id"] == "usage_mode" and "期末临时抱佛脚" in (q.get("options") or [])
        for q in status["survey_questions"]
    )

    # 只填问卷还不能解锁
    answers = _survey_answers(status)
    answers["improve"] = "日常复习-只供门槛校验"
    r = client.post("/api/access/survey", headers=headers, json={"answers": answers})
    assert r.status_code == 200, r.text
    status = client.get("/api/access/status", headers=headers).json()
    assert status["survey_done"] is True and status["gate_done"] is False
    assert client.get("/api/taxonomy", headers=headers).status_code == 403

    # 普通分享流程：未配置外部问卷链接时跳到产品介绍页；同一访客 cookie 不重复计数
    code = user["referral_code"]
    client.cookies.clear()
    r = client.get(f"/s/{code}", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/intro"
    assert r.cookies.get("gs_share_visitor")
    assert client.get("/api/access/status", headers=headers).json()["share_visits"] == 1
    r = client.get(f"/s/{code}", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/intro"
    assert client.get("/api/access/status", headers=headers).json()["share_visits"] == 1
    intro = client.get("/intro")
    assert intro.status_code == 200 and intro.headers["content-type"].startswith("text/html")
    assert "高数 AI 学习包" in intro.text

    # 另外 2 个不同访客打开专属链接后才完成转发任务（共 3 个独立访客）
    for _ in range(2):
        client.cookies.clear()
        r = client.get(f"/s/{code}", follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == "/intro"
    status = client.get("/api/access/status", headers=headers).json()
    assert status["share_visits"] == 3 and status["share_done"] is True
    assert status["survey_done"] is True and status["gate_done"] is True
    r = client.get("/api/taxonomy", headers=headers)
    assert r.status_code == 200, r.text

    # 另建独立专用管理员（真实建号 + 真实登录）查看问卷回复；普通账号不能查看
    admin_token, admin = admin_login("gate_admin")
    assert admin["id"] != user["id"]
    assert admin["is_admin"] is True and admin["plan"] == "admin"
    r = client.get("/api/admin/surveys", headers=_auth(admin_token))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    mine = [item for item in items if item["user_id"] == user["id"]]
    assert len(mine) == 1
    assert mine[0]["username"] == user["username"]
    assert mine[0]["answers"]["usage_mode"] == answers["usage_mode"]
    assert mine[0]["answers"]["improve"] == "日常复习-只供门槛校验"
    assert client.get("/api/admin/surveys", headers=headers).status_code == 403


def test_admin_exempt_from_gate_and_historical_rows_hidden(client, monkeypatch, admin_login):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    admin_token, admin = admin_login("gate_owner")
    headers = _auth(admin_token)

    # 管理员免做门槛、免分享，且不暴露分享链接
    status = client.get("/api/access/status", headers=headers).json()
    assert status["is_admin"] is True
    assert status["gate_required"] is False and status["gate_done"] is True
    assert status["gate_enabled"] is True
    assert status["share_link"] == "" and "share_code" not in status
    assert status["share_visits"] == 0 and status["share_done"] is False
    assert status["survey_done"] is False
    assert client.get("/api/taxonomy", headers=headers).status_code == 200

    # 禁止管理员提交问卷，不产生问卷记录
    r = client.post(
        "/api/access/survey",
        headers=headers,
        json={"answers": {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习", "improve": "不应写入"}},
    )
    assert r.status_code == 403, r.text
    assert r.json()["detail"] == {
        "code": "admin_not_allowed",
        "message": "管理员账号无需填写使用前问卷",
    }
    assert client.get("/api/admin/surveys", headers=headers).json()["items"] == []

    # 在临时副本制造历史遗留状态：旧联系人字段、旧套餐与旧分享码、历史问卷和访问记录
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE users SET email = ?, recovery_question = ?, recovery_answer_hash = ?, "
            "referral_code = ?, plan = ?, plan_expires_at = ? WHERE id = ?",
            (
                "owner@example.invalid",
                "旧问题",
                hash_password("旧答案"),
                "LEGACYADMIN",
                "trial",
                "2000-01-01T00:00:00+00:00",
                admin["id"],
            ),
        )
        conn.execute(
            "INSERT INTO questionnaire_responses (user_id, answers_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (
                admin["id"],
                '{"source": "其他", "purpose": "期末", "improve": "历史只读"}',
                "2025-01-01T00:00:00+00:00",
                "2025-01-01T00:00:00+00:00",
            ),
        )
        conn.execute(
            "INSERT INTO share_visits (user_id, visitor_token, created_at) VALUES (?, ?, ?)",
            (admin["id"], "legacy-visitor", "2025-01-01T00:00:00+00:00"),
        )

    # 历史管理员仍免做、进度清零、无分享链接；历史问卷记录被过滤而不是显示身份或匿名占位
    status = client.get("/api/access/status", headers=headers).json()
    assert status["is_admin"] is True and status["gate_required"] is False
    assert status["share_visits"] == 0 and status["survey_done"] is False
    assert status["share_link"] == "" and "share_code" not in status
    items = client.get("/api/admin/surveys", headers=headers).json()["items"]
    assert items == []
    overview = client.get("/api/admin/overview", headers=headers).json()
    assert overview["users"] == overview["questionnaire_responses"] == 0

    # 管理员旧分享码固定 404，不发 cookie、不新增访问
    client.cookies.clear()
    r = client.get("/s/LEGACYADMIN", follow_redirects=False)
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "no_share"
    assert "gs_share_visitor" not in r.cookies
    with closing(connect()) as conn:
        extra = conn.execute(
            "SELECT COUNT(*) FROM share_visits WHERE user_id = ? AND visitor_token <> 'legacy-visitor'",
            (admin["id"],),
        ).fetchone()[0]
        assert extra == 0

    # 历史管理员的密保字段也不能用于公开找回或重置
    query = client.get("/api/auth/recovery", params={"username": admin["username"]})
    assert query.status_code == 404 and query.json()["detail"]["code"] == "no_recovery"
    reset = client.post(
        "/api/auth/reset_password",
        json={"username": admin["username"], "answer": "旧答案", "new_password": "Newpass1"},
    )
    assert reset.status_code == 404 and reset.json()["detail"]["code"] == "no_recovery"

    # 收费/成长状态同样不暴露管理员分享码和历史进度
    billing = client.get("/api/billing/plans", headers=headers)
    assert billing.status_code == 200, billing.text
    data = billing.json()
    assert data["user"]["is_admin"] is True and data["user"]["referral_code"] is None
    assert data["growth"]["is_admin"] is True and data["growth"]["is_active"] is True
    assert data["growth"]["share_code"] is None and data["growth"]["share_link"] is None
    assert data["growth"]["share_visits"] == 0


def test_survey_requires_valid_choices_and_accepts_no_suggestion(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    token, _ = _register(client, "survey_choice")
    headers = _auth(token)
    status = client.get("/api/access/status", headers=headers).json()
    questions = status["survey_questions"]
    assert [q["id"] for q in questions if q["required"]] == ["source", "purpose", "usage_mode"]
    assert questions[-1]["id"] == "improve" and questions[-1]["required"] is False
    assert questions[-1]["label"] == "希望它会有什么功能"
    valid = {"source": "其他", "purpose": "期末", "usage_mode": "长期高数学习"}
    for key in valid:
        missing = {k: v for k, v in valid.items() if k != key}
        for answers in (missing, {**valid, key: "  "}, {**valid, key: "无此选项"}):
            r = client.post("/api/access/survey", headers=headers, json={"answers": answers})
            assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_survey"
            assert client.get("/api/access/status", headers=headers).json()["survey_done"] is False
    r = client.post("/api/access/survey", headers=headers, json={"answers": valid})
    assert r.status_code == 200 and r.json()["survey_done"] is True
    assert r.json()["gate_done"] is False


def test_public_preview_is_not_a_survey_submission_or_share(client, monkeypatch):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    token, _ = _register(client, "survey_preview")
    r = client.get("/share-form-preview", follow_redirects=False)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "gs_share_visitor" not in r.cookies
    assert all(f'name="{field}"' in r.text for field in ("source", "purpose", "usage_mode", "improve"))
    assert "期末临时抱佛脚" in r.text and "长期高数学习" in r.text
    assert "希望它会有什么功能" in r.text
    assert client.post("/share-form-preview", json={}).status_code == 405
    status = client.get("/api/access/status", headers=_auth(token)).json()
    assert status["share_visits"] == 0 and status["survey_done"] is False
    assert status["gate_done"] is False


def test_historical_student_survey_without_usage_mode_retains_progress(client, monkeypatch, admin_login):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "1")
    token, user = _register(client, "old_survey")
    headers = _auth(token)
    with closing(connect()) as conn, conn:
        conn.execute(
            "INSERT INTO questionnaire_responses (user_id, answers_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (user["id"], '{"source":"其他","purpose":"期末","improve":"旧回答"}',
             "2025-01-01T00:00:00+00:00", "2025-01-01T00:00:00+00:00"),
        )
    status = client.get("/api/access/status", headers=headers).json()
    assert status["survey_done"] is True and status["gate_done"] is False
    for _ in range(3):
        client.cookies.clear()
        assert client.get(f"/s/{user['referral_code']}", follow_redirects=False).status_code == 302
    assert client.get("/api/access/status", headers=headers).json()["gate_done"] is True
    assert client.get("/api/taxonomy", headers=headers).status_code == 200
    admin_token, _ = admin_login("survey_reader")
    rows = client.get("/api/admin/surveys", headers=_auth(admin_token)).json()["items"]
    assert len(rows) == 1 and rows[0]["user_id"] == user["id"]
    assert rows[0]["answers"] == {"source": "其他", "purpose": "期末", "improve": "旧回答"}
