"""Write path: idempotently upsert enriched Postings into the jobs DB.

- Insert new jobs (first_seen = last_seen = discovered = now, status=active).
- On dedup_key conflict: bump last_seen/last_verified, refresh volatile fields,
  KEEP first_seen, resurrect expired->active.
- Record every board sighting in job_sources.
- Expire jobs no longer seen — but ONLY for sources actually observed this run
  (a failed source never expires its jobs) and only past an N-day grace window.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
from datetime import timedelta
from typing import List, Set, Tuple

from . import category_taxonomy, db, job_quality
from .config import Config
from .models import Posting
from .utils import now_utc

log = logging.getLogger("pipelines")


def _iso(dt) -> str:
    return dt.isoformat() if dt else None


def _content_hash(p: Posting) -> str:
    blob = "|".join([
        (p.title or ""), (p.company or ""), (p.location_raw or ""),
        (p.description_text or "")[:500], (p.salary_display or p.salary_raw or ""),
    ]).lower()
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def posting_to_db_row(p: Posting, now_iso: str) -> dict:
    """Map an enriched Posting to typed jobs columns (raw values, not display)."""
    try:
        raw = json.dumps(dataclasses.asdict(p), default=str, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        raw = None
    return {
        "dedup_key": p.dedup_key(),
        "content_hash": _content_hash(p),
        "source": p.source or "",
        "external_id": str(p.external_id or ""),
        "title": p.title or "",
        "company": p.company or "",
        "apply_url": p.apply_url or "",
        "posted_at": _iso(p.posted_date),
        "location_raw": p.location_raw or "",
        "region_raw": p.region_raw or "",
        "remote_flag": 1 if p.remote_flag else 0,
        "work_mode": p.work_mode or "",
        "role_category": p.role_category or "",
        "opportunity_type": p.opportunity_type or "",
        "experience_required": p.experience_required or "",
        "seniority": p.seniority_raw or "",
        "required_skills": p.required_skills or "",
        "is_fresher": 1 if p.is_fresher else 0,
        "india_eligible": p.india_eligible or "Maybe",
        "graduation_batch": p.graduation_batch or "",
        "salary_min": p.salary_min,
        "salary_max": p.salary_max,
        "salary_currency": p.salary_currency or "",
        "salary_display": p.salary_display or "",
        "salary_raw": p.salary_raw or "",
        "deadline": _iso(p.deadline),
        "description": p.description_text or "",
        "tags": json.dumps(p.tags or [], ensure_ascii=False),
        "raw_json": raw,
        "now": now_iso,
    }


_UPSERT = """
INSERT INTO jobs (
    dedup_key, content_hash, source, external_id, title, company, apply_url,
    posted_at, location_raw, region_raw, remote_flag, work_mode, role_category,
    opportunity_type, experience_required, seniority, required_skills, is_fresher,
    india_eligible, graduation_batch, salary_min, salary_max, salary_currency,
    salary_display, salary_raw, deadline, description, tags, raw_json,
    status, first_seen_at, last_seen_at, discovered_at, last_verified_at,
    created_at, updated_at
) VALUES (
    :dedup_key, :content_hash, :source, :external_id, :title, :company, :apply_url,
    :posted_at, :location_raw, :region_raw, :remote_flag, :work_mode, :role_category,
    :opportunity_type, :experience_required, :seniority, :required_skills, :is_fresher,
    :india_eligible, :graduation_batch, :salary_min, :salary_max, :salary_currency,
    :salary_display, :salary_raw, :deadline, :description, :tags, :raw_json,
    'active', :now, :now, :now, :now, :now, :now
)
ON CONFLICT(dedup_key) DO UPDATE SET
    content_hash=excluded.content_hash, source=excluded.source,
    external_id=excluded.external_id, title=excluded.title, company=excluded.company,
    apply_url=excluded.apply_url, posted_at=excluded.posted_at,
    location_raw=excluded.location_raw, region_raw=excluded.region_raw,
    remote_flag=excluded.remote_flag, work_mode=excluded.work_mode,
    role_category=excluded.role_category, opportunity_type=excluded.opportunity_type,
    experience_required=excluded.experience_required, seniority=excluded.seniority,
    required_skills=excluded.required_skills, is_fresher=excluded.is_fresher,
    india_eligible=excluded.india_eligible, graduation_batch=excluded.graduation_batch,
    salary_min=excluded.salary_min, salary_max=excluded.salary_max,
    salary_currency=excluded.salary_currency, salary_display=excluded.salary_display,
    salary_raw=excluded.salary_raw, deadline=excluded.deadline,
    description=excluded.description, tags=excluded.tags, raw_json=excluded.raw_json,
    last_seen_at=excluded.last_seen_at, last_verified_at=excluded.last_verified_at,
    updated_at=CASE WHEN jobs.content_hash != excluded.content_hash
                    THEN excluded.updated_at ELSE jobs.updated_at END,
    status='active'
    -- first_seen_at / discovered_at intentionally NOT overwritten
;
"""

_SRC = """
INSERT INTO job_sources (dedup_key, source, external_id, source_url, posted_at,
                         first_seen_at, last_seen_at)
