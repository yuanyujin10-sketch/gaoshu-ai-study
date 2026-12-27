"""本地版 <-> 主机账号服务（Windows / macOS 共用）。

- 服务端会话 token 和注册 Cookie：Windows 用 DPAPI，macOS 用 Keychain；
- 本地题库、API Key、上传资料和学习记录绝不上传；
- 本地旧 `local` 用户只作为数据归属占位，绑定到第一个通过服务端认证的学生账号。
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import keychain
from .config import DATA_DIR, SESSION_DAYS
from .db import connect
from .security import new_referral_code, new_token, sha256_hex
from .utils import add_days_iso, now_iso

DEFAULT_PLATFORM_URL = "https://viberteach.com/account-api"
APP_VERSION = "1.1.8.1"
PLATFORM_NAME = "windows-local"
REGISTRATION_COOKIE = "gs_registration"

if os.name == "nt":
    import ctypes.wintypes as wintypes
else:  # ctypes.wintypes 在非 Windows 上会因 VARIANT_BOOL 报错，不能顶层导入。
    wintypes = None  # type: ignore[assignment]


def client_platform() -> str:
    """当前客户端平台标识；测试或显式覆盖时可用 GAOSHU_CLIENT_PLATFORM。"""
    override = os.environ.get("GAOSHU_CLIENT_PLATFORM", "").strip()
    if override in ("windows-local", "macos-local"):
        return override
    return "macos-local" if sys.platform == "darwin" else "windows-local"


def client_platform_name() -> str:
    return "macOS 本地版" if client_platform() == "macos-local" else "Windows 本地版"


class PlatformError(Exception):
    def __init__(self, code: str, message: str, status: int = 503, detail: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.detail = detail or {"code": code, "message": message}


if os.name == "nt":

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def _dpapi(data: bytes, protect: bool) -> bytes:
        buf = ctypes.create_string_buffer(data)
        blob_in = _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        blob_out = _DataBlob()
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        if protect:
            ok = crypt32.CryptProtectData(
                ctypes.byref(blob_in), "GaoshuAI Platform", None, None, None, 0x01, ctypes.byref(blob_out)
            )
        else:
            ok = crypt32.CryptUnprotectData(
                ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
            )
        if not ok:
            raise OSError("DPAPI operation failed")
        try:
            return ctypes.string_at(blob_out.pbData, blob_out.cbData)
        finally:
            if blob_out.pbData:
                kernel32.LocalFree(blob_out.pbData)

else:

    def _dpapi(data: bytes, protect: bool) -> bytes:
        raise OSError("DPAPI unavailable on this platform")


class SecureStore:
    """平台账号凭据存储。

    - Windows：DPAPI 加密文件（保持原行为）。
    - macOS 生产：写入登录 Keychain（Swift 外壳设置 GAOSHU_KEYCHAIN=1）。
    - 测试/显式传入 path 时：使用本地 Fernet 密钥加密文件，避免测试触碰钥匙串；
      该回退只在非 Windows 的显式路径模式生效，不会在生产 macOS 外套上静默使用。
    """

    def __init__(self, path: Path | None = None):
        self.path = Path(path or (DATA_DIR / ".platform_credentials.bin"))
        self._explicit_path = path is not None
        self._file_key_path = self.path.with_name(self.path.name + ".key")

    def _uses_keychain(self) -> bool:
        return (not self._explicit_path) and keychain.enabled() and keychain.available()

    def _file_fernet(self):
        from cryptography.fernet import Fernet

        if self._file_key_path.exists():
            key = self._file_key_path.read_bytes().strip()
        else:
            key = Fernet.generate_key()
            self._file_key_path.parent.mkdir(parents=True, exist_ok=True)
            self._file_key_path.write_bytes(key)
            try:
                os.chmod(self._file_key_path, 0o600)
            except OSError:
                pass
        return Fernet(key)

    def _read(self) -> dict:
        if self._uses_keychain():
            try:
                data = {}
                token = keychain.get_password("service_token")
                cookie = keychain.get_password("registration_cookie")
                if token:
                    data["service_token"] = token
                if cookie:
                    data["registration_cookie"] = cookie
                return data
            except Exception:
                return {}
        if not self.path.exists():
            return {}
        try:
            raw = self.path.read_bytes()
            if os.name == "nt":
                raw = _dpapi(raw, False)
            else:
                raw = self._file_fernet().decrypt(raw)
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write(self, data: dict) -> None:
        if self._uses_keychain():
            for account, field in (
                ("service_token", "service_token"),
                ("registration_cookie", "registration_cookie"),
            ):
                value = data.get(field)
                if value:
                    keychain.set_password(account, str(value))
                else:
                    keychain.delete_password(account)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        encrypted = _dpapi(raw, True) if os.name == "nt" else self._file_fernet().encrypt(raw)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_bytes(encrypted)
        os.replace(tmp, self.path)

    def _update(self, **kwargs) -> None:
        data = self._read()
        for key, value in kwargs.items():
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        self._write(data)

    def token(self) -> str:
        return str(self._read().get("service_token") or "")

    def set_token(self, token: str) -> None:
        self._update(service_token=token)

    def clear_token(self) -> None:
        self._update(service_token=None)

    def registration_cookie(self) -> str:
        return str(self._read().get("registration_cookie") or "")

    def set_registration_cookie(self, value: str) -> None:
        self._update(registration_cookie=value)

    def clear_registration_cookie(self) -> None:
        self._update(registration_cookie=None)


class PlatformService:
    def __init__(self, store: SecureStore | None = None):
        self.store = store or SecureStore()
        # 一次握手内复用同一个连接，避免 Windows 上反复初始化代理探测导致每次请求数秒延迟。
        self._client = httpx.Client(timeout=12, follow_redirects=False)

    @property
    def base_url(self) -> str:
        raw = (os.environ.get("GAOSHU_PLATFORM_URL") or DEFAULT_PLATFORM_URL).strip().rstrip("/")
        try:
            from urllib.parse import urlsplit

            parts = urlsplit(raw)
            host = (parts.hostname or "").lower()
            local = host in ("localhost", "127.0.0.1", "::1")
            if (
                not parts.scheme
                or parts.username
                or parts.password
                or parts.query
                or parts.fragment
                or parts.port == 8100
                or (parts.scheme != "https" and not local)
                or (not local and parts.port not in (None, 443))
            ):
                raise ValueError("unsafe platform url")
        except (ValueError, OSError) as exc:
            raise PlatformError("bad_platform_url", "账号服务地址配置无效", 503) from exc
        return raw

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        token: str | None = None,
        cookie: str | None = None,
        timeout: float = 12,
    ) -> tuple[dict, str | None]:
        headers = {
            "User-Agent": f"GaoshuAI-Local/{APP_VERSION}",
            "X-Gaoshu-Client": client_platform(),
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        if cookie:
            headers["Cookie"] = REGISTRATION_COOKIE + "=" + cookie
        try:
            resp = self._client.request(
                method, self.base_url + path, json=json_body, headers=headers, timeout=timeout
            )
        except httpx.HTTPError as exc:
            raise PlatformError("platform_unavailable", "账号服务暂时不可用，请稍后重试", 503) from exc
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code >= 400:
            detail = data.get("detail") if isinstance(data, dict) else None
            if not isinstance(detail, dict):
                detail = {}
            code = str(detail.get("code") or "platform_error")
            message = str(detail.get("message") or "账号服务返回错误")
            raise PlatformError(code, message, resp.status_code, detail or {"code": code, "message": message})
        new_cookie = resp.cookies.get(REGISTRATION_COOKIE)
        return data if isinstance(data, dict) else {}, new_cookie

    def health(self) -> dict:
        # 首次出网会做 DNS/TLS/系统代理初始化，6 秒可能误报；健康检查幂等，放宽并重试一次。
        last: PlatformError | None = None
        for attempt in range(2):
            try:
                data, _ = self._request("GET", "/health", timeout=15)
                if data.get("ok") is not True or data.get("name") != "gaoshu-ai-study":
                    raise PlatformError("platform_unavailable", "账号服务健康检查未通过", 503)
                return data
            except PlatformError as exc:
                last = exc
                if exc.code != "platform_unavailable" or exc.status != 503:
                    raise
                if attempt == 0:
                    time.sleep(0.6)
        raise last or PlatformError("platform_unavailable", "账号服务暂时不可用，请稍后重试", 503)

    def _auth_user(self, token: str) -> dict:
        data, _ = self._request("GET", "/api/auth/me", token=token)
        user = data.get("user")
        if not isinstance(user, dict):
            raise PlatformError("bad_response", "账号服务返回数据异常", 502)
        return user

    def _must_student(self, user: dict) -> None:
        if user.get("is_admin"):
            raise PlatformError("admin_not_allowed", "管理员账号不能用于本地学生客户端", 403)

    def login(self, payload: dict) -> dict:
        data, _ = self._request("POST", "/api/auth/login", json_body=payload)
        token = str(data.get("token") or "")
        if not token:
            raise PlatformError("bad_response", "账号服务没有返回登录令牌", 502)
        user = self._auth_user(token)
        self._must_student(user)
        self.store.set_token(token)
        return user

    def me(self) -> dict | None:
        token = self.store.token()
        if not token:
            return None
        try:
            user = self._auth_user(token)
        except PlatformError as exc:
            if exc.status == 401:
                self.store.clear_token()
                raise PlatformError("session_expired", "登录已失效，请重新登录", 401) from exc
            raise
        if user.get("is_admin"):
            self.store.clear_token()
            raise PlatformError("admin_not_allowed", "管理员账号不能用于本地学生客户端", 403)
        return user

    def logout(self) -> None:
        token = self.store.token()
        if token:
            try:
                self._request("POST", "/api/auth/logout", token=token, timeout=6)
            except PlatformError:
                pass
        self.store.clear_token()

    @staticmethod
    def _client_registration_state() -> dict:
        """桌面客户端注册不再要求先分享 3 位访客；保留旧接口形状供旧前端升级。"""
        return {
            "share_link": "",
            "share_visits": 0,
            "share_required": 0,
            "share_done": True,
            "expires_at": None,
        }

    def registration_start(self) -> dict:
        self.store.clear_registration_cookie()
        return self._client_registration_state()

    def registration_status(self) -> dict:
        return self._client_registration_state()

    def register(self, payload: dict) -> dict:
        """走 8100 的桌面客户端无分享注册入口；不在本地保存密码。"""
        data, _ = self._request("POST", "/api/auth/register/client", json_body=payload)
        token = str(data.get("token") or "")
        if not token:
            raise PlatformError("bad_response", "账号服务没有返回注册令牌", 502)
        user = self._auth_user(token)
        self._must_student(user)
        self.store.clear_registration_cookie()
        self.store.set_token(token)
        return user

    def access_status(self) -> dict:
        token = self.store.token()
        if not token:
            raise PlatformError("session_expired", "请先登录", 401)
        data, _ = self._request("GET", "/api/access/status", token=token)
        return data

    def submit_survey(self, answers: dict) -> dict:
        token = self.store.token()
        if not token:
            raise PlatformError("session_expired", "请先登录", 401)
        data, _ = self._request("POST", "/api/access/survey", json_body={"answers": answers}, token=token)
        return data

    def report(self, status: str = "ready") -> None:
        token = self.store.token()
        if not token:
            return
        try:
            self._request(
                "POST",
                "/api/client/report",
                json_body={"app_version": APP_VERSION, "platform": client_platform(), "status": status},
                token=token,
                timeout=6,
            )
        except PlatformError:
            pass

    def send_feedback(self, content: str) -> bool:
        token = self.store.token()
        if not token:
            return False
        try:
            self._request("POST", "/api/feedback", json_body={"content": content[:2000]}, token=token, timeout=8)
            return True
        except PlatformError:
            return False

    @staticmethod
    def _drop_inherited_api_keys(conn, local_id: int, platform_id: str) -> None:
        mapping = conn.execute(
            "SELECT created_at FROM platform_accounts WHERE platform_user_id = ?", (platform_id,)
        ).fetchone()
        if mapping and mapping["created_at"]:
            conn.execute(
                "DELETE FROM api_keys WHERE user_id = ? AND updated_at < ?",
                (local_id, mapping["created_at"]),
            )

    def _local_user_id(self, conn, server_user: dict) -> int:
        platform_id = str(server_user.get("id") or "")
        username = str(server_user.get("username") or "").strip()
        if not platform_id or not username:
            raise PlatformError("bad_response", "账号服务没有返回有效用户信息", 502)
        mapped = conn.execute(
            "SELECT local_user_id FROM platform_accounts WHERE platform_user_id = ?", (platform_id,)
        ).fetchone()
        if mapped:
            local_id = int(mapped["local_user_id"])
            row = conn.execute("SELECT id FROM users WHERE id = ?", (local_id,)).fetchone()
            if row:
                conn.execute("UPDATE users SET is_admin = 0, plan = 'forever' WHERE id = ?", (local_id,))
                self._drop_inherited_api_keys(conn, local_id, platform_id)
                return local_id
        # 旧版本的 local 用户只作为“本机数据归属”；第一个通过服务端认证的学生账号接管它。
        legacy = conn.execute(
            "SELECT id, username FROM users WHERE username = 'local' AND id NOT IN "
            "(SELECT local_user_id FROM platform_accounts)"
        ).fetchone()
        if legacy:
            local_id = int(legacy["id"])
            if username != "local":
                try:
                    conn.execute("UPDATE users SET username = ? WHERE id = ?", (username, local_id))
                except Exception:
                    pass
            conn.execute("UPDATE users SET is_admin = 0, plan = 'forever' WHERE id = ?", (local_id,))
        else:
            candidate = username
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (candidate,)).fetchone():
                candidate = (username[:24] + "_" + platform_id[-7:])[:32]
            code = new_referral_code()
            while conn.execute("SELECT 1 FROM users WHERE referral_code = ?", (code,)).fetchone():
                code = new_referral_code()
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, is_admin, referral_code, plan, created_at) "
                "VALUES (?, ?, 0, ?, 'forever', ?)",
                (candidate, "!" + new_token(), code, now_iso()),
            )
            local_id = int(cur.lastrowid)
        if mapped:
            conn.execute(
                "UPDATE platform_accounts SET local_user_id = ?, username = ? WHERE platform_user_id = ?",
                (local_id, username, platform_id),
            )
        else:
            conn.execute(
                "INSERT INTO platform_accounts (platform_user_id, local_user_id, username, created_at) "
                "VALUES (?, ?, ?, ?)",
                (platform_id, local_id, username, datetime.now(timezone.utc).isoformat(timespec="microseconds")),
            )
        # 旧本地 profile 的 API Key 不能静默继承到新绑定/新映射的主机账号。
        # 只清理映射建立之前保存的旧 Key；用户绑定后重新保存的 Key 不受影响。
        self._drop_inherited_api_keys(conn, local_id, platform_id)
        return local_id

    def start_local_session(self, server_user: dict) -> tuple[str, dict]:
        with connect() as conn:
            local_id = self._local_user_id(conn, server_user)
            row = conn.execute("SELECT * FROM users WHERE id = ?", (local_id,)).fetchone()
            conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ?", (local_id,))
            token = new_token()
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, device_id, device_name, created_at, expires_at, revoked) "
                "VALUES (?, ?, ?, ?, ?, ?, 0)",
                (
                    sha256_hex(token),
                    local_id,
                    client_platform(),
                    client_platform_name(),
                    now_iso(),
                    add_days_iso(SESSION_DAYS),
                ),
            )
            conn.commit()
        from .deps import public_user

        return token, public_user(row)


_service_lock = threading.Lock()
_service_instance: PlatformService | None = None


def service() -> PlatformService:
    """复用同一个 httpx.Client，避免每次请求都重新建连/走代理探测。"""
    global _service_instance
    if _service_instance is None:
        with _service_lock:
            if _service_instance is None:
                _service_instance = PlatformService()
    return _service_instance


def clear_local_sessions() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions")
        conn.commit()
