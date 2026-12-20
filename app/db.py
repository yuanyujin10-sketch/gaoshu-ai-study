"""SQLite 访问与建表。"""
import sqlite3
from contextlib import closing

from .config import DB_PATH
from .control_store import CONTROL_SCHEMA

# 旧版从未使用 user_version。只有完成本地审核或确认为无历史管理员的库才可标记。
ADMIN_VERSION = 1
ADMIN_TRACES = "is_admin IS NOT 0 OR plan = 'admin'"
REVIEW_REQUIRED = (
    "检测到未审核的旧管理员或管理员套餐，已停止启动。请停服并在服务器本机运行 "
    "python -B -m app.manage admin-migrate 预览后确认迁移。"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  email TEXT,
  recovery_question TEXT,
  recovery_answer_hash TEXT,
  is_admin INTEGER NOT NULL DEFAULT 0,
  referral_code TEXT NOT NULL UNIQUE,
  referred_by INTEGER,
  discount_percent INTEGER NOT NULL DEFAULT 0,
  plan TEXT NOT NULL DEFAULT 'free',
  plan_expires_at TEXT,
  created_at TEXT NOT NULL,
  last_login_at TEXT,
  account_status TEXT NOT NULL DEFAULT 'active',
  account_version INTEGER NOT NULL DEFAULT 1,
  deleted_from TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  device_id TEXT NOT NULL,
  device_name TEXT,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, revoked);
