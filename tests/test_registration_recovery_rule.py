"""注册时密保问题和 QQ 邮箱至少填写一项。"""
import uuid


def _payload(**extra):
    data = {
        "username": "rule_" + uuid.uuid4().hex[:8],
        "password": "pass1234",
        "device_id": str(uuid.uuid4()),
        "device_name": "rule-test",
    }
    data.update(extra)
    return data


def test_register_requires_recovery_or_email(client):
    r = client.post("/api/auth/register", json=_payload())
    assert r.status_code == 400, r.text
    assert r.json()["detail"]["code"] == "recovery_required"


def test_register_question_requires_answer(client):
    r = client.post("/api/auth/register", json=_payload(recovery_question="我的小学"))
    assert r.status_code == 400, r.text
    assert r.json()["detail"]["code"] == "recovery_incomplete"


def test_register_email_only_allowed(client):
    r = client.post("/api/auth/register", json=_payload(email="test@qq.com"))
    assert r.status_code == 200, r.text


def test_register_question_only_allowed(client):
    r = client.post(
        "/api/auth/register",
        json=_payload(recovery_question="我的小学", recovery_answer="第一小学"),
    )
    assert r.status_code == 200, r.text
