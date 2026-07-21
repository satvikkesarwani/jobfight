#!/usr/bin/env python3
"""Audit how many DB jobs a personalised mailer request can actually send.

This is a preflight guard for under-matching: it uses the same DB filters,
category buckets, role expansion, quality gates, dedupe, and ranker as the
mailer, but never sends email.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from pipelines.common import category_taxonomy, db_query  # noqa: E402
from pipelines.common.config import Config  # noqa: E402
from tools import jobfight_mailer  # noqa: E402


def _g(row, idx, column):
    return (row[idx[column]] if column in idx and idx[column] < len(row) else "").strip()


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit JobFight mailer coverage without sending.")
    ap.add_argument("--roles", required=True)
    ap.add_argument("--location", default="Remote, India")
    ap.add_argument("--email", default="")
    ap.add_argument("--posted-start")
    ap.add_argument("--posted-end")
    ap.add_argument("--since-hours", type=float)
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--internships-only", action="store_true")
    ap.add_argument("--category-buckets", action="store_true", default=True)
    ap.add_argument("--email-quality-only", action="store_true", default=True)
    ap.add_argument("--min-quality-score", type=int, default=50)
    ap.add_argument("--include-blocked-companies", action="store_true")
    ap.add_argument("--boost-aiml", action="store_true")
    ap.add_argument("--sort-latest", action="store_true", default=True)
    ap.add_argument("--loose", action="store_true")
    ap.add_argument("--show", type=int, default=40, help="max rows to print per section")
    args = ap.parse_args()

    cfg = Config(tier_name="audit_mailer_coverage").resolve_dates()
    roles = jobfight_mailer._terms(args.roles)
    expanded = category_taxonomy.expand_role_terms(roles)
    cats = category_taxonomy.categories_for_role_terms(args.roles)
    buckets = ["internship"] if args.internships_only else None

    rows, idx = db_query.load_rows_from_db(
        cfg,
        since_hours=args.since_hours,
        posted_start=args.posted_start,
        posted_end=args.posted_end,
        category_slugs=(cats if args.category_buckets else None),
        buckets=buckets,
        min_quality_score=args.min_quality_score,
        email_eligible_only=args.email_quality_only,
        exclude_blocked=not args.include_blocked_companies,
    )
    sent_keys = (
        jobfight_mailer._load_sent_dedup_keys(cfg, args.email)
        if args.email else set()
    )
    loc_terms = jobfight_mailer._terms(args.location)
    audit = jobfight_mailer.audit_match_pool(
        rows, idx, expanded,
        internships_only=args.internships_only,
        sent_dedup_keys=sent_keys,
    )
    candidate_rows = rows
    if sent_keys and "__id" in idx:
        candidate_rows = [
            r for r in rows
            if idx["__id"] < len(r) and r[idx["__id"]].strip() not in sent_keys
        ]
    picks = jobfight_mailer.rank(
        candidate_rows, idx, expanded, loc_terms, args.top,
        strict=not args.loose,
        boost_aiml=args.boost_aiml,
        internships_only=args.internships_only,
        sort_latest=args.sort_latest,
    )

    print("Mailer coverage audit")
    print(f"  categories:          {cats or ['all']}")
    print(f"  buckets:             {buckets or ['all']}")
    print(f"  expanded terms:      {len(expanded)}")
    print(f"  DB pool:             {audit['rows']}")
    print(f"  after filters total: {audit['after_basic_filters_total']}")
    print(f"  title matches total: {audit['role_matches_total']}")
    print(f"  unsent pool:         {audit['after_sent_dedupe']}")
    print(f"  unsent after filter: {audit['after_basic_filters']}")
    print(f"  unsent title match:  {audit['role_matches']}")
    print(f"  final picks:         {len(picks)}")
    if audit["after_basic_filters_total"]:
        pct = audit["role_matches_total"] / audit["after_basic_filters_total"] * 100
        print(f"  total coverage:      {pct:.1f}%")
    if audit["after_basic_filters"]:
        pct = audit["role_matches"] / audit["after_basic_filters"] * 100
        print(f"  unsent coverage:     {pct:.1f}%")
    if jobfight_mailer.audit_needs_review(audit):
        print("  WARNING: low coverage; inspect expansion/matching before sending.")

    print("\nSource mix in final picks:")
    for source, n in Counter(_g(r, idx, "Notes").replace("src=", "") for r in picks).most_common():
        print(f"  {source or 'unknown':<22} {n}")

    print("\nFinal picks:")
    for i, r in enumerate(picks[:args.show], 1):
        print(
            f"{i:2}. {_g(r, idx, 'Date Posted')} | {_g(r, idx, 'Role')} | "
            f"{_g(r, idx, 'Company')} | {_g(r, idx, 'Location')} | "
            f"{_g(r, idx, 'Notes')}"
        )

    return 1 if jobfight_mailer.audit_needs_review(audit) else 0


if __name__ == "__main__":
    raise SystemExit(main())
