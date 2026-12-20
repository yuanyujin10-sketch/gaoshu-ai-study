"""真实回环集成：新注册门槛（先分享 3 位访客再注册、注册后必填问卷）+ 管理工具展示。

仅用临时数据目录与虚拟账号；凭据只经 stdin 交给 Windows PowerShell 5.1；
管理端经 tests/link_roundtrip.ps1 dot-source 真实 admin-console/在线管理.ps1，不显示窗口。
"""
from __future__ import annotations

import base64, hashlib, http.client, json, os, queue, re, secrets, socket, sqlite3, subprocess, sys, threading, time, urllib.parse, uuid
from contextlib import closing
from pathlib import Path

import pytest, uvicorn
from app import admin_accounts, config

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="管理工具 WinForms 回环用例仅 Windows 运行")
ROOT = Path(__file__).resolve().parents[1]
ADMIN_SCRIPT = ROOT / "admin-console" / "在线管理.ps1"
DRIVER = Path(__file__).resolve().with_name("link_roundtrip.ps1")
PREFIX = "@@LINK_RESULT@@"


def _call(origin, method, path, *, cookie=None, token=None, body=None, expect=None, what=""):
    u = urllib.parse.urlsplit(origin)
    assert u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost", "::1")
    headers = {"Connection": "close"}
    if cookie: headers["Cookie"] = cookie
    if token: headers["Authorization"] = "Bearer " + token
    raw = None
    if body is not None:
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=20)
    try:
        conn.request(method, path, body=raw, headers=headers)
        resp = conn.getresponse(); content = resp.read(); status = resp.status
        hdrs = {"set-cookie": []}
        for key, value in resp.getheaders():
            if key.lower() == "set-cookie": hdrs["set-cookie"].append(value)
            else: hdrs[key.lower()] = value
    finally:
        conn.close()
    data = None
    if content:
        try: data = json.loads(content.decode("utf-8"))
        except ValueError: pass
    if expect is not None:
        detail = data.get("detail") if isinstance(data, dict) else None
        code = detail.get("code") if isinstance(detail, dict) else None
        assert status == expect, f"{what or method + ' ' + path}: HTTP {status} detail={code}"
    return status, hdrs, data


def _reg_payload(d, visits):
    assert set(d) == {"share_link", "share_visits", "share_required", "share_done", "expires_at"}
    assert isinstance(d["share_link"], str) and d["share_link"].startswith("/join/") and isinstance(d["expires_at"], str) and d["expires_at"]
    assert type(d["share_visits"]) is int and d["share_visits"] == visits
    assert type(d["share_required"]) is int and d["share_required"] == 3 and d["share_done"] is (visits >= 3)
    return d


def _reg(origin, cookie, visits):
    d = _call(origin, "GET", "/api/auth/registration/status", cookie=cookie, expect=200, what="registration status")[2]
    return _reg_payload(d, visits)


def _visit(origin, link, cookie=None):
    st, hdrs, _ = _call(origin, "GET", link, cookie=cookie)
    assert 200 <= st < 400, f"公开分享链接 HTTP {st}"
    return "; ".join(c.split(";", 1)[0] for c in hdrs["set-cookie"] if "=" in c.split(";", 1)[0])


def _require_share(origin, payload, cookie=None):
    st, _, d = _call(origin, "POST", "/api/auth/register", cookie=cookie, body=payload)
    assert st == 403 and d["detail"]["code"] == "share_required", f"未满/无效证明注册应 403 share_required，实际 HTTP {st}"


