"""真实 WinForms 离屏回环：专用管理员管理普通学生（创建/改名邮箱/重置密码/停用启用/删除还原）。

复用 tests/test_link_roundtrip.py 的 _Tool、_call 与临时回环 live_server fixture；
仅用独立临时数据目录、合成账号与合成邮箱。凭据经 stdin 传给 WinPS 5.1 驱动，
每次登录前把 $script:ConsolePinDirectory 覆盖到测试临时目录；不显示、不触碰任何真实窗口。
"""
from __future__ import annotations

import base64, hashlib, json, os, queue, re, secrets, sqlite3, subprocess, sys, threading, time, uuid
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

import pytest
from app import admin_accounts, config
from app.security import hash_password
from test_link_roundtrip import PREFIX, _Tool, _call, live_server  # noqa: F401 (fixture)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="管理工具 WinForms 回环用例仅 Windows 运行")
ROOT = Path(__file__).resolve().parents[1]
ADMIN_SCRIPT = ROOT / "admin-console" / "在线管理.ps1"
DRIVER = Path(__file__).resolve().with_name("control_roundtrip.ps1")


class _ControlTool(_Tool):
    """复用 _Tool 的 stdin/结果编解码与脱敏，只把 WinPS 驱动换成 control_roundtrip.ps1。"""

    def __init__(self):
        exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        assert exe.is_file(), "未找到 Windows PowerShell 5.1"
        self.secrets, self.raw, self.decoded, self.q = [], [], [], queue.Queue()
        self.proc = subprocess.Popen(
            [str(exe), "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(DRIVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(ROOT),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        def pump():
            for line in iter(self.proc.stdout.readline, b""):
                self.q.put(line)
            self.q.put(None)
        threading.Thread(target=pump, daemon=True).start()

    def ask(self, data, timeout=45):
        # 在 stdin 发送后立即清空调用帧里的字典；失败回溯也不会打印合成口令/邮箱。
        for key in ("password", "token", "control_password", "email"):
            value = data.get(key)
            if isinstance(value, str) and value and value not in self.secrets:
                self.secrets.append(value)
        wire = (json.dumps(data, ensure_ascii=False) + "\n").encode("utf-8")
        data.clear()
        self.proc.stdin.write(wire)
        self.proc.stdin.flush()
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                line = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                break
            if line is None:
                break
            text = line.decode("utf-8", "replace").strip()
            self.raw.append(text)
            if text.startswith(PREFIX):
                result = json.loads(base64.b64decode(text[len(PREFIX):]).decode("utf-8"))
                self.decoded.append(result)
                return result
        raise AssertionError("PS 驱动无响应: " + self.redact("".join(self.raw)[-1000:]))


def _db_row(user_id):
    db_path = Path(config.DB_PATH).resolve()
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        assert row is not None
        return dict(row)


def _db_one(sql, params=()):
    db_path = Path(config.DB_PATH).resolve()
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as conn:
        row = conn.execute(sql, params).fetchone()
        return None if row is None else row[0]


def _seed_recovery(user_id, question, answer):
    """在隔离临时库里给学生预置密保，用来验证重置密码会一并清除。"""
    db_path = Path(config.DB_PATH).resolve()
    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute(
            "UPDATE users SET recovery_question = ?, recovery_answer_hash = ? WHERE id = ?",
            (question, hash_password(answer), user_id),
        )
        conn.commit()


def _web_login(origin, username, password):
    st, _, data = _call(origin, "POST", "/api/auth/login", body={
        "username": username, "password": password,
        "device_id": str(uuid.uuid4()), "device_name": "隔离测试网页端",
    }, expect=200, what="普通学生登录")
    assert data["user"]["is_admin"] is False
    return data["token"], data["user"]


def _login_refused(origin, username, password, what):
    st, _, data = _call(origin, "POST", "/api/auth/login", body={
        "username": username, "password": password,
        "device_id": str(uuid.uuid4()), "device_name": "隔离测试网页端",
    })
    assert st in (401, 403), f"{what}: 登录应被拒绝，实际 HTTP {st}"
    assert isinstance(data, dict) and isinstance(data.get("detail"), dict)


def _session_dead(origin, token, what):
    st, _, data = _call(origin, "GET", "/api/auth/me", token=token)
    assert st == 401, f"{what}: 旧网页会话应失效，实际 HTTP {st}"
    assert data["detail"]["code"] in ("session_expired", "unauthorized")


def _student_ready(origin, token, user_id, what):
    me = _call(origin, "GET", "/api/auth/me", token=token, expect=200, what=what)[2]
    assert me["user"]["id"] == user_id and me["user"]["is_admin"] is False
    gate = _call(origin, "GET", "/api/access/status", token=token, expect=200, what=what + " 门槛")[2]
    assert gate["gate_required"] is False and gate["gate_done"] is True
    assert "chapters" in _call(origin, "GET", "/api/taxonomy", token=token, expect=200, what=what + " 直接可用")[2]


def _find_item(dash, username):
    found = [it for it in dash["items"] if it.get("username") == username]
    assert len(found) == 1, f"列表应恰好出现一次 {username!r}（step={dash.get('step')}）"
    return found[0]


def _grid_has(dash, username):
    return any(username in cell for row in dash["grid_rows"] for cell in row["cells"])


def _ui_action(tool, mode, step, *, reason, timeout=60, **fields):
    payload = {"cmd": "action", "mode": mode, "step": step, "reason": reason}
    control_password = getattr(tool, "control_password", None)
    if control_password:
        payload["control_password"] = control_password
        if control_password not in tool.secrets:
            tool.secrets.append(control_password)
    for key in ("password", "email"):
        value = fields.get(key)
        if isinstance(value, str) and value and value not in tool.secrets:
            tool.secrets.append(value)
    for key, value in fields.items():
        if value is not None:
            payload[key] = value
    result = tool.ok(payload, timeout=timeout)
    assert result["ok"] is True and result["settled"] is True
    return result


def _previews(result):
    assert isinstance(result["confirm_previews"], list)
    for preview in result["confirm_previews"]:
        assert preview.strip()
    return result["confirm_previews"]


def test_admin_control_roundtrip_through_real_winforms(live_server, tmp_path, monkeypatch):
    monkeypatch.setenv("GAOSHU_ACCESS_GATE", "0")
    origin = live_server
    instance = (tmp_path / "study-instance.txt").read_text(encoding="utf-8-sig").strip()
    assert re.fullmatch(r"[0-9a-f]{16}", instance)
    fingerprint = hashlib.sha256(("gaoshu-admin-v1:" + instance).encode("utf-8")).hexdigest()
    assert Path(config.DB_PATH).resolve() == (tmp_path / "app.db").resolve()
    pins = tmp_path / "console-pins"; pins.mkdir()
    pin_file = pins / (hashlib.sha256(origin.encode("utf-8")).hexdigest() + ".pin")

    admin_name = "adm_" + secrets.token_hex(4)
    admin_pass = "Vt7!" + secrets.token_urlsafe(18)
    old_name = "stu_old_" + secrets.token_hex(4)
    new_name = "stu_new_" + secrets.token_hex(4)
    pw1 = "Sp1!" + secrets.token_hex(8)
    pw2 = "Sp2!" + secrets.token_hex(8)
    pw_dup = "Sd3!" + secrets.token_hex(8)
    email1 = "kid1_" + secrets.token_hex(4) + "@example.test"
    email2 = "kid2_" + secrets.token_hex(4) + "@example.test"
    recovery_q, recovery_a = "isolated recovery question", "isolated recovery answer"
    student_id = None
    tokens = []
    all_previews = []
    admin_id = admin_accounts.create_admin(admin_name, admin_pass)
    admin_before = _db_row(admin_id)
    assert admin_before["account_status"] == "active" and admin_before["account_version"] == 1
    assert admin_before["is_admin"] == 1

    with _ControlTool() as tool:
        tool.ok({"cmd": "init", "script": str(ADMIN_SCRIPT), "pin_dir": str(pins.resolve())})
        assert not any(pins.iterdir())
        connected = tool.ok({"cmd": "connect", "address": origin,
                             "username": admin_name, "password": admin_pass}, timeout=60)
        assert connected["verified"] is True and connected["logged_in"] is True
        assert connected["pin_empty_before_login"] is True
        pin_content = pin_file.read_text(encoding="utf-8")
        assert re.fullmatch(r"[0-9a-f]{64}\r?\n?", pin_content) and pin_content.strip() == fingerprint
        assert [p.name for p in pins.iterdir()] == [pin_file.name]
        initial = connected["dashboard"]
        assert initial["has_session"] is True and initial["has_control_session"] is False
        assert [it["username"] for it in initial["items"]] == [admin_name]
        assert initial["items"][0]["id"] == admin_id
        tool.control_password = admin_pass

        # 1) 手工新增学生：首次写操作先经独立短期控制会话重新核对管理员密码。
        reason_create = "隔离测试：新增学生"
        created = _ui_action(tool, "create", "create", username=old_name, password=pw1,
                             email=email1, reason=reason_create)
        assert created["saw_login"] is True and created["saw_edit"] is True, (
            f"notice={created['dashboard']['notice']!r} previews={created['confirm_previews']!r} "
            f"control_session={created['dashboard']['has_control_session']} login={created['saw_login']}"
        )
        dash = created["dashboard"]
        assert dash["has_control_session"] is True
        item = _find_item(dash, old_name)
        student_id = int(item["id"])
        assert item["access"] == "ready" and item["has_session"] is False
        assert _grid_has(dash, old_name)
        row = _db_row(student_id)
        assert row["is_admin"] == 0 and row["account_status"] == "active"
        assert row["account_version"] == 1 and row["deleted_from"] is None
        assert row["username"] == old_name and row["email"] == email1
        all_previews.extend(_previews(created))

        token_a, user = _web_login(origin, old_name, pw1)
        tokens.append(token_a)
        assert user["id"] == student_id
        _student_ready(origin, token_a, student_id, "新增后直接开通")

        # 预置密保，供稍后验证重置密码会清除密保并撤销所有旧会话。
        _seed_recovery(student_id, recovery_q, recovery_a)
        rec = _call(origin, "GET", "/api/auth/recovery?username=" + quote(old_name), expect=200, what="重置前密保存在")[2]
        assert rec["question"] == recovery_q
        assert _db_row(student_id)["account_version"] == 1

        # 2) 改名并修改邮箱；旧用户名与旧网页会话失效。
        reason_update = "隔离测试：改名并修改邮箱"
        updated = _ui_action(tool, "manage", "rename_email", target_id=student_id,
                             target_username=old_name, action_index=0, username=new_name,
                             email_mode=1, email=email2, reason=reason_update)
        assert updated["saw_edit"] is True and updated["saw_login"] is False
        dash = updated["dashboard"]
        _find_item(dash, new_name)
        assert not _grid_has(dash, old_name) and _grid_has(dash, new_name)
        row = _db_row(student_id)
        assert row["username"] == new_name and row["email"] == email2
        assert row["account_status"] == "active" and row["account_version"] == 2
        all_previews.extend(_previews(updated))
        _session_dead(origin, token_a, "改名/修改邮箱后")
        _login_refused(origin, old_name, pw1, "旧用户名")
        token_b, _ = _web_login(origin, new_name, pw1)
        tokens.append(token_b)
        _student_ready(origin, token_b, student_id, "改名改邮箱后")

        # 3) 清空邮箱。
        cleared = _ui_action(tool, "manage", "clear_email", target_id=student_id,
                             target_username=new_name, action_index=0, email_mode=2,
                             reason="隔离测试：清空邮箱")
        assert cleared["saw_edit"] is True and cleared["saw_login"] is False
        _find_item(cleared["dashboard"], new_name)
        row = _db_row(student_id)
        assert row["email"] is None and row["account_version"] == 3
        assert _db_row(student_id)["recovery_question"] == recovery_q
        all_previews.extend(_previews(cleared))
        _session_dead(origin, token_b, "清空邮箱后")
        token_c, _ = _web_login(origin, new_name, pw1)
        tokens.append(token_c)

        # 4) 重置密码：二次确认明确提示清除密保和旧会话失效；旧密保/旧会话/旧密码全部失效。
        reset = _ui_action(tool, "manage", "reset_password", target_id=student_id,
                           target_username=new_name, action_index=1, password=pw2,
                           reason="隔离测试：重置密码")
        assert reset["saw_edit"] is True and reset["saw_login"] is False
        previews = _previews(reset)
        all_previews.extend(previews)
        reset_text = "\n".join(previews)
        assert "密保" in reset_text and "会话" in reset_text and "失效" in reset_text, "重置密码二次确认必须提示清除密保和旧会话失效"
        row = _db_row(student_id)
        assert row["recovery_question"] is None and row["recovery_answer_hash"] is None
        assert row["account_version"] == 4 and row["account_status"] == "active"
        _session_dead(origin, token_c, "重置密码后")
        _login_refused(origin, new_name, pw1, "重置后的旧密码")
        st, _, data = _call(origin, "GET", "/api/auth/recovery?username=" + quote(new_name))
        assert st == 404 and data["detail"]["code"] == "no_recovery"
        token_d, _ = _web_login(origin, new_name, pw2)
        tokens.append(token_d)
        _student_ready(origin, token_d, student_id, "重置密码后新密码登录")

        # 5) 停用 → 列表 access=inactive、会话失效、禁止登录；再恢复启用。
        disabled = _ui_action(tool, "manage", "disable", target_id=student_id,
                              target_username=new_name, action_index=2, reason="隔离测试：停用")
        assert disabled["saw_edit"] is True and disabled["saw_login"] is False
        item = _find_item(disabled["dashboard"], new_name)
        assert item["access"] == "inactive" and item["has_session"] is False
        row = _db_row(student_id)
        assert row["account_status"] == "disabled" and row["account_version"] == 5
        _session_dead(origin, token_d, "停用后")
        _login_refused(origin, new_name, pw2, "停用账号")
        all_previews.extend(_previews(disabled))

        enabled = _ui_action(tool, "manage", "enable", target_id=student_id,
                             target_username=new_name, action_index=2, reason="隔离测试：启用")
        assert enabled["saw_edit"] is True and enabled["saw_login"] is False
        item = _find_item(enabled["dashboard"], new_name)
        assert item["access"] == "ready" and item["has_session"] is False
        row = _db_row(student_id)
        assert row["account_status"] == "active" and row["account_version"] == 6
        all_previews.extend(_previews(enabled))
        token_e, _ = _web_login(origin, new_name, pw2)
        tokens.append(token_e)
        _student_ready(origin, token_e, student_id, "启用后")

        # 6) 软删：列表排除、旧会话失效、不能登录；回收站还原后回到 active。
        deleted = _ui_action(tool, "manage", "delete", target_id=student_id,
                             target_username=new_name, action_index=3, reason="隔离测试：删除")
        assert deleted["saw_edit"] is True and deleted["saw_login"] is False
        dash = deleted["dashboard"]
        assert all(it["username"] != new_name for it in dash["items"]) and not _grid_has(dash, new_name)
        row = _db_row(student_id)
        assert row["account_status"] == "deleted" and row["deleted_from"] == "active"
        assert row["account_version"] == 7
        _session_dead(origin, token_e, "删除后")
        _login_refused(origin, new_name, pw2, "已删除账号")
        all_previews.extend(_previews(deleted))

        restored = _ui_action(tool, "trash", "restore", target_id=student_id,
                              target_username=new_name, reason="隔离测试：回收站还原")
        assert restored["saw_trash"] is True and restored["saw_login"] is False
        dash = restored["dashboard"]
        item = _find_item(dash, new_name)
        assert item["access"] == "ready" and item["has_session"] is False
        assert _grid_has(dash, new_name)
        row = _db_row(student_id)
        assert row["account_status"] == "active" and row["deleted_from"] is None
        assert row["account_version"] == 8
        all_previews.extend(_previews(restored))
        token_f, _ = _web_login(origin, new_name, pw2)
        tokens.append(token_f)
        _student_ready(origin, token_f, student_id, "还原后")

        # 7) 管理员防误操作：主窗拦截对管理员的管理操作，不弹编辑框、不改库。
        blocked = _ui_action(tool, "manage", "admin_blocked", target_id=admin_id,
                             target_username=admin_name, action_index=3, reason="隔离测试：误操作管理员")
        assert blocked["saw_edit"] is False and blocked["saw_login"] is False
        assert blocked["confirm_previews"] == []
        assert "管理员" in blocked["dashboard"]["notice"] or "普通学生" in blocked["dashboard"]["notice"]
        assert _grid_has(blocked["dashboard"], admin_name)
        admin_after = _db_row(admin_id)
        assert admin_after["username"] == admin_name and admin_after["account_status"] == "active"
        assert admin_after["is_admin"] == 1 and admin_after["account_version"] == admin_before["account_version"]
        assert admin_after["password_hash"] == admin_before["password_hash"]

        # 8) 不允许经新增界面新建/顶替管理员：用管理员重名提交被 Notice 拒绝，管理员与用户总数不变。
        total_before = _db_one("SELECT COUNT(*) FROM users")
        duplicate = _ui_action(tool, "create", "duplicate_admin_name", username=admin_name,
                               password=pw_dup, email="", reason="隔离测试：重名拒绝")
        assert duplicate["saw_edit"] is True
        notice = duplicate["dashboard"]["notice"]
        assert any(word in notice for word in ("已存在", "重名", "重复", "占用", "已被"))
        assert _db_one("SELECT COUNT(*) FROM users") == total_before
        assert _db_one("SELECT COUNT(*) FROM users WHERE is_admin = 1") == 1
        admin_after_dup = _db_row(admin_id)
        assert admin_after_dup["username"] == admin_name and admin_after_dup["is_admin"] == 1
        assert admin_after_dup["password_hash"] == admin_before["password_hash"]
        all_previews.extend(_previews(duplicate))

        logout = tool.ok({"cmd": "logout"})
        assert logout["settled"] is True and logout["session_cleared"] is True and logout["allow_close"] is True

        # 输出中不得出现密码、原始邮箱、令牌、实例码/指纹；二次确认预览也不得泄露凭据或原始邮箱。
        raw = "\n".join(tool.raw)
        shown = "\n".join(str(x) for x in tool.decoded)
        for secret in (admin_pass, pw1, pw2, pw_dup, email1, email2, *tokens, instance, fingerprint):
            assert secret not in raw and secret not in shown
        previews_blob = "\n".join(all_previews)
        for secret in (admin_pass, pw1, pw2, pw_dup, email1, email2, *tokens):
            assert secret not in previews_blob
        assert not any(email1 in str(preview) or email2 in str(preview) for preview in all_previews)
        assert "***" in previews_blob or previews_blob == ""
