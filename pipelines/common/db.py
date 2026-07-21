"""SQLite persistence for JobFight — connection, schema, transactions.

One shared DB (default data/jobfight.db) holds every scraped job with dedup +
first_seen/last_seen dates, plus subscribers and per-user send history. All
timestamps are ISO-8601 UTC strings so lexicographic order == chronological.

Engine is behind this thin module so a future swap to Postgres is localized.
"""
from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from typing import Iterator

from .config import Config

log = logging.getLogger("pipelines")
SCHEMA_VERSION = 3

# --------------------------------------------------------------------------- #
# Schema (idempotent). jobs.dedup_key == Posting.dedup_key() is THE identity.
# --------------------------------------------------------------------------- #
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS jobs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    dedup_key           TEXT    NOT NULL UNIQUE,
    content_hash        TEXT,
    source              TEXT    NOT NULL,
    external_id         TEXT,
    title               TEXT    NOT NULL,
    company             TEXT,
    apply_url           TEXT,
    posted_at           TEXT,
    location_raw        TEXT    DEFAULT '',
    region_raw          TEXT    DEFAULT '',
    remote_flag         INTEGER NOT NULL DEFAULT 0,
    work_mode           TEXT    DEFAULT '',
    role_category       TEXT    DEFAULT '',
    opportunity_type    TEXT    DEFAULT '',
    experience_required TEXT    DEFAULT '',
    seniority           TEXT    DEFAULT '',
    required_skills     TEXT    DEFAULT '',
    is_fresher          INTEGER NOT NULL DEFAULT 0,
    india_eligible      TEXT    DEFAULT 'Maybe',
    graduation_batch    TEXT    DEFAULT '',
    salary_min          REAL,
    salary_max          REAL,
    salary_currency     TEXT    DEFAULT '',
    salary_display      TEXT    DEFAULT '',
    salary_raw          TEXT    DEFAULT '',
    deadline            TEXT,
    description         TEXT    DEFAULT '',
    tags                TEXT    DEFAULT '[]',
    status              TEXT    NOT NULL DEFAULT 'active',
    first_seen_at       TEXT    NOT NULL,
    last_seen_at        TEXT    NOT NULL,
    discovered_at       TEXT    NOT NULL,
    last_verified_at    TEXT,
    expires_at          TEXT,
    raw_json            TEXT,
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_active_firstseen ON jobs(first_seen_at) WHERE status='active';
CREATE INDEX IF NOT EXISTS idx_jobs_active_lastseen  ON jobs(last_seen_at)  WHERE status='active';
CREATE INDEX IF NOT EXISTS idx_jobs_filter ON jobs(status, role_category, is_fresher, india_eligible, first_seen_at);

