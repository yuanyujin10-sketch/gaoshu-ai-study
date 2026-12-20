"""学生桌面端：发布配置、构建保留配置、预检契约静态检查与 .NET 9 runner 离线运行测试。"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
RUNNER_PROJECT = ROOT / "tests" / "desktop_link_runner" / "DesktopLinkRunner.csproj"
VALID_INFO = b'{"service":"gaoshu-ai-study","version":1}'


def _desktop_text(name: str) -> str:
    return (DESKTOP / name).read_text(encoding="utf-8")


def test_release_config_and_build_preserve_existing_settings():
    cfg = json.loads(_desktop_text("desktop-config.json"))
    assert cfg == {"url": "", "instance_id": "", "auto_start_local": False}
    assert isinstance(cfg["url"], str) and isinstance(cfg["instance_id"], str)
    assert cfg["auto_start_local"] is False

    build_cmd = (ROOT / "build-desktop.cmd").read_text(encoding="utf-8")
    guarded = 'if not exist "dist\\desktop\\desktop-config.json" if exist "desktop\\desktop-config.json" copy /Y "desktop\\desktop-config.json" "dist\\desktop\\desktop-config.json" >nul'
    assert guarded in [line.strip() for line in build_cmd.splitlines()]
    assert not any(
        line.strip().startswith('if exist "desktop\\desktop-config.json" copy /Y') for line in build_cmd.splitlines()
    )

    project = ET.parse(DESKTOP / "app.csproj").getroot()
    assert project.findtext("PropertyGroup/TargetFramework") == "net9.0-windows"
    refs = {r.attrib.get("Include") for r in project.findall("ItemGroup/PackageReference")}
    assert {"Microsoft.Web.WebView2", "System.Speech"} <= refs
    targets = {t.attrib.get("Name"): t for t in project.findall("Target")}
    publish = targets["CopyDesktopPublishFiles"]
    assert publish.attrib.get("AfterTargets") == "Publish"
    copies = publish.findall("Copy")
    cfg_copy = next(c for c in copies if "desktop-config.json" in c.attrib.get("SourceFiles", ""))
    assert "!Exists('$(PublishDir)desktop-config.json')" in cfg_copy.attrib.get("Condition", "")
    assert any("使用说明.txt" in c.attrib.get("SourceFiles", "") for c in copies)


def test_program_precheck_gate_and_no_local_fallback_or_private_logging():
    src = _desktop_text("Program.cs")
    # WebView2 所在窗体只在预检成功后创建；预检使用统一客户端。
    assert "StudyLinkPrecheck.Check(url, instanceId)" in src
    assert src.count("new MainForm(") == 1
    main_idx = src.index("private static void Main")
    run_idx = src.index("Application.Run(new MainForm(startUrl))", main_idx)
    assert src.index("RunPrecheck(", main_idx) < run_idx
    assert src.index("while (true)", main_idx) < run_idx
    # 自动启动本地服务和默认本地地址回退已移除。
    for forbidden in (
        "StartLocalServer", "FindPython", "FindProjectRoot", "PortOpen", "WaitPort",
        "StopServer", "uvicorn", "http://127.0.0.1:8000", "GetUserConfigPath", "SaveUserConfig",
        "GAOSHU_PYTHON", "if (config.AutoStartLocal",
    ):
        assert forbidden not in src, forbidden
    assert "new DesktopConfig(normalizedUrl, normalizedCode, false)" in src
    # 单一随包配置：只读取/保存程序目录的 desktop-config.json。
    assert 'Path.Combine(baseDir, "desktop-config.json")' in src
    assert "GetFolderPath(Environment.SpecialFolder.LocalApplicationData), \"GaoshuAI\"" in src  # 仅日志目录
    assert "%LOCALAPPDATA%" not in (DESKTOP / "使用说明.txt").read_text(encoding="utf-8")
    # WebView 导航限制：同源页面、安全外部链接、证书错误取消、权限仅限同源。
    for required in (
        "IsSameOrigin(_url, e.Uri)", "e.Cancel = true", "IsSafeExternalUrl(e.Uri)",
        "ServerCertificateErrorDetected", "CoreWebView2ServerCertificateErrorAction.Cancel",
        "e.Handled = true", "PermissionRequested",
    ):
        assert required in src
    # 不记录根地址、实例码、凭据或异常详情。
    assert not re.search(r"Log\([^\n]*(_url|result\.Message|instanceId|instanceInput|normalizedUrl|ex\.Message)", src)
    assert "Authorization" not in src and "Bearer" not in src


def test_precheck_source_contract_uses_strict_json_and_safe_http():
    src = _desktop_text("StudyLinkPrecheck.cs")
    assert "JsonDocument.Parse" in src and "System.Text.Json" in src
    assert "ParseString" not in src and "HexValue" not in src  # 无手写 JSON 解析器
    assert 'api/admin-directory/info' in src and 'api/study-link/v1/check' in src
    assert src.index('api/admin-directory/info') < src.index('api/study-link/v1/check')
    assert "X-Gaoshu-Instance" in src
    assert "Authorization" not in src and "Bearer" not in src
    for required in (
        "AllowAutoRedirect = false", "UseCookies = false", "UseProxy = false",
        "ServiceName = \"gaoshu-ai-study\"", "RequiredVersion = 1",
        "InfoFields = [\"service\", \"version\"]",
        "CheckFields = [\"service\", \"version\", \"instance_id\"]",
        "info.Status == 404", "check.Status == 404", "check.Status == 409", "check.Status == 503",
        "status is >= 300 and <= 399", "UserInfo.Length > 0",
        "127.0.0.1", "localhost", "::1", "UseCookies", "TryGetInt32", "seen.Add",
        "Uri.IsHexDigit", "ToLowerInvariant()", "AuthenticationException", "TimeoutException",
    ):
        assert required in src, required
    # 安全外部链接仅允许 https 或回环 http。
    safe = src[src.index("public static bool IsSafeExternalUrl"):]
    assert 'scheme == "https"' in safe and 'IsLoopbackHost(candidate)' in safe


class _StubServer:
    """仅绑定 127.0.0.1 的合成回环服务，用于离线验证 C# 预检。"""

    def __init__(self, info=(200, VALID_INFO, {}), check=None, delay=0.0):
        self.info = info
        self.check = check
        self.delay = delay
        self.records = []

    def __enter__(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                owner.records.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
                if self.path == "/api/admin-directory/info":
                    response = owner.info
                elif self.path == "/api/study-link/v1/check":
                    response = owner.check
                else:
                    response = (404, b"not found", {})
                if callable(response):
                    response = response(self.headers)
                status, body, headers = response
                if owner.delay:
                    time.sleep(owner.delay)
                if isinstance(body, str):
                    body = body.encode("utf-8")
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    for key, value in headers.items():
                        self.send_header(key, value)
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

            def handle_error(self, request, client_address):
                pass

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.httpd.server_address[:2]
        self.url = f"http://{host}:{port}/"
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


def _dotnet_path():
    candidate = os.environ.get("DOTNET_EXE") or shutil.which("dotnet")
    if not candidate or not Path(candidate).is_file():
        pytest.skip("未找到 dotnet；设置 DOTNET_EXE 或 PATH 后可运行 C# runner 离线测试")
    return str(Path(candidate))


def _clean_env(temp_dir, extra=None):
    temp_dir.mkdir(parents=True, exist_ok=True)
    profile = temp_dir.parent / "profile"
    appdata = profile / "appdata"
    localappdata = profile / "localappdata"
    for directory in (profile, appdata, localappdata):
        directory.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({
        "TEMP": str(temp_dir), "TMP": str(temp_dir),
        "USERPROFILE": str(profile), "APPDATA": str(appdata), "LOCALAPPDATA": str(localappdata),
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1", "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1",
    })
    if extra:
        env.update(extra)
    return env


@pytest.fixture(scope="module")
def runner_dll():
    dotnet = _dotnet_path()
    with tempfile.TemporaryDirectory(prefix="desktop_link_runner_") as tmp:
        stage = Path(tmp)
        yield from _build_and_yield_runner(dotnet, stage)


def _build_and_yield_runner(dotnet, stage):
    (stage / "desktop").mkdir(parents=True)
    (stage / "tests" / "desktop_link_runner").mkdir(parents=True)
    shutil.copy2(DESKTOP / "StudyLinkPrecheck.cs", stage / "desktop" / "StudyLinkPrecheck.cs")
    for name in ("DesktopLinkRunner.csproj", "Program.cs"):
        shutil.copy2(RUNNER_PROJECT.parent / name, stage / "tests" / "desktop_link_runner" / name)
    (stage / "NuGet.Config").write_text(
        '<?xml version="1.0" encoding="utf-8"?><configuration><packageSources><clear /></packageSources></configuration>',
        encoding="utf-8",
    )
    out = stage / "out"
    env = _clean_env(stage / "temp", {
        "DOTNET_CLI_HOME": str(stage / "dotnet-home"),
        "NUGET_PACKAGES": str(stage / "nuget-packages"),
    })
    proc = subprocess.run(
        [dotnet, "build", str(stage / "tests" / "desktop_link_runner" / "DesktopLinkRunner.csproj"), "-c", "Release", "--nologo", "-v:minimal", "-o", str(out)],
        cwd=stage, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    assert proc.returncode == 0, proc.stdout[-4000:] + proc.stderr[-4000:]
    dll = out / "desktop-link-runner.dll"
    assert dll.is_file()
    yield dotnet, str(dll), env


def _run_check(runner, url, instance_id, timeout_ms=None):
    dotnet, dll, base_env = runner
    args = [dotnet, dll, url, instance_id]
    if timeout_ms is not None:
        args.append(str(timeout_ms))
    proc = subprocess.run(
        args, env=base_env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    assert lines, f"runner 没有输出；stderr={proc.stderr!r}"
    result = json.loads(lines[-1])
    expected_rc = 0 if result["ok"] else 1
    assert proc.returncode == expected_rc, (proc.returncode, result, proc.stderr)
    return result


def test_runner_validation_and_request_contract_offline(runner_dll):
    code = "0123456789abcdef"
    # 未配置/非法输入在本地直接拒绝，不发起网络请求。
    for url, instance, kind in (
        ("", code, "Unconfigured"),
        ("   ", code, "Unconfigured"),
        ("https://example.com/", "", "Unconfigured"),
        ("http://example.com/", code, "InvalidUrl"),
        ("http://127.0.0.1.evil.invalid/", code, "InvalidUrl"),
        ("https://user:pass@example.com/", code, "InvalidUrl"),
        ("https://example.com/path", code, "InvalidUrl"),
        ("https://example.com/?x=1", code, "InvalidUrl"),
        ("https://example.com/#frag", code, "InvalidUrl"),
        ("ftp://127.0.0.1/", code, "InvalidUrl"),
        ("https://example.com/a b", code, "InvalidUrl"),
        ("https://example.com/", "0123456789abcde", "InvalidInstanceId"),
        ("https://example.com/", "0123456789abcdefg", "InvalidInstanceId"),
        ("https://example.com/", "0123456789abcdeZ", "InvalidInstanceId"),
        ("https://example.com/", "0123456789abcd f", "InvalidInstanceId"),
    ):
        result = _run_check(runner_dll, url, instance)
        assert result["ok"] is False and result["kind"] == kind, (url, instance, result)
        assert result["stage"] == 0 and result["message"]

    # 成功路径：先 info 无头、再 check 带头；大写输入转小写；无令牌/Cookie；不跟随重定向。
    def check_echo(headers):
        return (200, json.dumps({"service": "gaoshu-ai-study", "version": 1, "instance_id": headers.get("X-Gaoshu-Instance")}, separators=(",", ":")), {})

    with _StubServer(info=(200, VALID_INFO, {}), check=check_echo) as srv:
        result = _run_check(runner_dll, srv.url, code.upper())
        assert result == {"ok": True, "kind": "None", "stage": 2, "message": result["message"]}
        assert [r["path"] for r in srv.records] == ["/api/admin-directory/info", "/api/study-link/v1/check"]
        for record in srv.records:
            assert "authorization" not in record["headers"] and "cookie" not in record["headers"]
        assert "x-gaoshu-instance" not in srv.records[0]["headers"]
        assert srv.records[1]["headers"]["x-gaoshu-instance"] == code

    # 各类 HTTP/JSON/实例错误映射。
    cases = [
        ("info_404", dict(info=(404, b"{}", {})), "OldServer", 1),
        ("info_500", dict(info=(500, b"{}", {})), "HttpError", 1),
        ("info_redirect", dict(info=(302, b"", {"Location": "/api/admin-directory/info"})), "RedirectRejected", 1),
        ("info_wrong_service", dict(info=(200, '{"service":"other","version":1}', {})), "WrongService", 1),
        ("info_wrong_version", dict(info=(200, '{"service":"gaoshu-ai-study","version":2}', {})), "UnsupportedVersion", 1),
        ("info_version_string", dict(info=(200, '{"service":"gaoshu-ai-study","version":"1"}', {})), "MalformedResponse", 1),
        ("info_version_float", dict(info=(200, '{"service":"gaoshu-ai-study","version":1.0}', {})), "MalformedResponse", 1),
        ("info_extra_field", dict(info=(200, '{"service":"gaoshu-ai-study","version":1,"extra":true}', {})), "MalformedResponse", 1),
        ("info_duplicate_field", dict(info=(200, '{"service":"gaoshu-ai-study","service":"gaoshu-ai-study","version":1}', {})), "MalformedResponse", 1),
        ("info_bad_json", dict(info=(200, b"not-json", {})), "MalformedResponse", 1),
        ("info_bad_utf8", dict(info=(200, b"\xff\xfe", {})), "MalformedResponse", 1),
        ("info_too_large", dict(info=(200, b'{"service":"gaoshu-ai-study","version":1}' + b' ' * 70000, {})), "MalformedResponse", 1),
        ("info_array", dict(info=(200, b"[]", {})), "MalformedResponse", 1),
        ("info_missing_version", dict(info=(200, '{"service":"gaoshu-ai-study"}', {})), "MalformedResponse", 1),
        ("check_404", dict(info=(200, VALID_INFO, {}), check=(404, b"{}", {})), "OldServer", 2),
        ("check_409", dict(info=(200, VALID_INFO, {}), check=(409, b"{}", {})), "InstanceMismatch", 2),
        ("check_503", dict(info=(200, VALID_INFO, {}), check=(503, b"{}", {})), "HostMarkerUnavailable", 2),
        ("check_500", dict(info=(200, VALID_INFO, {}), check=(500, b"{}", {})), "HttpError", 2),
        ("check_redirect", dict(info=(200, VALID_INFO, {}), check=(301, b"", {"Location": "/api/study-link/v1/check"})), "RedirectRejected", 2),
        ("check_mismatch", dict(info=(200, VALID_INFO, {}), check=(200, '{"service":"gaoshu-ai-study","version":1,"instance_id":"ffffffffffffffff"}', {})), "InstanceMismatch", 2),
        ("check_uppercase_echo", dict(info=(200, VALID_INFO, {}), check=(200, json.dumps({"service": "gaoshu-ai-study", "version": 1, "instance_id": code.upper()}, separators=(",", ":")), {})), "InstanceMismatch", 2),
        ("check_extra_field", dict(info=(200, VALID_INFO, {}), check=(200, '{"service":"gaoshu-ai-study","version":1,"instance_id":"0123456789abcdef","x":1}', {})), "MalformedResponse", 2),
        ("check_missing_field", dict(info=(200, VALID_INFO, {}), check=(200, '{"service":"gaoshu-ai-study","version":1}', {})), "MalformedResponse", 2),
        ("check_wrong_service", dict(info=(200, VALID_INFO, {}), check=(200, '{"service":"other","version":1,"instance_id":"0123456789abcdef"}', {})), "WrongService", 2),
        ("check_wrong_version", dict(info=(200, VALID_INFO, {}), check=(200, '{"service":"gaoshu-ai-study","version":2,"instance_id":"0123456789abcdef"}', {})), "UnsupportedVersion", 2),
    ]
    for name, kwargs, expected_kind, expected_stage in cases:
        with _StubServer(**kwargs) as srv:
            result = _run_check(runner_dll, srv.url, code)
            assert result["ok"] is False, name
            assert result["kind"] == expected_kind, (name, result, srv.records)
            assert result["stage"] == expected_stage, (name, result)
            assert result["message"], name
            if name == "info_redirect":
                assert len(srv.records) == 1 and srv.records[0]["path"] == "/api/admin-directory/info"
            if name == "check_redirect":
                assert len(srv.records) == 2

    # 超时和连接失败与协议错误区分开。
    with _StubServer(info=(200, VALID_INFO, {}), check=lambda h: (200, b"{}", {}), delay=1.2) as srv:
        result = _run_check(runner_dll, srv.url, code, timeout_ms=250)
        assert result["ok"] is False and result["kind"] == "Timeout" and result["stage"] == 1
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
    result = _run_check(runner_dll, f"http://127.0.0.1:{closed_port}/", code)
    assert result["ok"] is False and result["kind"] == "Network" and result["stage"] == 1


def test_runner_returns_usage_error(runner_dll):
    dotnet, dll, env = runner_dll
    proc = subprocess.run([dotnet, dll, "only-one-arg"], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    assert proc.returncode == 2
    assert "usage" in proc.stderr.lower()