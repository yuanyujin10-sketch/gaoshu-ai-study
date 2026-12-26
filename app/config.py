"""全局配置：路径、AI 服务商预设、默认收费配置。"""
import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    """轻量读取项目根目录 .env（不覆盖已存在的环境变量）。"""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    try:
        for raw in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
    except OSError:
        pass


_load_dotenv()
DATA_DIR = Path(os.environ.get("GAOSHU_DATA_DIR") or (BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
PACK_ROOT = Path(os.environ.get("GAOSHU_PACK_ROOT") or (DATA_DIR / "packs"))


def _resolve_active_pack() -> Path | None:
    """Resolve an explicitly installed textbook pack; fall back to bundled data when absent."""
    candidates: list[Path] = []
    explicit = os.environ.get("GAOSHU_PACK_DIR")
    if explicit:
        candidates.append(Path(explicit))
    active_record = PACK_ROOT / "active.json"
    if active_record.exists():
        try:
            record = json.loads(active_record.read_text(encoding="utf-8-sig"))
            pack_id = str(record.get("id") or "").strip()
            rel = str(record.get("path") or "").strip()
            if rel:
                candidates.append(Path(rel) if Path(rel).is_absolute() else PACK_ROOT / rel)
            elif pack_id:
                candidates.append(PACK_ROOT / pack_id)
        except (OSError, ValueError, TypeError):
            pass
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
            if (candidate / "manifest.json").is_file() and (candidate / "data").is_dir():
                return candidate
        except OSError:
            continue
    return None


PACK_DIR = _resolve_active_pack()
if PACK_DIR:
    CONTENT_DATA_DIR = PACK_DIR / "data"
    MD_DIR = PACK_DIR / "source" if (PACK_DIR / "source").is_dir() else (BASE_DIR / "AI炼化")
else:
    CONTENT_DATA_DIR = DATA_DIR
    MD_DIR = DATA_DIR / "AI炼化" if (DATA_DIR / "AI炼化").is_dir() else (BASE_DIR / "AI炼化")
PACK_UPDATE_URL = os.environ.get("GAOSHU_PACK_UPDATE_URL") or "https://viberteach.com/static/updates/latest.json"
PACK_BASE_URL = os.environ.get("GAOSHU_PACK_BASE_URL") or "https://viberteach.com/static/packs/gaoshu-tongji-7"
STATIC_DIR = Path(__file__).resolve().parent / "static"
UI_ROOT = Path(os.environ.get("GAOSHU_UI_ROOT") or (DATA_DIR / "ui"))
UI_UPDATE_URL = os.environ.get("GAOSHU_UI_UPDATE_URL") or "https://viberteach.com/static/updates/windows-ui.json"
UI_AUTO_UPDATE = os.environ.get("GAOSHU_UI_AUTO_UPDATE", "1").lower() not in ("0", "false", "no", "off")

DB_PATH = DATA_DIR / "app.db"
KB_PATH = CONTENT_DATA_DIR / "kb.json"
CHUNKS_PATH = CONTENT_DATA_DIR / "kb_chunks.json"
PRICING_PATH = DATA_DIR / "pricing.json"
SECRET_PATH = DATA_DIR / "secret.key"
LOCAL_SETUP_PATH = DATA_DIR / "apikey_setup.json"

SESSION_DAYS = int(os.environ.get("GAOSHU_SESSION_DAYS", "30"))
MAX_UPLOAD_MB = int(os.environ.get("GAOSHU_MAX_UPLOAD_MB", "20"))
MAX_TEXT_CHARS = int(os.environ.get("GAOSHU_MAX_TEXT_CHARS", "30000"))
# 扫描版 PDF 单次上传最多 OCR 的页数（本地 OCR 较慢；超过可调大或拆分文件）
MAX_OCR_PAGES = int(os.environ.get("GAOSHU_OCR_MAX_PAGES", "30"))
# 旧付费墙开关（已废弃）：内容/功能统一按测试服、3 天试用、永久免费规则校验；保留变量避免旧配置报错
REQUIRE_PLAN = os.environ.get("GAOSHU_REQUIRE_PLAN", "0").lower() in ("1", "true", "yes", "on")

# AI 服务商预设。默认服务商 dsh：按 DeepSeek 官方 OpenAI 兼容接口预置。
# 若 DSH 有专用地址/注册页，用环境变量覆盖即可，无需改代码。
_DEEPSEEK_DEFAULTS = {
    "base_url": "https://api.deepseek.com/v1",
    # DeepSeek 当前的模型（deepseek-flash = V4.1 Flash）支持图像输入，同一模型可直接做视觉识别
    "model": "deepseek-flash",
    "vision_model": "deepseek-flash",
    "signup_url": "https://platform.deepseek.com/sign_up",
    "recharge_url": "https://platform.deepseek.com/top_up",
}

PROVIDER_PRESETS = {
    "dsh": {
        "label": "DSH 默认（DeepSeek，OpenAI 兼容）",
        "base_url": os.environ.get("DSH_BASE_URL", _DEEPSEEK_DEFAULTS["base_url"]),
        "model": os.environ.get("DSH_DEFAULT_MODEL", _DEEPSEEK_DEFAULTS["model"]),
        "vision_model": os.environ.get("DSH_VISION_MODEL", _DEEPSEEK_DEFAULTS["vision_model"]),
        "signup_url": os.environ.get("DSH_SIGNUP_URL", _DEEPSEEK_DEFAULTS["signup_url"]),
        "recharge_url": os.environ.get("DSH_RECHARGE_URL", _DEEPSEEK_DEFAULTS["recharge_url"]),
        "note": "默认服务商。如 DSH 有专用地址，请用环境变量 DSH_BASE_URL / DSH_SIGNUP_URL / DSH_RECHARGE_URL 覆盖。",
    },
    "deepseek": {
        "label": "DeepSeek 官方",
        "base_url": os.environ.get("DEEPSEEK_BASE_URL", _DEEPSEEK_DEFAULTS["base_url"]),
        "model": os.environ.get("DEEPSEEK_MODEL", _DEEPSEEK_DEFAULTS["model"]),
        "vision_model": os.environ.get("DEEPSEEK_VISION_MODEL", _DEEPSEEK_DEFAULTS["vision_model"]),
        "signup_url": _DEEPSEEK_DEFAULTS["signup_url"],
        "recharge_url": _DEEPSEEK_DEFAULTS["recharge_url"],
        "note": "DeepSeek 官方 API（纯文本模型）。",
    },
    "openai": {
        "label": "OpenAI",
        "base_url": os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        "vision_model": os.environ.get("OPENAI_VISION_MODEL", "gpt-4o-mini"),
        "signup_url": "https://platform.openai.com/signup",
        "recharge_url": "https://platform.openai.com/settings/organization/billing/overview",
        "note": "OpenAI 官方 API，需要海外网络环境。",
    },
    "custom": {
        "label": "自定义（OpenAI 兼容）",
        "base_url": "",
        "model": "",
        "vision_model": "",
        "signup_url": "",
        "recharge_url": "",
        "note": "任意 OpenAI 兼容的 API 地址。支持视觉的模型请填「视觉模型」字段。",
    },
}

DEFAULT_PRICING = {
    "plans": [
        {
            "id": "month",
            "name": "标准月卡",
            "price_cents": 1990,
            "days": 30,
            "desc": "示例价格，可在 data/pricing.json 调整",
        },
        {
            "id": "term",
            "name": "学期卡",
            "price_cents": 4990,
            "days": 150,
            "desc": "示例价格，可在 data/pricing.json 调整",
        },
    ],
    "discount": {
        "max_percent": 80,
        "referral_reward_percent": 15,
        "referee_welcome_percent": 10,
        "suggestion_reward_percent": 10,
    },
    "growth": {
        "access_gate_enabled": True,
        "trial_days": 3,
        "new_user_plan": "test",
        "feedback_required": 3,
        "share_required": 3,
        "share_url": "",
        "public_base_url": "",
    },
}
DEFAULT_GROWTH = DEFAULT_PRICING["growth"]


def load_pricing() -> dict:
    """读取收费配置；不存在时写入默认值。"""
    if not PRICING_PATH.exists():
        PRICING_PATH.write_text(
            json.dumps(DEFAULT_PRICING, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    data = json.loads(PRICING_PATH.read_text(encoding="utf-8"))
    data.setdefault("plans", DEFAULT_PRICING["plans"])
    # 早期 0 元内测套餐不能再直接开通，否则会绕过测试服/试用规则；旧数据文件里残留也过滤掉
    data["plans"] = [p for p in data.get("plans", []) if p.get("id") != "beta"]
    data.setdefault("discount", DEFAULT_PRICING["discount"])
    growth = data.setdefault("growth", {})
    for key, value in DEFAULT_GROWTH.items():
        growth.setdefault(key, value)
    return data


def save_pricing(data: dict) -> None:
    """写回收费/增长配置（管理后台用）。"""
    data = dict(data)
    data.setdefault("plans", DEFAULT_PRICING["plans"])
    data.setdefault("discount", DEFAULT_PRICING["discount"])
    growth = dict(data.get("growth") or {})
    for key, value in DEFAULT_GROWTH.items():
        growth.setdefault(key, value)
    data["growth"] = growth
    PRICING_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
