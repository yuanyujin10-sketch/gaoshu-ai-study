"""密码哈希、会话令牌、API Key 静态加密。"""
import hashlib
import hmac
import os
import secrets

try:
    # Chaquopy exposes Java to Python. The Android build stores secrets through
    # Android Keystore instead of dragging cffi/libffi into the APK.
    from java import jclass

    _ANDROID_SECURE_STORE = jclass("com.viberteach.gaoshu.SecureStore")
except Exception:
    _ANDROID_SECURE_STORE = None

if _ANDROID_SECURE_STORE is None:
    from cryptography.fernet import Fernet, InvalidToken

from .config import DATA_DIR, SECRET_PATH

_PBKDF2_ITERS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERS)
    return f"pbkdf2${_PBKDF2_ITERS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iters, salt_hex, digest_hex = stored.split("$")
        if scheme != "pbkdf2":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, AttributeError):
        return False


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_referral_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


def new_redeem_code(prefix: str = "G") -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return prefix + "-" + "".join(secrets.choice(alphabet) for _ in range(4)) + "-" + "".join(
        secrets.choice(alphabet) for _ in range(4)
    )


def _fernet():
    env_key = os.environ.get("GAOSHU_SECRET_KEY")
    if env_key:
        return Fernet(env_key.encode())
    if not SECRET_PATH.exists():
        SECRET_PATH.write_bytes(Fernet.generate_key())
    return Fernet(SECRET_PATH.read_bytes().strip())


def encrypt_secret(plain: str) -> str:
    if _ANDROID_SECURE_STORE is not None:
        return str(_ANDROID_SECURE_STORE.encrypt(plain))
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str | None:
    if _ANDROID_SECURE_STORE is not None:
        try:
            value = _ANDROID_SECURE_STORE.decrypt(token)
            return None if value is None else str(value)
        except Exception:
            return None
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:3] + "…" + key[-4:]
