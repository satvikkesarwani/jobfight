#!/usr/bin/env python3
"""Explain category/bucket/quality routing for one job."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import category_taxonomy, db, job_quality  # noqa: E402
from pipelines.common.config import Config  # noqa: E402


def _job(conn, args):
    if args.job_id:
        return conn.execute("SELECT * FROM jobs WHERE id=?", (args.job_id,)).fetchone()
    if args.dedup_key:
        return conn.execute("SELECT * FROM jobs WHERE dedup_key=?", (args.dedup_key,)).fetchone()
    if args.search:
        q = f"%{args.search}%"
        return conn.execute(
            """
            SELECT * FROM jobs
            WHERE title LIKE ? OR company LIKE ?
            ORDER BY COALESCE(posted_at, first_seen_at) DESC
            LIMIT 1
            """,
            (q, q),
        ).fetchone()
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-id", type=int)
    parser.add_argument("--dedup-key")
    parser.add_argument("--search", help="title/company substring; explains newest match")
    parser.add_argument("--db-path")
    args = parser.parse_args()

    if not (args.job_id or args.dedup_key or args.search):
        parser.error("provide --job-id, --dedup-key, or --search")

    cfg = Config(tier_name="explain_job_routing").resolve_dates()
    if args.db_path:
        cfg.db_path = Path(args.db_path)

    conn = db.connect(cfg)
    try:
        r = _job(conn, args)
        if not r:
            print("No matching job found.", file=sys.stderr)
            return 1
        assignments = conn.execute(
            """
            SELECT c.name, a.category_slug, a.bucket, a.primary_category
            FROM job_category_assignments a
            JOIN job_categories c ON c.slug = a.category_slug
            WHERE a.job_id=?
            ORDER BY a.primary_category DESC, c.sort_order
            """,
            (r["id"],),
        ).fetchall()
        quality = conn.execute("SELECT * FROM job_quality WHERE job_id=?", (r["id"],)).fetchone()
        blocked_names = [
            x["company_name"]
            for x in conn.execute(
                "SELECT company_name FROM blocked_companies WHERE active=1 "
                "AND scope IN ('email','global')"
            ).fetchall()
        ]
    finally:
        conn.close()

    recomputed_categories = category_taxonomy.assign_categories(
        title=r["title"],
        role_category=r["role_category"],
        required_skills=r["required_skills"],
        tags=r["tags"],
    )
    recomputed_quality = job_quality.score_job(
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

    print(f"Job ID: {r['id']}")
    print(f"Title: {r['title']}")
    print(f"Company: {r['company']}")
    print(f"Source: {r['source']}")
    print(f"Posted: {(r['posted_at'] or '')[:10]}")
    print(f"Apply: {r['apply_url']}")
    print()
    print("Stored assignments:")
    for a in assignments:
        primary = " primary" if a["primary_category"] else ""
        print(f"- {a['name']} [{a['category_slug']}] -> {a['bucket']}{primary}")
    print()
    print("Recomputed category slugs:")
    print(", ".join(recomputed_categories))
    print()
    if quality:
        reasons = json.loads(quality["reasons"] or "[]")
        print("Stored quality:")
        print(f"- score: {quality['score']}")
        print(f"- email_eligible: {bool(quality['email_eligible'])}")
        print(f"- blocked: {bool(quality['blocked'])}")
        if quality["blocked_reason"]:
            print(f"- blocked_reason: {quality['blocked_reason']}")
        print(f"- reasons: {', '.join(reasons)}")
        print()
    print("Recomputed quality:")
    print(f"- score: {recomputed_quality.score}")
    print(f"- email_eligible: {recomputed_quality.email_eligible}")
    print(f"- blocked: {recomputed_quality.blocked}")
    if recomputed_quality.blocked_reason:
        print(f"- blocked_reason: {recomputed_quality.blocked_reason}")
    print(f"- reasons: {', '.join(recomputed_quality.reasons)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
