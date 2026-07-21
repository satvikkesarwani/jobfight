"""Read path: query the jobs DB and hand rows to the mailer in its existing
(rows, idx) shape (columns named by OUTPUT_COLUMNS), so all the proven
matching/ranking/rendering runs unchanged. Fine relevance stays in Python.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterable, List, Optional, Tuple

from . import db, enrich
from .config import OUTPUT_COLUMNS, Config
from .utils import now_utc, parse_date

# DB column -> output/sheet column name the mailer's getter expects.
_MAP = [
    ("company", "Company"), ("title", "Role"), ("role_category", "Role Category"),
    ("opportunity_type", "Opportunity Type"), ("location_raw", "Location"),
    ("work_mode", "Work Mode"), ("india_eligible", "India Eligible"),
    ("graduation_batch", "Graduation Batch"), ("experience_required", "Experience Required"),
    ("required_skills", "Required Skills"), ("salary_display", "Salary / Stipend"),
    ("posted_at", "Date Posted"), ("deadline", "Deadline"),
    ("last_verified_at", "Last Verified"), ("apply_url", "Official Apply Link"),
]


def load_rows_from_db(cfg: Config, *, since_hours: Optional[float] = None,
                      since_iso: Optional[str] = None,
                      posted_start: Optional[str] = None,
                      posted_end: Optional[str] = None,
                      category_slugs: Optional[Iterable[str]] = None,
                      buckets: Optional[Iterable[str]] = None,
                      min_quality_score: Optional[int] = None,
                      email_eligible_only: bool = False,
                      exclude_blocked: bool = False,
                      require_fresher: bool = True, statuses=("active",)
                      ) -> Tuple[List[List[str]], dict]:
    """Return (rows, idx) matching the mailer's sheet contract.

    since filters use first_seen_at (when a job became new to us).
    """
    if since_hours is not None and since_iso:
        raise ValueError("pass either since_hours or since_iso, not both")
    conn = db.connect(cfg)
    try:
        where = [f"status IN ({','.join('?' for _ in statuses)})"]
        params: list = list(statuses)
        if require_fresher:
            where.append("is_fresher=1")
        if since_hours is not None:
            where.append("first_seen_at >= ?")
            params.append((now_utc() - timedelta(hours=since_hours)).isoformat())
        if since_iso:
            cutoff = datetime.fromisoformat(since_iso.replace("Z", "+00:00"))
            where.append("first_seen_at >= ?")
            params.append(cutoff.isoformat())
        if posted_start:
            where.append("substr(posted_at, 1, 10) >= ?")
            params.append(posted_start)
        if posted_end:
            where.append("substr(posted_at, 1, 10) <= ?")
            params.append(posted_end)
        cat_list = [c for c in (category_slugs or []) if c]
        bucket_list = [b for b in (buckets or []) if b]
        if cat_list or bucket_list:
            cat_where = ["a.job_id = jobs.id"]
            if cat_list:
                cat_where.append(f"a.category_slug IN ({','.join('?' for _ in cat_list)})")
                params.extend(cat_list)
            if bucket_list:
                cat_where.append(f"a.bucket IN ({','.join('?' for _ in bucket_list)})")
                params.extend(bucket_list)
            where.append(
                "EXISTS (SELECT 1 FROM job_category_assignments a "
                f"WHERE {' AND '.join(cat_where)})"
            )
        if min_quality_score is not None:
            where.append(
                "EXISTS (SELECT 1 FROM job_quality q "
                "WHERE q.job_id = jobs.id AND q.score >= ?)"
            )
            params.append(int(min_quality_score))
        if email_eligible_only:
            where.append(
                "EXISTS (SELECT 1 FROM job_quality q "
                "WHERE q.job_id = jobs.id AND q.email_eligible = 1)"
            )
        if exclude_blocked:
            where.append(
                "NOT EXISTS (SELECT 1 FROM job_quality q "
                "WHERE q.job_id = jobs.id AND q.blocked = 1)"
            )
        where.append("apply_url LIKE 'http%'")
        sql = ("SELECT company, title, role_category, opportunity_type, location_raw, "
               "work_mode, india_eligible, graduation_batch, experience_required, "
               "required_skills, salary_display, salary_raw, posted_at, deadline, "
               "last_verified_at, apply_url, source, dedup_key, status "
               f"FROM jobs WHERE {' AND '.join(where)} "
               "ORDER BY COALESCE(posted_at, first_seen_at) DESC, first_seen_at DESC, last_seen_at DESC")
        db_rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    idx = {c: i for i, c in enumerate(OUTPUT_COLUMNS)}
    idx["__id"] = len(OUTPUT_COLUMNS)  # stable id (dedup_key), ignored by renderer
    out: List[List[str]] = []
    for r in db_rows:
        row = [""] * (len(OUTPUT_COLUMNS) + 1)
        for db_col, out_col in _MAP:
            val = r[db_col]
            if out_col in ("Date Posted", "Deadline") and val:
                val = str(val)[:10]
            row[idx[out_col]] = str(val or "")
        if not row[idx["Salary / Stipend"]]:
            row[idx["Salary / Stipend"]] = str(r["salary_raw"] or "")
        # recompute Freshness/Closing at read time so cards aren't stale
        row[idx["Freshness"]] = enrich.freshness_label(parse_date(r["posted_at"]))
        row[idx["Closing Soon"]] = enrich.closing_soon(parse_date(r["deadline"]), cfg.closing_soon_days)
        row[idx["Status"]] = "Open" if r["status"] == "active" else r["status"].title()
        row[idx["Notes"]] = f"src={r['source']}"
        row[idx["__id"]] = r["dedup_key"]
        out.append(row)
    return out, idx