CREATE TABLE IF NOT EXISTS job_categories (
    slug        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 999,
    active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS category_aliases (
    alias          TEXT PRIMARY KEY,
    category_slug  TEXT NOT NULL REFERENCES job_categories(slug) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS job_category_assignments (
    job_id           INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    category_slug    TEXT    NOT NULL REFERENCES job_categories(slug) ON DELETE CASCADE,
    bucket           TEXT    NOT NULL CHECK(bucket IN ('internship', 'fresher_job')),
    confidence       REAL    NOT NULL DEFAULT 1.0,
    primary_category INTEGER NOT NULL DEFAULT 0,
    assigned_at      TEXT    NOT NULL,
    PRIMARY KEY(job_id, category_slug, bucket)
);
CREATE INDEX IF NOT EXISTS idx_job_cat_lookup
    ON job_category_assignments(category_slug, bucket, job_id);
CREATE INDEX IF NOT EXISTS idx_job_cat_job
    ON job_category_assignments(job_id);

INSERT OR IGNORE INTO job_categories(slug, name, sort_order) VALUES
    ('software_development', 'Software Development', 10),
    ('data_ai_ml', 'Data / AI / ML', 20),
    ('business_analytics_bi', 'Business Analytics / BI', 30),
    ('hr_recruiting', 'HR / Recruiting', 40),
    ('operations_founders_office', 'Operations / Founder''s Office', 50),
    ('product_pm', 'Product / PM', 60),
    ('marketing_growth', 'Marketing / Growth', 70),
    ('sales_bd', 'Sales / BD', 80),
    ('finance_accounting', 'Finance / Accounting', 90),
    ('design_creative', 'Design / UI / UX / Creative', 100),
    ('content_writing', 'Content / Writing', 110),
    ('customer_success_support', 'Customer Success / Support', 120),
    ('mechanical_core', 'Mechanical / Core Engineering', 130),
    ('hardware_vlsi_embedded', 'Hardware / VLSI / Embedded', 140),
    ('other', 'Other', 999);

CREATE VIEW IF NOT EXISTS v_jobs_by_category AS
SELECT
    c.slug AS category_slug,
    c.name AS category_name,
    a.bucket,
    j.*
FROM job_category_assignments a
JOIN job_categories c ON c.slug = a.category_slug
JOIN jobs j ON j.id = a.job_id;

CREATE VIEW IF NOT EXISTS v_category_internships AS
SELECT * FROM v_jobs_by_category WHERE bucket = 'internship';

CREATE VIEW IF NOT EXISTS v_category_fresher_jobs AS
SELECT * FROM v_jobs_by_category WHERE bucket = 'fresher_job';

CREATE TABLE IF NOT EXISTS blocked_companies (
    company_name     TEXT PRIMARY KEY,
    normalized_name  TEXT NOT NULL UNIQUE,
    reason           TEXT NOT NULL DEFAULT '',
    scope            TEXT NOT NULL DEFAULT 'email',
    active           INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT OR IGNORE INTO blocked_companies(company_name, normalized_name, reason, scope) VALUES
    ('NayePankh Foundation', 'nayepankh foundation', 'blocked foundation/noisy reposts', 'email'),
    ('Naye Pankh Foundation', 'naye pankh foundation', 'blocked foundation/noisy reposts', 'email'),
    ('Queens Of Change Foundation', 'queens of change foundation', 'blocked foundation/noisy reposts', 'email'),
    ('Queen Of Change Foundation', 'queen of change foundation', 'blocked foundation/noisy reposts', 'email'),
    ('She Can Foundation', 'she can foundation', 'blocked foundation/noisy reposts', 'email'),
    ('InAmigos Foundation', 'inamigos foundation', 'blocked foundation/noisy reposts', 'email');

CREATE TABLE IF NOT EXISTS job_quality (
    job_id          INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
    score           INTEGER NOT NULL DEFAULT 0,
    email_eligible  INTEGER NOT NULL DEFAULT 0,
    blocked         INTEGER NOT NULL DEFAULT 0,
    blocked_reason  TEXT    DEFAULT '',
    reasons         TEXT    DEFAULT '[]',
    scored_at       TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_job_quality_email
    ON job_quality(email_eligible, score);

CREATE VIEW IF NOT EXISTS v_jobs_by_category_quality AS
SELECT
    vc.*,
    COALESCE(q.score, 0) AS email_quality_score,
    COALESCE(q.email_eligible, 0) AS email_eligible,
    COALESCE(q.blocked, 0) AS blocked,
    COALESCE(q.blocked_reason, '') AS blocked_reason
FROM v_jobs_by_category vc
LEFT JOIN job_quality q ON q.job_id = vc.id;

CREATE TABLE IF NOT EXISTS job_sources (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dedup_key     TEXT    NOT NULL,
    source        TEXT    NOT NULL,
    external_id   TEXT,
    source_url    TEXT,
    posted_at     TEXT,
    first_seen_at TEXT    NOT NULL,
    last_seen_at  TEXT    NOT NULL,
    UNIQUE(source, external_id)
);
CREATE INDEX IF NOT EXISTS idx_job_sources_key ON job_sources(dedup_key);

CREATE TABLE IF NOT EXISTS subscribers (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    email          TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    name           TEXT    DEFAULT '',
    roles          TEXT    NOT NULL DEFAULT '',
    location       TEXT    DEFAULT '',
    boost_aiml     INTEGER NOT NULL DEFAULT 0,
    strict         INTEGER NOT NULL DEFAULT 1,
    top_n          INTEGER NOT NULL DEFAULT 20,
    cooldown_hours REAL    NOT NULL DEFAULT 24.0,
    last_sent_at   TEXT,
    active         INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_subscribers_active ON subscribers(active);

CREATE TABLE IF NOT EXISTS sends (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    subscriber_id  INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
    job_id         INTEGER          REFERENCES jobs(id) ON DELETE SET NULL,
    dedup_key      TEXT    NOT NULL,
    sent_at        TEXT    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'sent',
    subject        TEXT,
    job_title      TEXT,
    job_company    TEXT,
    job_apply_url  TEXT,
    UNIQUE(subscriber_id, dedup_key)
);
CREATE INDEX IF NOT EXISTS idx_sends_sub_key  ON sends(subscriber_id, dedup_key);
CREATE INDEX IF NOT EXISTS idx_sends_sub_sent ON sends(subscriber_id, sent_at);
"""


def connect(cfg: Config) -> sqlite3.Connection:
    """Open (creating if needed) the shared jobs DB, set pragmas, init schema."""
    path = cfg.db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=cfg.db_busy_timeout)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute(f"PRAGMA busy_timeout={int(cfg.db_busy_timeout * 1000)};")
    init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Create tables/indexes if absent (idempotent) and stamp schema version."""
    conn.executescript(SCHEMA_SQL)
    conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                 (str(SCHEMA_VERSION),))
    conn.commit()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """One explicit write transaction: commit on success, rollback on error."""
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
