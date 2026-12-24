"""SQLite 访问与建表。"""
import sqlite3
import uuid

from .config import DB_PATH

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
  last_login_at TEXT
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
CREATE TABLE IF NOT EXISTS scan_sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  image_path TEXT NOT NULL,
  meta_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scan_sessions_user ON scan_sessions(user_id, created_at);
CREATE TABLE IF NOT EXISTS mistake_folders (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  parent_id INTEGER,
  name TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mistake_folders_user ON mistake_folders(user_id, parent_id);
CREATE TABLE IF NOT EXISTS mistake_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  folder_id INTEGER,
  kind TEXT NOT NULL,
  ref_id TEXT NOT NULL,
  title TEXT,
  question_text TEXT,
  answer_text TEXT,
  image_path TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  UNIQUE(user_id, kind, ref_id)
);
CREATE INDEX IF NOT EXISTS idx_mistake_items_user ON mistake_items(user_id, folder_id);
CREATE TABLE IF NOT EXISTS mistake_relations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  source_type TEXT NOT NULL,
  source_id INTEGER NOT NULL,
  target_type TEXT NOT NULL,
  target_id INTEGER NOT NULL,
  label TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_mistake_relations_user ON mistake_relations(user_id);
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
CREATE TABLE IF NOT EXISTS schema_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS platform_accounts (
  platform_user_id TEXT PRIMARY KEY,
  local_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  username TEXT NOT NULL,
  access_done INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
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
        pa_cols = {row[1] for row in conn.execute("PRAGMA table_info(platform_accounts)")}
        if "access_done" not in pa_cols:
            conn.execute("ALTER TABLE platform_accounts ADD COLUMN access_done INTEGER NOT NULL DEFAULT 0")
        _ensure_sync_schema(conn)


# These tables are the future cloud-sync surface. The current build remains
# offline-only, but every local record gets a stable identity, timestamps and
# soft-delete marker so a later sync layer can ship without a data rewrite.
SYNC_TABLES = (
    "users",
    "sessions",
    "api_keys",
    "study_plans",
    "materials",
    "mock_exams",
    "custom_sources",
    "custom_cards",
    "mistake_folders",
    "mistake_items",
    "mistake_relations",
    "feedback",
    "support_tickets",
    "questionnaire_responses",
    "activity_logs",
    "ai_messages",
    "share_visits",
    "platform_accounts",
)


def _ensure_sync_schema(conn: sqlite3.Connection) -> None:
    for table in SYNC_TABLES:
        cols = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
        if not cols:
            continue
        for name, ddl in (
            ("sync_uuid", "TEXT"),
            ("updated_at", "TEXT NOT NULL DEFAULT ''"),
            ("deleted_at", "TEXT"),
            ("schema_version", "INTEGER NOT NULL DEFAULT 1"),
        ):
            if name not in cols:
                conn.execute(f'ALTER TABLE "{table}" ADD COLUMN {name} {ddl}')
        has_created = "created_at" in cols
        # Backfill in Python; SQLite's randomblob() is not used for the initial
        # migration because older Android SQLite builds vary in support.
        rows = conn.execute(
            f'SELECT rowid FROM "{table}" WHERE sync_uuid IS NULL OR sync_uuid = ""'
        ).fetchall()
        for row in rows:
            conn.execute(
                f'UPDATE "{table}" SET sync_uuid = ? WHERE rowid = ?',
                (uuid.uuid4().hex, row[0]),
            )
        if has_created:
            conn.execute(
                f'''UPDATE "{table}" SET updated_at = COALESCE(NULLIF(created_at, ''),
                    strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                    WHERE updated_at IS NULL OR updated_at = '' '''
            )
        else:
            conn.execute(
                f'''UPDATE "{table}" SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE updated_at IS NULL OR updated_at = '' '''
            )
        conn.execute(
            f'CREATE UNIQUE INDEX IF NOT EXISTS "idx_{table}_sync_uuid" '
            f'ON "{table}"(sync_uuid) WHERE sync_uuid IS NOT NULL'
        )
        now_expr = (
            "COALESCE(NULLIF(updated_at, ''), NULLIF(created_at, ''), "
            "strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"
            if has_created
            else "COALESCE(NULLIF(updated_at, ''), strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))"
        )
        conn.execute(
            f'''CREATE TRIGGER IF NOT EXISTS "trg_{table}_sync_insert"
                AFTER INSERT ON "{table}" FOR EACH ROW
                WHEN NEW.sync_uuid IS NULL OR NEW.sync_uuid = ''
                BEGIN
                    UPDATE "{table}"
                    SET sync_uuid = lower(hex(randomblob(16))),
                        updated_at = {now_expr},
                        schema_version = COALESCE(schema_version, 1)
                    WHERE rowid = NEW.rowid;
                END'''
        )
        conn.execute(
            f'''CREATE TRIGGER IF NOT EXISTS "trg_{table}_sync_update"
                AFTER UPDATE ON "{table}" FOR EACH ROW
                WHEN NEW.updated_at IS OLD.updated_at
                BEGIN
                    UPDATE "{table}"
                    SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE rowid = NEW.rowid;
                END'''
        )
    conn.execute(
        """INSERT INTO schema_meta(key, value, updated_at)
           VALUES ('schema_version', '1', strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
           ON CONFLICT(key) DO UPDATE SET
             value = excluded.value, updated_at = excluded.updated_at"""
    )
