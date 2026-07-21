"""Field-mapping tests: a crafted (offline) fixture per adapter -> assert the
normalized Posting fields. No network: every adapter is driven by a
FakeAsyncClient. Each test asserts source name, non-empty title/company, an
apply URL, and at least one source-specific field (date/salary/location/…).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from fakes import FakeAsyncClient, FakeResponse
from pipelines.common import utils

# --- adapters under test ---
from pipelines.tier1b_ats.sources import greenhouse, lever, ashby
from pipelines.tier1b_ats.config import default_config as ats_cfg
from pipelines.tier1a_remote.sources import remoteok, remotive, jobicy, arbeitnow
from pipelines.tier1a_remote.config import default_config as remote_cfg
from pipelines.tier1c_gov.sources import themuse
from pipelines.tier1c_gov.config import default_config as gov_cfg
from pipelines.tier2_india.sources import unstop, internshala, freshersworld, indeed
from pipelines.tier2_india.config import default_config as india_cfg


@pytest.fixture(autouse=True)
def _nosleep(monkeypatch):
    """Patch the retry-loop sleep so tests never actually wait."""
    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(utils.asyncio, "sleep", _noop)


def _handler(fixture):
    """Return the same fixture body for any URL (json vs text picked by caller)."""
    return lambda m, u, p: fixture


def _json_client(fixture):
    return FakeAsyncClient(handler=lambda m, u, p: FakeResponse(200, json_data=fixture))


def _text_client(html):
    return FakeAsyncClient(handler=lambda m, u, p: FakeResponse(200, text=html))


def _epoch_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _epoch_s(dt: datetime) -> int:
    return int(dt.timestamp())


# --------------------------------------------------------------------------- #
# Tier 1B — ATS
# --------------------------------------------------------------------------- #
async def test_greenhouse_maps_fields():
    fixture = {"jobs": [{"id": 5, "title": "Software Intern",
                         "absolute_url": "https://boards.greenhouse.io/acme/jobs/5",
                         "updated_at": "2026-07-01T00:00:00Z",
                         "first_published": "2026-06-01T00:00:00Z",
                         "location": {"name": "Bangalore, India"},
                         "departments": [{"name": "Engineering"}],
                         "content": "<p>Great role</p>"}]}
    cfg = ats_cfg(); cfg.extra["companies"] = {"greenhouse": ["acme"]}
    cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await greenhouse.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "greenhouse"
    assert p.title == "Software Intern"
    assert p.company  # non-empty (board slug)
    assert p.apply_url == "https://boards.greenhouse.io/acme/jobs/5"
    # first_published preferred over updated_at
    assert p.posted_date.year == 2026 and p.posted_date.month == 6
    assert "Engineering" in p.tags
    assert p.location_raw == "Bangalore, India"
    assert p.description_text == "Great role"


async def test_lever_maps_fields():
    created = datetime(2026, 6, 1, tzinfo=timezone.utc)
    fixture = [{"id": "abc123", "text": "Backend Engineer Intern",
                "categories": {"team": "Engineering", "location": "Remote",
                               "commitment": "Full-time"},
                "hostedUrl": "https://jobs.lever.co/acme/abc123",
                "createdAt": _epoch_ms(created),
                "descriptionPlain": "Build backend services"}]
    cfg = ats_cfg(); cfg.extra["companies"] = {"lever": ["acme"]}
    cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await lever.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "lever"
    assert p.title == "Backend Engineer Intern"
    assert p.company == "acme"
    assert p.apply_url == "https://jobs.lever.co/acme/abc123"
    # createdAt is epoch-ms -> parsed to the exact posting date
    assert p.posted_date == created
    assert p.job_type_raw == "Full-time"
    assert "Engineering" in p.tags
    assert p.remote_flag is True


async def test_ashby_maps_fields():
    fixture = {"jobs": [{"id": "j1", "title": "Junior Software Engineer",
                         "location": "Bangalore", "department": "Engineering",
                         "team": "Core", "employmentType": "FullTime",
                         "publishedAt": "2026-06-10T00:00:00Z", "isRemote": False,
                         "jobUrl": "https://jobs.ashbyhq.com/acme/j1",
                         "applyUrl": "https://jobs.ashbyhq.com/acme/j1/application",
                         "descriptionPlain": "desc",
                         "compensationTierSummary": "$80k - $100k"}]}
    cfg = ats_cfg(); cfg.extra["companies"] = {"ashby": ["acme"]}
    cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await ashby.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "ashby"
    assert p.title == "Junior Software Engineer"
    assert p.company == "acme"
    # applyUrl preferred over jobUrl
    assert p.apply_url == "https://jobs.ashbyhq.com/acme/j1/application"
    assert p.salary_raw == "$80k - $100k"
    assert p.posted_date.year == 2026 and p.posted_date.month == 6
    assert p.job_type_raw == "FullTime"
    assert "Engineering" in p.tags


# --------------------------------------------------------------------------- #
# Tier 1A — remote feeds
# --------------------------------------------------------------------------- #
async def test_remoteok_maps_fields_and_skips_legal_object():
    fixture = [
        # First element: legal/meta object with NO "position" -> must be skipped.
        {"legal": "This API is provided for free ...", "id": "0"},
        {"id": "12345", "position": "Frontend Developer", "company": "Acme",
         "tags": ["react", "javascript"], "date": "2026-06-20T00:00:00Z",
         "url": "https://remoteok.com/remote-jobs/12345",
         "location": "Worldwide", "description": "<p>Join us</p>"},
    ]
    cfg = remote_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await remoteok.fetch(_json_client(fixture), cfg)
    # Exactly one posting: the legal/meta object was dropped.
    assert len(out) == 1
    p = out[0]
    assert p.source == "remoteok"
    assert p.title == "Frontend Developer"
    assert p.company == "Acme"
    assert p.apply_url == "https://remoteok.com/remote-jobs/12345"
    assert p.posted_date.year == 2026 and p.posted_date.month == 6
    assert p.remote_flag is True
    assert "react" in p.tags


async def test_remotive_maps_fields():
    fixture = {"jobs": [{"id": 7, "title": "Customer Support Associate",
                         "company_name": "GlobeCo",
                         "url": "https://remotive.com/remote-jobs/7",
                         "publication_date": "2026-06-15T00:00:00",
                         "candidate_required_location": "India",
                         "tags": ["support"], "job_type": "full_time",
                         "salary": "$40,000 - $50,000",
                         "description": "<p>Support role</p>"}]}
    cfg = remote_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await remotive.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "remotive"
    assert p.title == "Customer Support Associate"
    assert p.company == "GlobeCo"
    assert p.apply_url == "https://remotive.com/remote-jobs/7"
    assert p.salary_raw == "$40,000 - $50,000"
    assert p.region_raw == "India"
    assert p.posted_date.year == 2026 and p.posted_date.month == 6


async def test_jobicy_maps_fields():
    fixture = {"jobs": [{"id": 12, "jobTitle": "Data Analyst",
                         "companyName": "DataCo",
                         "url": "https://jobicy.com/jobs/12",
                         "pubDate": "2026-06-18 00:00:00", "jobGeo": "Anywhere",
                         "jobLevel": "Entry", "jobIndustry": ["Data"],
                         "jobType": ["full-time"], "annualSalaryMin": 30000,
                         "annualSalaryMax": 50000, "salaryCurrency": "USD",
                         "jobExcerpt": "Analyze data"}]}
    cfg = remote_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await jobicy.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "jobicy"
    assert p.title == "Data Analyst"
    assert p.company == "DataCo"
    assert p.apply_url == "https://jobicy.com/jobs/12"
    assert p.salary_min == 30000 and p.salary_max == 50000
    assert p.salary_currency == "USD"
    assert p.seniority_raw == "Entry"
    assert p.posted_date.year == 2026 and p.posted_date.month == 6


async def test_arbeitnow_maps_fields():
    created = datetime(2026, 6, 5, tzinfo=timezone.utc)
    fixture = {"data": [{"slug": "graduate-eng-99", "company_name": "EuroCo",
                         "title": "Graduate Software Engineer",
                         "description": "<p>Grad role</p>", "remote": True,
                         "url": "https://arbeitnow.com/jobs/graduate-eng-99",
                         "tags": ["python"], "job_types": ["full-time"],
                         "location": "Berlin", "created_at": _epoch_s(created)}]}
    cfg = remote_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await arbeitnow.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "arbeitnow"
    assert p.title == "Graduate Software Engineer"
    assert p.company == "EuroCo"
    assert p.apply_url == "https://arbeitnow.com/jobs/graduate-eng-99"
    # created_at is epoch-seconds -> exact date
    assert p.posted_date == created
    assert p.remote_flag is True
    assert p.location_raw == "Berlin"


# --------------------------------------------------------------------------- #
# Tier 1C — The Muse
# --------------------------------------------------------------------------- #
async def test_themuse_maps_fields():
    fixture = {"results": [{"id": 555, "name": "Associate Software Engineer",
                            "company": {"name": "MuseCo"},
                            "locations": [{"name": "Bangalore, India"}],
                            "levels": [{"name": "Entry Level"}],
                            "categories": [{"name": "Engineering"}],
                            "publication_date": "2026-06-12T00:00:00Z",
                            "refs": {"landing_page": "https://themuse.com/jobs/museco/555"},
                            "contents": "<p>Entry role</p>"}]}
    cfg = gov_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await themuse.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "themuse"
    assert p.title == "Associate Software Engineer"
    assert p.company == "MuseCo"
    assert p.apply_url == "https://themuse.com/jobs/museco/555"
    assert p.location_raw == "Bangalore, India"
    assert p.seniority_raw == "Entry Level"
    assert p.posted_date.year == 2026 and p.posted_date.month == 6
    assert "Engineering" in p.tags


# --------------------------------------------------------------------------- #
# Tier 2 — India portals
# --------------------------------------------------------------------------- #
async def test_unstop_maps_fields_with_deadline_and_salary():
    fixture = {"data": {"data": [{
        "id": 321, "title": "Software Developer",
        "organisation": {"name": "UnstopCorp"},
        "public_url": "jobs/software-developer-321",
        "regnRequirements": {"start_regn_dt": "2026-06-01 00:00:00",
                             "end_regn_dt": "2026-07-30 00:00:00"},
        "jobDetail": {"currency": "inr", "min_salary": 300000, "max_salary": 600000},
        "locations": [{"city": "Bangalore", "state": "Karnataka", "country": "India"}],
        "region": "india", "required_skills": [{"name": "Python"}],
    }]}}
    cfg = india_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    cfg.extra["unstop_opportunities"] = ("jobs",)  # only one opportunity -> one fetch
    out = await unstop.fetch(_json_client(fixture), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "unstop"
    assert p.title == "Software Developer"
    assert p.company == "UnstopCorp"
    assert p.apply_url == "https://unstop.com/jobs/software-developer-321"
    # end_regn_dt -> deadline
    assert p.deadline.year == 2026 and p.deadline.month == 7 and p.deadline.day == 30
    assert p.salary_min == 300000 and p.salary_max == 600000
    assert p.salary_currency == "₹"
    assert "Bangalore" in p.location_raw


async def test_internshala_parses_card():
    html = ('<div class="individual_internship" internshipid="99" '
            'data-href="/internship/detail/x-99">'
            '<div class="job-internship-name">Web Dev</div>'
            '<div class="company-name">Acme</div>'
            '<div class="row-1-item">Bangalore</div>'
            '<div class="row-1-item">₹ 10,000 /month</div>'
            '<div class="row-1-item">3 Months</div>'
            '<span class="status-success"><span>2 days ago</span></span></div>')
    cfg = india_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    cfg.extra["internshala_sections"] = ("internships",)  # one section -> one card
    out = await internshala.fetch(_text_client(html), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "internshala"
    assert p.title == "Web Dev"
    assert p.company == "Acme"
    assert p.apply_url == "https://internshala.com/internship/detail/x-99"
    assert "10,000" in p.salary_raw
    assert p.location_raw == "Bangalore"
    # "2 days ago" -> a real posted date (relative parse)
    assert p.posted_date is not None
    assert p.fresher_site is True


async def test_indeed_parses_rss_entry():
    rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Software Engineer Intern - Acme Labs - Hyderabad, Telangana</title>
        <link>https://in.indeed.com/viewjob?jk=abc123&amp;from=rss</link>
        <guid>abc123</guid>
        <pubDate>Wed, 15 Jul 2026 10:00:00 GMT</pubDate>
        <description><![CDATA[Entry level internship building APIs.]]></description>
      </item>
    </channel></rss>"""
    cfg = india_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    cfg.extra["indeed_queries"] = ("software engineer intern",)
    cfg.extra["indeed_locations"] = ("Hyderabad",)
    cfg.extra["indeed_max_searches"] = 1
    out = await indeed.fetch(_text_client(rss), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "indeed"
    assert p.external_id == "abc123"
    assert p.title == "Software Engineer Intern"
    assert p.company == "Acme Labs"
    assert p.location_raw == "Hyderabad, Telangana"
    assert p.apply_url.startswith("https://in.indeed.com/viewjob")
    assert p.posted_date.year == 2026 and p.posted_date.month == 7


async def test_freshersworld_parses_card():
    html = ('<div class="job-container">'
            '<span class="wrap-title seo_title">Audit Executive Jobs Opening in Acme at Mumbai</span>'
            '<h3 class="latest-jobs-title">Acme Ltd</h3>'
            '<span class="job-location">Mumbai</span>'
            '<span class="experience">0 to 2 Years</span>'
            '<div class="qualification-block">15000 - 18000 Monthly</div>'
            '<div class="qualification-block">B.Com</div>'
            'Posted: 3 days ago'
            '<a href="/jobs/detail/audit-executive-123">Apply</a></div>')
    cfg = india_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await freshersworld.fetch(_text_client(html), cfg)
    assert len(out) == 1
    p = out[0]
    assert p.source == "freshersworld"
    # "... Jobs Opening in X at Y" -> the role part only
    assert p.title == "Audit Executive"
    assert p.company == "Acme Ltd"
    assert p.apply_url == "https://www.freshersworld.com/jobs/detail/audit-executive-123"
    assert "15000 - 18000 Monthly" in p.salary_raw
    assert p.location_raw == "Mumbai"
    assert p.posted_date is not None
    assert p.fresher_site is True


# --------------------------------------------------------------------------- #
# Cross-cutting audit / resilience requirements
# --------------------------------------------------------------------------- #
async def test_remoteok_remotive_retain_source_attribution():
    """Audit requirement: both feeds must keep their source name AND emit a
    non-empty apply/source link on every posting."""
    ro_fixture = [
        {"legal": "notice"},
        {"id": "1", "position": "Backend Engineer", "company": "Acme",
         "tags": [], "date": "2026-06-20T00:00:00Z",
         "url": "https://remoteok.com/remote-jobs/1", "location": "Worldwide",
         "description": "<p>x</p>"},
    ]
    rm_fixture = {"jobs": [{"id": 2, "title": "Support Engineer",
                            "company_name": "GlobeCo",
                            "url": "https://remotive.com/remote-jobs/2",
                            "publication_date": "2026-06-15T00:00:00",
                            "candidate_required_location": "Worldwide",
                            "tags": [], "job_type": "full_time", "salary": "",
                            "description": "<p>x</p>"}]}
    cfg = remote_cfg(); cfg.per_source_page_limit = 1; cfg.resolve_dates()

    ro = await remoteok.fetch(_json_client(ro_fixture), cfg)
    rm = await remotive.fetch(_json_client(rm_fixture), cfg)
    assert ro and rm
    for p in ro:
        assert p.source == "remoteok"
        assert p.apply_url.startswith("http")
    for p in rm:
        assert p.source == "remotive"
        assert p.apply_url.startswith("http")


async def test_source_isolation_one_bad_record():
    """One malformed record (location is a bare string, not a {name} dict) must
    not take down the whole batch: the good record is still returned."""
    fixture = {"jobs": [
        {"id": 1, "title": "Good Role",
         "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
         "first_published": "2026-06-01T00:00:00Z",
         "location": {"name": "Bangalore"}, "departments": [{"name": "Eng"}],
         "content": "<p>ok</p>"},
        {"id": 2, "title": "Bad Role",
         "absolute_url": "https://boards.greenhouse.io/acme/jobs/2",
         "first_published": "2026-06-02T00:00:00Z",
         "location": "not-a-dict",  # breaks .get("name") -> per-record skip
         "departments": [{"name": "Eng"}], "content": "<p>bad</p>"},
    ]}
    cfg = ats_cfg(); cfg.extra["companies"] = {"greenhouse": ["acme"]}
    cfg.per_source_page_limit = 1; cfg.resolve_dates()
    out = await greenhouse.fetch(_json_client(fixture), cfg)
    # Only the good record survives; the bad one is isolated (try/except per record).
    assert len(out) == 1
    assert out[0].title == "Good Role"
