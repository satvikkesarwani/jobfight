"""DB persistence layer: schema, idempotent upsert, first/last-seen, expiry."""
from datetime import timedelta

import pytest

from pipelines.common import category_taxonomy, db, db_query, db_writer, enrich, job_quality
from pipelines.common.config import Config
from pipelines.common.models import Posting
from pipelines.common.utils import now_utc

pytestmark = pytest.mark.idempotency


@pytest.fixture
def cfg(tmp_path):
    c = Config(tier_name="t", db_path=tmp_path / "jobs.db", expiry_grace_days=14)
    c.resolve_dates()
    return c


def mk(cfg, **kw) -> Posting:
    base = dict(source="greenhouse", external_id="1", title="Software Engineer Intern",
                company="Acme", apply_url="https://acme.com/jobs/1")
    base.update(kw)
    p = Posting(**base)
    enrich.enrich(p, cfg)
    return p


def _rows(cfg):
    conn = db.connect(cfg)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM jobs").fetchall()]
    finally:
        conn.close()


# ------------------------------- schema ----------------------------------- #
def test_init_schema_idempotent(cfg):
    conn = db.connect(cfg)
    db.init_schema(conn)  # second time must not error
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"jobs", "job_sources", "subscribers", "sends",
            "job_categories", "category_aliases",
            "job_category_assignments"} <= tables
    cats = {r[0] for r in conn.execute("SELECT slug FROM job_categories")}
    assert {"software_development", "data_ai_ml", "hr_recruiting", "other"} <= cats
    conn.close()


# ------------------------------- upsert ----------------------------------- #
def test_insert_then_update_preserves_first_seen(cfg):
    p = mk(cfg)
    n, u, e = db_writer.write([p], cfg, {"greenhouse"})
    assert (n, u) == (1, 0)
    first = _rows(cfg)[0]
    n, u, e = db_writer.write([p], cfg, {"greenhouse"})   # re-run
    assert (n, u) == (0, 1)
    second = _rows(cfg)[0]
    assert second["first_seen_at"] == first["first_seen_at"]      # preserved
    assert second["last_seen_at"] >= first["last_seen_at"]         # bumped
    assert len(_rows(cfg)) == 1                                    # no dup row


def test_dedup_key_unique_collapses_same_job(cfg):
    a = mk(cfg, apply_url="https://acme.com/apply?utm_source=x")
    b = mk(cfg, apply_url="https://www.acme.com/apply/")           # same canonical
    db_writer.write([a, b], cfg, {"greenhouse"})
    assert len(_rows(cfg)) == 1


def test_different_jobs_empty_url_stay_separate(cfg):
    a = mk(cfg, apply_url="", external_id="A", title="Engineer")
    b = mk(cfg, apply_url="", external_id="B", title="Engineer")
    db_writer.write([a, b], cfg, {"greenhouse"})
    assert len(_rows(cfg)) == 2


# ------------------------------- expiry ----------------------------------- #
def _age_last_seen(cfg, days):
    old = (now_utc() - timedelta(days=days)).isoformat()
    conn = db.connect(cfg)
    with db.transaction(conn):
        conn.execute("UPDATE jobs SET last_seen_at=?", [old])
    conn.close()


def test_expiry_marks_old_unseen_from_observed_source(cfg):
    db_writer.write([mk(cfg)], cfg, {"greenhouse"})
    _age_last_seen(cfg, 30)                          # older than 14d grace
    n, u, e = db_writer.write([], cfg, {"greenhouse"})   # source observed, job absent
    assert e == 1
    assert _rows(cfg)[0]["status"] == "expired"


def test_failed_source_does_not_expire_its_jobs(cfg):
    db_writer.write([mk(cfg)], cfg, {"greenhouse"})
    _age_last_seen(cfg, 30)
    # this run observed a DIFFERENT source (greenhouse "failed" -> not in set)
    n, u, e = db_writer.write([], cfg, {"lever"})
    assert e == 0
    assert _rows(cfg)[0]["status"] == "active"       # protected


def test_within_grace_not_expired(cfg):
    db_writer.write([mk(cfg)], cfg, {"greenhouse"})
    _age_last_seen(cfg, 5)                            # within 14d grace
    n, u, e = db_writer.write([], cfg, {"greenhouse"})
    assert e == 0


def test_expired_job_resurrects_when_seen_again(cfg):
    db_writer.write([mk(cfg)], cfg, {"greenhouse"})
    _age_last_seen(cfg, 30)
    db_writer.write([], cfg, {"greenhouse"})          # -> expired
    assert _rows(cfg)[0]["status"] == "expired"
    db_writer.write([mk(cfg)], cfg, {"greenhouse"})   # seen again
    assert _rows(cfg)[0]["status"] == "active"


# ------------------------- values stored raw ------------------------------ #
@pytest.mark.security
def test_untrusted_values_stored_raw_no_crash(cfg):
    p = mk(cfg, company="=HYPERLINK(\"evil\")", title="=cmd|calc")
    db_writer.write([p], cfg, {"greenhouse"})
    row = _rows(cfg)[0]
    # stored as-is (raw), not a display string; sanitization happens at export.
    assert row["company"] == '=HYPERLINK("evil")'
    assert row["title"] == "=cmd|calc"


