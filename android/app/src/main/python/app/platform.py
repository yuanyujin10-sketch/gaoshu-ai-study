"""Android 离线版本地账号服务（替代 Windows DPAPI/8100 平台握手）。

账号和数据只保存在本机；不访问 8100 或任何云账号服务。
以后如需云同步，可把这里的本地 user_id 映射到远端账号。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import DATA_DIR, SESSION_DAYS
from .db import connect
from .deps import public_user
from .growth import gate_status
from .security import (
    decrypt_secret,
    encrypt_secret,
    hash_password,
    new_referral_code,
    new_token,
    sha256_hex,
    verify_password,
)
from .utils import add_days_iso, now_iso

APP_VERSION = "1.1.4-android-poc"
PLATFORM_NAME = "android-local"
USERNAME_RE = re.compile(r"^[A-Za-z0-9_\u4e00-\u9fff]{2,32}$")


class PlatformError(Exception):
    def __init__(self, code: str, message: str, status: int = 503, detail: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.detail = detail or {"code": code, "message": message}


class LocalTokenStore:
    """Encrypted local token file; no Windows DPAPI."""

    def __init__(self, path: Path | None = None):
        self.path = Path(path or (DATA_DIR / ".mobile_session_token"))

    def token(self) -> str:
        if not self.path.exists():
            return ""
        try:
            value = decrypt_secret(self.path.read_text(encoding="utf-8").strip())
            return value or ""
        except (OSError, ValueError):
            return ""

    def set_token(self, token: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(encrypt_secret(token), encoding="utf-8")

    def clear_token(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def registration_cookie(self) -> str:
        return ""

    def set_registration_cookie(self, value: str) -> None:
        pass

    def clear_registration_cookie(self) -> None:
        pass


class PlatformService:
    def __init__(self, store: LocalTokenStore | None = None):
        self.store = store or LocalTokenStore()

    def _user_by_token(self, token: str) -> dict | None:
        if not token:
            return None
        with connect() as conn:
            row = conn.execute(
                """
                SELECT u.*
                FROM sessions s JOIN users u ON u.id = s.user_id
                WHERE s.token_hash = ? AND s.revoked = 0 AND s.expires_at > ?
                """,
                (sha256_hex(token), now_iso()),
            ).fetchone()
        return dict(row) if row else None

    def _require_user(self) -> dict:
        token = self.store.token()
        user = self._user_by_token(token) if token else None
        if not user:
            self.store.clear_token()
            raise PlatformError("session_expired", "登录已失效，请重新登录", 401)
        return user

    def health(self) -> dict:
        return {"ok": True, "name": "gaoshu-ai-study"}

    def me(self) -> dict | None:
        token = self.store.token()
        if not token:
            return None
        user = self._user_by_token(token)
        if user is None:
            self.store.clear_token()
            raise PlatformError("session_expired", "登录已失效，请重新登录", 401)
        return public_user(user)

    def _authenticate(self, username: str, password: str) -> dict:
        with connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", ((username or "").strip(),)
            ).fetchone()
        if not row or not verify_password(password or "", row["password_hash"]):
            raise PlatformError("bad_credentials", "用户名或密码错误", 401)
        if row["is_admin"]:
            raise PlatformError("admin_not_allowed", "本地版不接受管理员账号登录", 403)
        return public_user(row)

    def login(self, payload: dict) -> dict:
        return self._authenticate(payload.get("username", ""), payload.get("password", ""))

    def register(self, payload: dict) -> dict:
        username = str(payload.get("username") or "").strip()
        password = str(payload.get("password") or "")
        if not USERNAME_RE.match(username):
            raise PlatformError("bad_username", "用户名需为 2-32 位中文/字母/数字/下划线", 400)
        if len(password) < 6:
            raise PlatformError("bad_password", "密码至少 6 位", 400)
        email = (str(payload.get("email") or "").strip() or None)
        question = str(payload.get("recovery_question") or "").strip()
        answer = str(payload.get("recovery_answer") or "").strip()
        recovery = hash_password(answer) if question and len(answer) >= 2 else None
        with connect() as conn:
            if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise PlatformError("user_exists", "用户名已被注册", 409)
            code = new_referral_code()
            while conn.execute("SELECT 1 FROM users WHERE referral_code = ?", (code,)).fetchone():
                code = new_referral_code()
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, email, recovery_question, "
                "recovery_answer_hash, is_admin, referral_code, plan, created_at) "
                "VALUES (?, ?, ?, ?, ?, 0, ?, 'forever', ?)",
                (
                    username,
                    hash_password(password),
                    email,
                    question or None,
                    recovery if question else None,
                    code,
                    now_iso(),
                ),
            )
            user_id = int(cur.lastrowid)
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return public_user(row)

    def start_local_session(self, server_user: dict) -> tuple[str, dict]:
        user_id = int(server_user["id"])
        token = new_token()
        device_id = str(server_user.get("device_id") or "android-local")[:128]
        device_name = str(server_user.get("device_name") or "Android 本地版")[:80]
        with connect() as conn:
            conn.execute("UPDATE sessions SET revoked = 1 WHERE user_id = ? AND revoked = 0", (user_id,))
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, device_id, device_name, created_at, expires_at, revoked) "
                "VALUES (?, ?, ?, ?, ?, ?, 0)",
                (sha256_hex(token), user_id, device_id, device_name, now_iso(), add_days_iso(SESSION_DAYS)),
            )
            conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), user_id))
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        self.store.set_token(token)
        return token, public_user(row)

    def logout(self) -> None:
        token = self.store.token()
        if token:
            with connect() as conn:
                conn.execute(
                    "UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (sha256_hex(token),)
                )
                conn.commit()
        self.store.clear_token()

    def access_status(self) -> dict:
        user = self._require_user()
        return gate_status(int(user["id"]))

    def submit_survey(self, answers: dict) -> dict:
        # Local mode has no share/registration gate; keep a harmless response.
        return self.access_status()

    def registration_start(self) -> dict:
        return {
            "share_link": "",
            "share_visits": 0,
            "share_required": 0,
            "share_done": True,
            "expires_at": None,
        }

    def registration_status(self) -> dict:
        return self.registration_start()

    def report(self, status: str = "ready") -> None:
        return None

    def send_feedback(self, content: str) -> bool:
        return False


def service() -> PlatformService:
    return PlatformService()


def clear_local_sessions() -> None:
    with connect() as conn:
        conn.execute("UPDATE sessions SET revoked = 1")
        conn.commit()