-- 独立桌面管理工具的只读会话：与网页 sessions 完全分离，只保存令牌摘要、用户与绝对过期时间。
CREATE TABLE IF NOT EXISTS admin_directory_sessions (
  token_hash TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_admin_directory_sessions_user ON admin_directory_sessions(user_id);
-- 管理员改密、重置口令或被撤销管理员身份时立即吊销其全部工具会话。
CREATE TRIGGER IF NOT EXISTS trg_admin_directory_sessions_invalidate
AFTER UPDATE OF password_hash, is_admin ON users
WHEN OLD.password_hash IS NOT NEW.password_hash OR OLD.is_admin IS NOT NEW.is_admin
BEGIN
  DELETE FROM admin_directory_sessions WHERE user_id = OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_admin_directory_sessions_delete
AFTER DELETE ON users
BEGIN
  DELETE FROM admin_directory_sessions WHERE user_id = OLD.id;
END;
-- 账号资料/状态任一变动只自增一次版本；除纯口令更新外，撤销全部普通网页会话。
-- 纯口令变更是否保留当前会话由业务显式处理（自助改密保留当前，重置撤销全部）。
CREATE TRIGGER IF NOT EXISTS trg_users_account_version
AFTER UPDATE OF username, email, password_hash, account_status, is_admin ON users
WHEN OLD.username IS NOT NEW.username
  OR OLD.email IS NOT NEW.email
  OR OLD.password_hash IS NOT NEW.password_hash
  OR OLD.account_status IS NOT NEW.account_status
  OR OLD.is_admin IS NOT NEW.is_admin
BEGIN
  UPDATE users SET account_version = COALESCE(OLD.account_version, 1) + 1 WHERE id = OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_users_revoke_sessions
AFTER UPDATE OF username, email, account_status, is_admin ON users
WHEN OLD.account_status IS NOT NEW.account_status
  OR OLD.is_admin IS NOT NEW.is_admin
  OR (OLD.is_admin = 0 AND (OLD.username IS NOT NEW.username OR OLD.email IS NOT NEW.email))
BEGIN
  UPDATE sessions SET revoked = 1 WHERE user_id = OLD.id AND revoked = 0;
END;
CREATE TRIGGER IF NOT EXISTS trg_admin_directory_sessions_account_status
AFTER UPDATE OF account_status ON users
WHEN OLD.account_status IS NOT NEW.account_status
BEGIN
  DELETE FROM admin_directory_sessions WHERE user_id = OLD.id;
END;
CREATE TABLE IF NOT EXISTS api_keys (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  provider TEXT NOT NULL,
  base_url TEXT NOT NULL,
  model TEXT NOT NULL,
  vision_model TEXT,
  key_cipher TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS study_plans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  exam_date TEXT,
  focus TEXT,
  section_ids TEXT,
  material_ids TEXT,
  content TEXT NOT NULL,
  ai_used INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS materials (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  filename TEXT NOT NULL,
  excerpt TEXT,
  text_len INTEGER NOT NULL DEFAULT 0,
  analysis_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mock_exams (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  config_json TEXT NOT NULL,
  questions_json TEXT NOT NULL,
  question_count INTEGER NOT NULL DEFAULT 0,
  target_minutes INTEGER NOT NULL DEFAULT 0,
  estimated_minutes INTEGER NOT NULL DEFAULT 0,
  pdf_filename TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  content TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  reward_percent INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  decided_at TEXT
);
CREATE TABLE IF NOT EXISTS referrals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  referrer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  referee_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL,
  rewarded_at TEXT
);
CREATE TABLE IF NOT EXISTS redeem_codes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  kind TEXT NOT NULL,
  value INTEGER NOT NULL,
  note TEXT,
  max_uses INTEGER NOT NULL DEFAULT 1,
  used_count INTEGER NOT NULL DEFAULT 0,
  expires_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS redemptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code_id INTEGER NOT NULL REFERENCES redeem_codes(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL,
  UNIQUE(code_id, user_id)
);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  plan_id TEXT NOT NULL,
  plan_name TEXT NOT NULL,
  days INTEGER NOT NULL,
  list_cents INTEGER NOT NULL,
  discount_percent INTEGER NOT NULL DEFAULT 0,
  final_cents INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL,
  paid_at TEXT,
  note TEXT
);
CREATE TABLE IF NOT EXISTS support_tickets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  category TEXT NOT NULL DEFAULT '其他',
  title TEXT NOT NULL DEFAULT '用户反馈',
  severity TEXT NOT NULL DEFAULT '中',
  raw_text TEXT NOT NULL,
  organized_md TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  admin_note TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS custom_sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  filename TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'processing',
  error TEXT,
  card_count INTEGER NOT NULL DEFAULT 0,
  page_count INTEGER NOT NULL DEFAULT 0,
  original_path TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_custom_sources_user ON custom_sources(user_id, id);
CREATE TABLE IF NOT EXISTS custom_cards (
  id TEXT PRIMARY KEY,
  source_id INTEGER NOT NULL REFERENCES custom_sources(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL DEFAULT 0,
  page_no INTEGER,
  page_y0 REAL,
  page_y1 REAL,
  image_filename TEXT NOT NULL,
  title TEXT,
  text TEXT,
  solution TEXT,
  section_id TEXT,
  tags_json TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_custom_cards_user ON custom_cards(user_id, source_id);
-- 匿名注册前置分享：注册前凭证（仅存私密令牌摘要）与独立访客计数；
-- 访客记录只存 sha256_hex(公开分享码+":"+访客Cookie) 脱敏摘要，不保存客户端原文或真实 IP。
CREATE TABLE IF NOT EXISTS registration_shares (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  token_hash TEXT NOT NULL UNIQUE,
  share_code TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_registration_shares_expires ON registration_shares(expires_at);
CREATE TABLE IF NOT EXISTS registration_share_visits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  share_id INTEGER NOT NULL REFERENCES registration_shares(id) ON DELETE CASCADE,
  visitor_token TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(share_id, visitor_token)
);
CREATE INDEX IF NOT EXISTS idx_registration_share_visits_share ON registration_share_visits(share_id);
-- 仅通过匿名分享注册的新普通账号在此登记，注册后须填写问卷；历史 users 无记录全部豁免。
-- public_code 仅保存注册成功时已消费的原公开分享码（可空 UNIQUE），供旧链接静态跳到落地页。
CREATE TABLE IF NOT EXISTS registration_gates (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  public_code TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS share_visits (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  visitor_token TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(user_id, visitor_token)
);
CREATE TABLE IF NOT EXISTS questionnaire_responses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
  answers_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_questionnaire_user ON questionnaire_responses(user_id);
CREATE TABLE IF NOT EXISTS activity_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  action TEXT NOT NULL,
  detail TEXT,
  page TEXT,
  meta_json TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_activity_user_time ON activity_logs(user_id, created_at);
CREATE TABLE IF NOT EXISTS ai_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  session_id TEXT NOT NULL,
  mode TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  page_context TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_messages_user_time ON ai_messages(user_id, mode, created_at);
CREATE INDEX IF NOT EXISTS idx_ai_messages_session ON ai_messages(user_id, mode, session_id);
CREATE TABLE IF NOT EXISTS site_settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
-- 学习端/管理端联动数据实例标记：同一 app.db 内的单行随机非秘密实例码。
-- 不占用 PRAGMA user_version，也不依赖任何账号或密钥。
CREATE TABLE IF NOT EXISTS study_instance (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  instance_id TEXT NOT NULL
);
""" + CONTROL_SCHEMA


def user_columns(conn: sqlite3.Connection) -> set[str]:
    return {row[1] for row in conn.execute("PRAGMA table_info(users)")}


def optional_user_columns(conn: sqlite3.Connection) -> list[str]:
    """按旧库实际列结构挑选可选的账号状态列，避免对未迁移旧表直接查询新列。"""
    cols = user_columns(conn)
    return [name for name in ("account_status", "account_version", "deleted_from") if name in cols]


def account_is_active(row) -> bool:
    """旧库尚未增列时，或旧查询行缺少 account_status 字段时，按 active 兼容。"""
    try:
        keys = row.keys()
    except AttributeError:
        return False
    if "account_status" not in keys:
        return True
    return row["account_status"] == "active"


def open_database(mode: str) -> sqlite3.Connection:
    """初始化、业务和事务内备份用原始连接；停服预览用 readonly_db.open_readonly。"""
    conn = sqlite3.connect(f"{DB_PATH.resolve().as_uri()}?mode={mode}", uri=True, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def connect() -> sqlite3.Connection:
    conn = open_database("rwc")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def admin_version(conn: sqlite3.Connection) -> int:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, ADMIN_VERSION):
        raise RuntimeError("数据库版本不兼容，已拒绝操作")
    return version


def mark_admin_reviewed(conn: sqlite3.Connection) -> None:
    conn.execute(f"PRAGMA user_version = {ADMIN_VERSION}")


def session_role_allowed(conn: sqlite3.Connection, is_admin: int) -> bool:
    """即使应用启动生命周期被跳过，也不能签发或使用未审核的管理员会话。"""
    return is_admin == 0 or (is_admin == 1 and admin_version(conn) == ADMIN_VERSION)


def init_db() -> None:
    with closing(open_database("rwc")) as conn, conn:
        # executescript 会先提交已有事务；把 BEGIN 放进脚本，建表与审核标记一起提交或回滚。
        conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
        if admin_version(conn) == 0:
            if conn.execute(f"SELECT 1 FROM users WHERE {ADMIN_TRACES} LIMIT 1").fetchone():
                raise RuntimeError(REVIEW_REQUIRED)
            mark_admin_reviewed(conn)
        # 增量迁移：旧库 users 补齐账号状态/版本/软删来源列（默认值即旧账号 active、版本 1）。
        users_cols = user_columns(conn)
        if "account_status" not in users_cols:
            conn.execute("ALTER TABLE users ADD COLUMN account_status TEXT NOT NULL DEFAULT 'active'")
        if "account_version" not in users_cols:
            conn.execute("ALTER TABLE users ADD COLUMN account_version INTEGER NOT NULL DEFAULT 1")
        if "deleted_from" not in users_cols:
            conn.execute("ALTER TABLE users ADD COLUMN deleted_from TEXT")
        # 轻量迁移：老库补上计划报告的考点/资料引用
        cols = {row[1] for row in conn.execute("PRAGMA table_info(study_plans)")}
        if "section_ids" not in cols:
            conn.execute("ALTER TABLE study_plans ADD COLUMN section_ids TEXT")
        if "material_ids" not in cols:
            conn.execute("ALTER TABLE study_plans ADD COLUMN material_ids TEXT")
        cc_cols = {row[1] for row in conn.execute("PRAGMA table_info(custom_cards)")}
        if "solution" not in cc_cols:
            conn.execute("ALTER TABLE custom_cards ADD COLUMN solution TEXT")
        if "page_y0" not in cc_cols:
            conn.execute("ALTER TABLE custom_cards ADD COLUMN page_y0 REAL")
        if "page_y1" not in cc_cols:
            conn.execute("ALTER TABLE custom_cards ADD COLUMN page_y1 REAL")
        cs_cols = {row[1] for row in conn.execute("PRAGMA table_info(custom_sources)")}
        if "original_path" not in cs_cols:
            conn.execute("ALTER TABLE custom_sources ADD COLUMN original_path TEXT")
        # 最后再初始化实例码与宿主标记文件；任何核验相关失败都不阻断旧版启动/功能。
        from . import study_link
        study_link.initialize_instance(conn)