VALUES (:dedup_key, :source, :external_id, :apply_url, :posted_at, :now, :now)
ON CONFLICT(source, external_id) DO UPDATE SET
    dedup_key=excluded.dedup_key, source_url=excluded.source_url,
    posted_at=excluded.posted_at, last_seen_at=excluded.last_seen_at;
"""

_ASSIGNMENT = """
INSERT OR REPLACE INTO job_category_assignments (
    job_id, category_slug, bucket, confidence, primary_category, assigned_at
) VALUES (?, ?, ?, ?, ?, ?);
"""

_QUALITY = """
INSERT OR REPLACE INTO job_quality (
    job_id, score, email_eligible, blocked, blocked_reason, reasons, scored_at
) VALUES (?, ?, ?, ?, ?, ?, ?);
"""


def _assignment_rows(job_id: int, row: dict, now_iso: str) -> list[tuple]:
    slugs = category_taxonomy.assign_categories(
        title=row.get("title", ""),
        description=row.get("description", ""),
        role_category=row.get("role_category", ""),
        required_skills=row.get("required_skills", ""),
        tags=row.get("tags", ""),
    )
    bucket = category_taxonomy.bucket_for_job(
        title=row.get("title", ""),
        opportunity_type=row.get("opportunity_type", ""),
    )
    return [
        (job_id, slug, bucket, 1.0, 1 if i == 0 else 0, now_iso)
        for i, slug in enumerate(slugs)
    ]


def _blocked_company_names(conn) -> list[str]:
    return [
        r["company_name"]
        for r in conn.execute(
            "SELECT company_name FROM blocked_companies WHERE active=1 AND scope IN ('email','global')"
        ).fetchall()
    ]


def _quality_row(job_id: int, row: dict, now_iso: str, blocked_names) -> tuple:
    q = job_quality.score_job(
        title=row.get("title", ""),
        company=row.get("company", ""),
        source=row.get("source", ""),
        posted_at=row.get("posted_at", ""),
        apply_url=row.get("apply_url", ""),
        location_raw=row.get("location_raw", ""),
        role_category=row.get("role_category", ""),
        opportunity_type=row.get("opportunity_type", ""),
        required_skills=row.get("required_skills", ""),
        tags=row.get("tags", ""),
        blocked_names=blocked_names,
    )
    return (
        job_id, q.score, 1 if q.email_eligible else 0, 1 if q.blocked else 0,
        q.blocked_reason, json.dumps(q.reasons, ensure_ascii=False), now_iso,
    )


def write(postings: List[Posting], cfg: Config,
          observed_sources: Set[str]) -> Tuple[int, int, int]:
    """Upsert postings + record sources + expire stale rows.
    Returns (num_new, num_updated, num_expired)."""
    now_iso = now_utc().isoformat()
    rows = [posting_to_db_row(p, now_iso) for p in postings]
    keys = [r["dedup_key"] for r in rows]

    conn = db.connect(cfg)
    try:
        with db.transaction(conn):
            existing = set()
            if keys:
                q = ",".join("?" * len(keys))
                existing = {r[0] for r in conn.execute(
                    f"SELECT dedup_key FROM jobs WHERE dedup_key IN ({q})", keys)}
            if rows:
                conn.executemany(_UPSERT, rows)
                key_to_job_id = {
                    r["dedup_key"]: r["id"]
                    for r in conn.execute(
                        f"SELECT id, dedup_key FROM jobs WHERE dedup_key IN ({q})", keys)
                }
                job_ids = [key_to_job_id[r["dedup_key"]] for r in rows
                           if r["dedup_key"] in key_to_job_id]
                if job_ids:
                    conn.executemany(
                        "DELETE FROM job_category_assignments WHERE job_id=?",
                        [(jid,) for jid in job_ids],
                    )
                assignment_rows = []
                quality_rows = []
                blocked_names = _blocked_company_names(conn)
                for r in rows:
                    job_id = key_to_job_id.get(r["dedup_key"])
                    if job_id:
                        assignment_rows.extend(_assignment_rows(job_id, r, now_iso))
                        quality_rows.append(_quality_row(job_id, r, now_iso, blocked_names))
                if assignment_rows:
                    conn.executemany(_ASSIGNMENT, assignment_rows)
                if quality_rows:
                    conn.executemany(_QUALITY, quality_rows)
                # job_sources only for rows that actually have an external_id
                src_rows = [r for r in rows if r["external_id"]]
                if src_rows:
                    conn.executemany(_SRC, src_rows)
            num_expired = _expire(conn, cfg, observed_sources, now_iso)
        num_new = len({k for k in keys if k not in existing})
        num_updated = len(set(keys)) - num_new
        return num_new, num_updated, num_expired
    finally:
        conn.close()


def _expire(conn, cfg: Config, observed_sources: Set[str], now_iso: str) -> int:
    """Mark active jobs (from observed sources only) not seen past the grace
    window as expired. Empty observed set -> nothing expires (total-fail safe)."""
    obs = [s for s in observed_sources if s]
    if not obs:
        return 0
    cutoff = (now_utc() - timedelta(days=cfg.expiry_grace_days)).isoformat()
    placeholders = ",".join("?" * len(obs))
    cur = conn.execute(
        f"UPDATE jobs SET status='expired', updated_at=? "
        f"WHERE status='active' AND source IN ({placeholders}) AND last_seen_at < ?",
        [now_iso, *obs, cutoff])
    return cur.rowcount or 0