def test_dates_and_fresher_persisted(cfg):
    from datetime import datetime, timezone
    p = mk(cfg, posted_date=datetime(2026, 7, 10, tzinfo=timezone.utc))
    db_writer.write([p], cfg, {"greenhouse"})
    row = _rows(cfg)[0]
    assert row["posted_at"].startswith("2026-07-10")
    assert row["is_fresher"] == 1
    assert row["title"] == "Software Engineer Intern"


def test_category_assignment_written_for_job(cfg):
    p = mk(cfg, title="Full Stack Developer Internship", description_text="React Node APIs")
    db_writer.write([p], cfg, {"greenhouse"})
    conn = db.connect(cfg)
    try:
        rows = conn.execute(
            """
            SELECT c.slug, a.bucket, a.primary_category
            FROM job_category_assignments a
            JOIN job_categories c ON c.slug = a.category_slug
            """
        ).fetchall()
    finally:
        conn.close()
    assert ("software_development", "internship", 1) in [tuple(r) for r in rows]


def test_quality_written_for_blocked_company(cfg):
    p = mk(cfg, title="Python Development", company="NayePankh Foundation",
           apply_url="https://example.com/naye")
    db_writer.write([p], cfg, {"internshala"})
    conn = db.connect(cfg)
    try:
        q = conn.execute(
            "SELECT score, email_eligible, blocked, blocked_reason FROM job_quality"
        ).fetchone()
    finally:
        conn.close()
    assert q["score"] == 0
    assert q["email_eligible"] == 0
    assert q["blocked"] == 1
    assert "blocked" in q["blocked_reason"]


def test_category_query_filters_bucket(cfg):
    sw = mk(cfg, external_id="sw", title="Software Engineer Intern",
            apply_url="https://acme.com/sw")
    hr = mk(cfg, external_id="hr", title="Human Resources Intern",
            apply_url="https://acme.com/hr")
    db_writer.write([sw, hr], cfg, {"greenhouse"})
    rows, idx = db_query.load_rows_from_db(
        cfg, category_slugs=["software_development"], buckets=["internship"])
    assert [r[idx["Role"]] for r in rows] == ["Software Engineer Intern"]


def test_quality_query_excludes_blocked(cfg):
    good = mk(cfg, external_id="good", title="Software Engineer Intern",
              company="Acme", apply_url="https://acme.com/good")
    bad = mk(cfg, external_id="bad", title="Python Development",
             company="NayePankh Foundation", apply_url="https://bad.example/job")
    db_writer.write([good, bad], cfg, {"greenhouse"})
    rows, idx = db_query.load_rows_from_db(
        cfg, category_slugs=["software_development"], buckets=["internship"],
        email_eligible_only=True, exclude_blocked=True)
    assert [r[idx["Company"]] for r in rows] == ["Acme"]


def test_subscriber_roles_map_to_categories():
    cats = category_taxonomy.categories_for_role_terms(
        "software engineer, business analyst, power bi, hr")
    assert "software_development" in cats
    assert "business_analytics_bi" in cats
    assert "hr_recruiting" in cats


def test_role_expansion_adds_related_ai_internships():
    terms = category_taxonomy.expand_role_terms("AI Engineer Internship")
    assert "ai intern" in terms
    assert "ml intern" in terms
    assert "data science intern" in terms
    assert "data engineer intern" in terms
    assert "ai product intern" in terms


def test_role_expansion_is_category_specific():
    terms = category_taxonomy.expand_role_terms("HR internship")
    assert "talent acquisition intern" in terms
    assert "software engineer intern" not in terms


def test_web_role_expansion_covers_common_internship_titles():
    terms = category_taxonomy.expand_role_terms("web development internship")
    expected = {
        "frontend developer internship",
        "full stack developer internship",
        "software developer internship",
        "software development engineering",
        "web application development",
        "mern stack developer internship",
        "react.js developer internship",
        "nextjs frontend internship",
    }
    assert expected.issubset(set(terms))
    assert "software testing" not in terms
    assert "qa intern" not in terms


def test_quality_scores_known_bad_cases():
    blocked = job_quality.score_job(
        title="Python Development", company="NayePankh Foundation",
        source="internshala", posted_at="2026-07-15", apply_url="https://x",
    )
    assert blocked.blocked
    assert not blocked.email_eligible

    weak = job_quality.score_job(
        title="Site Engineering (Civil)", company="Acme", source="internshala",
        posted_at="2026-07-16", apply_url="https://x")
    assert weak.score < 60
    assert not weak.email_eligible

    good = job_quality.score_job(
        title="Frontend Developer Internship", company="Acme", source="greenhouse",
        posted_at="2026-07-16", apply_url="https://x")
    assert good.score >= 60
    assert good.email_eligible
