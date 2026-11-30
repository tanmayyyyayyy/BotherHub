import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


DB_PATH = os.getenv("DATABASE_PATH", "./data/botherhub.sqlite3")


def connect():
    path = Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


@contextmanager
def transaction():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def loads(value, default=None):
    if value is None:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def init_db():
    with transaction() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS profiles (
            id TEXT PRIMARY KEY, label TEXT NOT NULL, profile_type TEXT NOT NULL,
            objective TEXT NOT NULL, country TEXT NOT NULL, language TEXT NOT NULL,
            preferences_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS users_email_idx ON users(email);
        CREATE TABLE IF NOT EXISTS auth_sessions (
            token_hash TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS auth_sessions_profile_idx ON auth_sessions(profile_id, expires_at);
        CREATE TABLE IF NOT EXISTS guest_sessions (
            profile_id TEXT PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
            last_active_at TEXT NOT NULL,
            research_started_at TEXT, research_json TEXT
        );
        CREATE INDEX IF NOT EXISTS guest_sessions_activity_idx ON guest_sessions(last_active_at);
        CREATE TABLE IF NOT EXISTS plans (
            id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            plan_json TEXT NOT NULL, state TEXT NOT NULL, watch_id TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS watches (
            id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            label TEXT NOT NULL, objective TEXT NOT NULL, anchor_type TEXT NOT NULL,
            anchor TEXT NOT NULL, topic TEXT, country TEXT NOT NULL, language TEXT NOT NULL,
            sources_json TEXT NOT NULL, condition_json TEXT, active INTEGER NOT NULL DEFAULT 1,
            condition_state TEXT NOT NULL DEFAULT 'armed', last_availability TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS scans (
            id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            mode TEXT NOT NULL, status TEXT NOT NULL, started_at TEXT NOT NULL,
            finished_at TEXT, error TEXT
        );
        CREATE TABLE IF NOT EXISTS scan_watches (
            scan_id TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
            watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            PRIMARY KEY(scan_id, watch_id)
        );
        CREATE INDEX IF NOT EXISTS scan_watches_watch_idx ON scan_watches(watch_id, scan_id);
        CREATE TABLE IF NOT EXISTS watch_condition_states (
            watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            provenance TEXT NOT NULL,
            condition_state TEXT NOT NULL DEFAULT 'armed',
            last_availability TEXT,
            PRIMARY KEY(watch_id, provenance)
        );
        CREATE TABLE IF NOT EXISTS provider_calls (
            id TEXT PRIMARY KEY, scan_id TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
            watch_id TEXT REFERENCES watches(id) ON DELETE SET NULL, adapter TEXT NOT NULL,
            endpoint TEXT NOT NULL, params_redacted_json TEXT NOT NULL, status_code INTEGER,
            latency_ms INTEGER, result_count INTEGER NOT NULL DEFAULT 0, credits REAL,
            credits_source TEXT NOT NULL, provenance TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS observations (
            id TEXT PRIMARY KEY, scan_id TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
            watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            adapter TEXT NOT NULL,
            source_url TEXT NOT NULL, domain TEXT NOT NULL, title TEXT NOT NULL,
            snippet TEXT, source_type TEXT NOT NULL, published_at TEXT, observed_at TEXT NOT NULL,
            content_hash TEXT NOT NULL, price_minor INTEGER, currency TEXT,
            availability TEXT, query TEXT NOT NULL, payload_json TEXT NOT NULL,
            provenance TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS observations_identity_idx ON observations(watch_id, source_url, observed_at);
        CREATE TABLE IF NOT EXISTS stories (
            id TEXT PRIMARY KEY, scan_id TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
            watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            observation_id TEXT NOT NULL REFERENCES observations(id) ON DELETE CASCADE,
            fingerprint TEXT NOT NULL, title TEXT NOT NULL, event_kind TEXT NOT NULL,
            what_changed TEXT NOT NULL, why_may_matter TEXT NOT NULL,
            counter_evidence TEXT NOT NULL, state TEXT NOT NULL,
            created_at TEXT NOT NULL, provenance TEXT NOT NULL,
            UNIQUE(scan_id, fingerprint)
        );
        CREATE TABLE IF NOT EXISTS rankings (
            profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
            priority REAL NOT NULL, evidence_score REAL NOT NULL, coverage REAL NOT NULL,
            tier TEXT NOT NULL, explanation_json TEXT NOT NULL, version TEXT NOT NULL,
            PRIMARY KEY(profile_id, story_id)
        );
        CREATE TABLE IF NOT EXISTS ripples (
            id TEXT PRIMARY KEY, story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
            hypothesis TEXT NOT NULL, mechanism TEXT NOT NULL, predicted_signal TEXT NOT NULL,
            falsifier TEXT NOT NULL, followup_query TEXT NOT NULL, state TEXT NOT NULL,
            evidence_json TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
            UNIQUE(story_id)
        );
        CREATE TABLE IF NOT EXISTS feedback (
            id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
            story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
            action TEXT NOT NULL, note TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS snapshots (
            id TEXT PRIMARY KEY, watch_id TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            observation_id TEXT NOT NULL REFERENCES observations(id) ON DELETE CASCADE,
            source_url TEXT NOT NULL, content_hash TEXT NOT NULL, observed_at TEXT NOT NULL,
            provenance TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS snapshots_rewind_idx ON snapshots(watch_id, source_url, observed_at);
        """)
        defaults = [
            ("founder", "Asha · D2C founder", "business", "business", "in", "en",
             {"interests": ["competitor", "launch", "pricing", "product"], "entities": []}),
            ("shopper", "Ravi · Shopper", "individual", "product", "in", "en",
             {"interests": ["price", "availability", "reviews"], "entities": []}),
            ("neutral", "Meera · Neutral", "individual", "news", "in", "en",
             {"interests": [], "entities": []}),
        ]
        now = datetime.now(timezone.utc).isoformat()
        # Older guests have no activity timestamp. Give them a retention window from migration.
        db.execute("""INSERT OR IGNORE INTO guest_sessions (profile_id, last_active_at)
            SELECT p.id, ? FROM profiles p
            WHERE p.label='Guest' AND p.profile_type='individual' AND EXISTS (
                SELECT 1 FROM watches w WHERE w.profile_id=p.id
                AND w.anchor_type='geo' AND w.topic='technology market trends'
                AND w.label=w.anchor || ' technology & market'
            )""", (now,))
        for row in defaults:
            db.execute("""INSERT OR IGNORE INTO profiles
                (id,label,profile_type,objective,country,language,preferences_json,created_at)
                VALUES (?,?,?,?,?,?,?,?)""", (*row[:6], dumps(row[6]), now))