class _Tool:
    def __init__(self):
        exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        assert exe.is_file(), "未找到 Windows PowerShell 5.1"
        self.secrets, self.raw, self.decoded, self.q = [], [], [], queue.Queue()
        self.proc = subprocess.Popen([str(exe), "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(DRIVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(ROOT),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        def pump():
            for line in iter(self.proc.stdout.readline, b""): self.q.put(line)
            self.q.put(None)
        threading.Thread(target=pump, daemon=True).start()

    def ask(self, data, timeout=45):
        for key in ("password", "token"):
            if isinstance(data.get(key), str): self.secrets.append(data[key])
        self.proc.stdin.write((json.dumps(data, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try: line = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty: break
            if line is None: break
            text = line.decode("utf-8", "replace").strip(); self.raw.append(text)
            if text.startswith(PREFIX):
                result = json.loads(base64.b64decode(text[len(PREFIX):]).decode("utf-8"))
                self.decoded.append(result)
                return result
        raise AssertionError("PS 驱动无响应: " + self.redact("".join(self.raw)[-1000:]))

    def ok(self, data, timeout=45):
        r = self.ask(data, timeout)
        assert r.get("ok"), self.redact(str(r.get("error"))) + f" (line {r.get('line')})"
        return r

    def redact(self, text):
        for s in self.secrets:
            if s: text = text.replace(s, "***")
        return text

    def __enter__(self): return self
    def __exit__(self, *exc):
        try:
            if self.proc.poll() is None:
                self.proc.stdin.write(b'{"cmd":"quit"}\n'); self.proc.stdin.flush(); self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill(); self.proc.wait(timeout=10)
        try: self.proc.stdin.close()
        except Exception: pass


def _desktop_probe(origin, instance):
    """仅当集成方设置 GAOSHU_TEST_DESKTOP_PROBE 时调用真实 .NET 9 预检 runner（参数：根地址、16 位码）。"""
    probe = os.environ.get("GAOSHU_TEST_DESKTOP_PROBE", "").strip()
    if not probe:
        return
    assert Path(probe).is_file(), "GAOSHU_TEST_DESKTOP_PROBE 指向的可执行文件不存在"

    def run(code, expect_exit, expect_kind=None):
        done = subprocess.run([probe, origin, code], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=30, cwd=str(ROOT))
        assert done.returncode == expect_exit, f"desktop probe exit={done.returncode} stderr={done.stderr[-300:]}"
        data = json.loads([line for line in done.stdout.splitlines() if line.strip()][-1])
        if expect_kind is not None:
            assert data.get("kind") == expect_kind
        return data

    assert run(instance, 0).get("ok") is True
    wrong = f"{int(instance, 16) ^ 0xFFFFFFFFFFFFFFFF:016x}"
    assert run(wrong, 1, "InstanceMismatch").get("ok") is False


def _refresh(tool, step):
    r = tool.ok({"cmd": "refresh", "step": step})
    assert r["settled"] is True
    return r["dashboard"]


def _only_admin(dash, admin_name, admin_id):
    assert dash["exiting"] is False and dash["has_session"] is True
    assert dash["summary"] == {"total": 1, "admins": 1, "ready": 1, "pending": 0, "expired": 0, "inactive": 0, "valid_sessions": 0}
    assert [(i["username"], i["id"], i["kind"], i["access"]) for i in dash["items"]] == [(admin_name, admin_id, "admin", "ready")]
    hint = dash["student_hint"] or ""
    assert "暂无学生" in hint or "尚无学生" in hint
    assert dash["student_hint_visible"] is True and dash["instance_label"] == "数据实例已核验"


def _student_dash(dash, username, student_id, access, survey_done):
    assert dash["exiting"] is False and dash["has_session"] is True
    assert dash["instance_label"] == "数据实例已核验"
    assert dash["student_hint_visible"] is False
    pending = access == "pending"
    assert dash["summary"] == {"total": 2, "admins": 1, "ready": 1 if pending else 2, "pending": 1 if pending else 0,
                               "expired": 0, "inactive": 0, "valid_sessions": 1}
    item = next(i for i in dash["items"] if i["username"] == username)
    assert item == {"id": student_id, "username": username, "kind": "forever", "access": access, "gate_required": True,
                    "survey_done": survey_done, "share_visits": 3, "share_required": 3, "has_session": True}
    rows = [r["cells"] for r in dash["grid_rows"] if r["cells"] and r["cells"][0] == username]
    assert len(rows) == 1
    row = rows[0]
    assert row[1] == str(student_id) and row[2] == "本体免费" and row[3] == ("待问卷" if pending else "可使用")
    assert ("问卷已完成" if survey_done else "问卷未完成") in row[7] and "转发 3/3" in row[7] and row[8] == "有效"


@pytest.fixture
def live_server(tmp_path, isolated_paths):
    from app.main import app
    listener = socket.socket(); listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0)); listener.listen(2048); port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False))
    errors = []
    def run():
        try: server.run(sockets=[listener])
        except BaseException as exc: errors.append(exc)
    thread = threading.Thread(target=run, name="link-roundtrip-uvicorn", daemon=True); thread.start()
    end = time.monotonic() + 25
    while not server.started and thread.is_alive() and time.monotonic() < end: time.sleep(0.02)
    assert not errors and server.started, f"临时服务启动失败: {errors or 'timeout'}"
    try: yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True; thread.join(timeout=15)
        if thread.is_alive(): server.force_exit = True; thread.join(timeout=5)
        listener.close(); assert not thread.is_alive() and not errors, "临时 uvicorn 未严格关闭"


def test_registration_gate_then_admin_visibility(live_server, tmp_path, monkeypatch):
    # 新契约：无测试/环境变量跳过生产门槛；旧 GAOSHU_ACCESS_GATE=0 也不能绕过。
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
    student = {"username": "stu_" + secrets.token_hex(4), "password": "Vp6!" + secrets.token_hex(8),
               "device_id": str(uuid.uuid4()), "device_name": "隔离测试网页端"}
    admin_id = admin_accounts.create_admin(admin_name, admin_pass)

    st, _, d = _call(origin, "GET", "/api/auth/registration/status")
    assert st == 410 and d["detail"]["code"] == "registration_expired"
    st, ident_hdrs, ident = _call(origin, "GET", "/api/study-link/v1/identity", expect=200, what="identity")
    assert ident == {"service": "gaoshu-ai-study", "version": 1, "fingerprint": fingerprint}
    assert "no-store" in (ident_hdrs.get("cache-control") or "").lower()

    with _Tool() as tool:
        tool.ok({"cmd": "init", "script": str(ADMIN_SCRIPT), "pin_dir": str(pins.resolve())})
        assert not any(pins.iterdir())
        connected = tool.ok({"cmd": "connect", "address": origin,
                             "username": admin_name, "password": admin_pass}, timeout=60)
        assert connected["verified"] is True and connected["logged_in"] is True
        assert connected["has_instance_box"] is False and connected["pin_empty_before_login"] is True
        pin_content = pin_file.read_text(encoding="utf-8")
        assert re.fullmatch(r"[0-9a-f]{64}\r?\n?", pin_content) and pin_content.strip() == fingerprint
        assert [p.name for p in pins.iterdir()] == [pin_file.name]
        refresh = lambda step: _refresh(tool, step)
        only = lambda step: _only_admin(refresh(step), admin_name, admin_id)
        see_student = lambda step, access, survey: _student_dash(refresh(step), student["username"], student_id, access, survey)
        only("initial")

        st, hdrs, start = _call(origin, "POST", "/api/auth/registration/start")
        assert st == 200, f"registration start HTTP {st}"
        raw_cookie = next((c for c in hdrs["set-cookie"] if c.startswith("gs_registration=")), "")
        reg_cookie = raw_cookie.split(";", 1)[0]
        assert reg_cookie and "httponly" in raw_cookie.lower()
        start = _reg_payload(start, 0)
        reg = _reg(origin, reg_cookie, 0)
        assert reg == start
        link = reg["share_link"]
        assert reg_cookie.split("=", 1)[1] not in json.dumps(reg)

        _require_share(origin, student, reg_cookie)  # 0/3 注册被拒
        only("0_of_3")

        c1 = _visit(origin, link)
        assert c1
        _reg(origin, reg_cookie, 1)
        _visit(origin, link, c1)  # 同一访客重复打开不增加
        _reg(origin, reg_cookie, 1)
        only("same_visitor_still_1_of_3")

        c2 = _visit(origin, link)
        _reg(origin, reg_cookie, 2)
        c3 = _visit(origin, link)
        assert len({c1, c2, c3}) == 3
        reg = _reg(origin, reg_cookie, 3)
        assert reg["share_done"] is True and reg["share_link"] == link
        only("3_of_3_before_register")

        _require_share(origin, student, None)  # 3/3 但无证明
        _require_share(origin, student, "gs_registration=" + "0" * 32)  # 3/3 但证明无效
        reg_user = _call(origin, "POST", "/api/auth/register", cookie=reg_cookie, body=student, expect=200, what="满 3 后注册")[2]
        token, user = reg_user["token"], reg_user["user"]
        student_id = user["id"]
        assert user["is_admin"] is False and user["plan"] == "forever"
        assert user["plan_expires_at"] is None and user["discount_percent"] == 0
        me = _call(origin, "GET", "/api/auth/me", token=token, expect=200, what="student me")[2]
        assert me["user"]["plan"] == "forever" and me["user"]["id"] == student_id

        gate = _call(origin, "GET", "/api/access/status", token=token, expect=200, what="access status")[2]
        assert gate["gate_required"] is True and gate["share_required"] == 3 and gate["share_visits"] == 3
        assert gate["share_done"] is True and gate["survey_done"] is False and gate["gate_done"] is False
        assert _call(origin, "GET", "/api/taxonomy", token=token)[0] == 403
        see_student("registered_pending_survey", "pending", False)

        answers = {q["id"]: ((q.get("options") or ["虚拟回答"])[0]) for q in gate["survey_questions"]}
        answers["improve"] = "隔离测试虚拟回答"
        done = _call(origin, "POST", "/api/access/survey", token=token, body={"answers": answers}, expect=200, what="survey")[2]
        assert done["gate_required"] is True and done["survey_done"] is True
        assert done["share_done"] is True and done["share_visits"] == 3 and done["gate_done"] is True
        tax = _call(origin, "GET", "/api/taxonomy", token=token, expect=200, what="taxonomy after survey")[2]
        assert "chapters" in tax
        see_student("survey_done_ready", "ready", True)
        assert _call(origin, "GET", "/api/auth/me", token=token, expect=200)[2]["user"]["id"] == student_id

        logout = tool.ok({"cmd": "logout"})
        assert logout["settled"] is True and logout["session_cleared"] is True and logout["allow_close"] is True
        # 退出后工具令牌已在服务端删除；学生网页会话仍有效。
        with closing(sqlite3.connect(Path(config.DB_PATH).resolve().as_uri() + "?mode=ro", uri=True)) as db:
            assert db.execute("SELECT COUNT(*) FROM admin_directory_sessions").fetchone()[0] == 0
        assert _call(origin, "GET", "/api/auth/me", token=token, expect=200, what="web session after logout")[2]["user"]["id"] == student_id
        _desktop_probe(origin, instance)
        assert all(s not in "\n".join(tool.raw) for s in (admin_pass, student["password"], token))
        shown = json.dumps(tool.decoded, ensure_ascii=False)
        assert all(s not in shown for s in (admin_pass, student["password"], token, instance, fingerprint))
