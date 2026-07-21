#!/usr/bin/env python3
"""Backfill normalized category/bucket assignments for existing DB jobs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import category_taxonomy, db, job_quality  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from pipelines.common.utils import now_utc  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default=None)
    args = parser.parse_args()

    cfg = Config(tier_name="category_backfill").resolve_dates()
    if args.db_path:
        cfg.db_path = Path(args.db_path)

    conn = db.connect(cfg)
    now_iso = now_utc().isoformat()
    try:
        rows = conn.execute(
            """
            SELECT id, title, description, role_category, opportunity_type,
                   required_skills, tags, source, company, apply_url,
                   posted_at, location_raw
            FROM jobs
            """
        ).fetchall()
        with db.transaction(conn):
            conn.execute("DELETE FROM job_category_assignments")
            conn.execute("DELETE FROM job_quality")
            blocked_names = [
                r["company_name"]
                for r in conn.execute(
                    "SELECT company_name FROM blocked_companies WHERE active=1 "
                    "AND scope IN ('email','global')"
                ).fetchall()
            ]
            assignment_rows = []
            quality_rows = []
            for r in rows:
                slugs = category_taxonomy.assign_categories(
                    title=r["title"],
                    description=r["description"],
                    role_category=r["role_category"],
                    required_skills=r["required_skills"],
                    tags=r["tags"],
                )
                bucket = category_taxonomy.bucket_for_job(
                    title=r["title"],
                    opportunity_type=r["opportunity_type"],
                )
                assignment_rows.extend(
                    (r["id"], slug, bucket, 1.0, 1 if i == 0 else 0, now_iso)
                    for i, slug in enumerate(slugs)
                )
                q = job_quality.score_job(
                    title=r["title"],
                    company=r["company"],
                    source=r["source"],
                    posted_at=r["posted_at"],
                    apply_url=r["apply_url"],
                    location_raw=r["location_raw"],
                    role_category=r["role_category"],
                    opportunity_type=r["opportunity_type"],
                    required_skills=r["required_skills"],
                    tags=r["tags"],
                    blocked_names=blocked_names,
                )
                quality_rows.append((
                    r["id"], q.score, 1 if q.email_eligible else 0,
                    1 if q.blocked else 0, q.blocked_reason,
                    json.dumps(q.reasons, ensure_ascii=False),
                    now_iso,
                ))
            conn.executemany(
                """
                INSERT OR REPLACE INTO job_category_assignments(
                    job_id, category_slug, bucket, confidence, primary_category, assigned_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                assignment_rows,
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO job_quality(
                    job_id, score, email_eligible, blocked, blocked_reason, reasons, scored_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                quality_rows,
            )
        print(f"[category-backfill] {len(rows)} jobs -> {len(assignment_rows)} assignments; "
              f"{len(quality_rows)} quality scores")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
