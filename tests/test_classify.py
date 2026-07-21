"""Classifier: fresher detection, role category, work mode, experience parsing.
Covers B4 (work_mode), B5 (senior-vs-fresher), B15 (range/graphic), None-safety."""
import pytest

from pipelines.common import classify as C
from pipelines.common.models import Posting


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Engineer", company="C",
                apply_url="u")
    base.update(kw)
    p = Posting(**base)
    p.opportunity_type = C.detect_opportunity_type(p)
    return p


def fresher(**kw) -> bool:
    return C.is_fresher(mk(**kw), max_years=1)[0]


# ------------------------------ fresher gate ------------------------------ #
@pytest.mark.parametrize("kw", [
    dict(title="Software Engineering Intern", job_type_raw="internship"),
    dict(title="Junior Data Analyst", seniority_raw="junior"),
    dict(title="Graduate Software Engineer", description_text="new grad program"),
    dict(title="Associate Product Manager", description_text="recent graduate"),
    dict(title="New Grad Backend Engineer"),
    dict(title="Data Analyst", description_text="0-1 years of experience"),
    dict(title="Anything", fresher_site=True),  # fresher-focused board
])
def test_true_freshers(kw):
    assert fresher(**kw) is True


@pytest.mark.parametrize("kw", [
    dict(title="Senior Data Scientist", seniority_raw="senior",
         description_text="5+ years experience"),
    dict(title="Staff DevOps Engineer"),
    dict(title="Account Executive III"),
    dict(title="Strategic Account Executive 4",
         description_text="3+ years of experience"),
    dict(title="Product Marketing Lead"),
    dict(title="Backend Engineer", description_text="requires 4 years of experience"),
    dict(title="Marketing Manager", seniority_raw="mid",
         description_text="3 years experience"),
    dict(title="Data Analyst", description_text="1 to 3 years of experience"),  # B15
    dict(title="Consultant", seniority_raw="Senior Associate"),  # B5
    dict(title="Business Analyst", fresher_site=True,
         description_text="5 years of experience"),  # senior wins on fresher site
])
def test_not_freshers(kw):
    assert fresher(**kw) is False


# --------------------------- experience parser ---------------------------- #
@pytest.mark.parametrize("text,expected", [
    ("0-1 years", None),                       # no 'experience' keyword -> not a requirement
    ("0-1 years of experience", 1),
    ("1 to 3 years of experience", 3),         # B15: upper bound
    ("5+ years experience", 5),
    ("minimum 2 years", 2),
    ("no experience required", 0),
    ("4-year degree required", None),          # not experience
    ("great culture", None),
])
def test_experience_parser(text, expected):
    assert C.parse_min_experience_years(text) == expected


# ----------------------------- role category ------------------------------ #
@pytest.mark.parametrize("title,expected", [
    ("Machine Learning Engineer", "Data / AI/ML"),
    ("Backend Software Engineer", "Software Engineering"),
    ("Graphic Designer", "Design"),
    ("Photographic Editor", "Writing / Content"),  # B15: not "Design" via 'graphic'
    ("Sales Development Representative", "Sales / BD"),
    ("Random Gibberish Role", "Other"),
])
def test_role_category(title, expected):
    assert C.role_category(mk(title=title)) == expected


# ------------------------------- work mode -------------------------------- #
def test_work_mode_onsite_when_city_and_no_remote():
    # B4: a concrete city with no remote signal is Onsite, not Remote.
    assert C.work_mode(mk(title="Engineer", location_raw="Bangalore, India")) == "Onsite"


def test_work_mode_remote_when_flag_set():
    assert C.work_mode(mk(location_raw="Bangalore", remote_flag=True)) == "Remote"


def test_work_mode_hybrid():
    assert C.work_mode(mk(location_raw="Pune (Hybrid)")) == "Hybrid"


# ---------------------------- opportunity type ---------------------------- #
@pytest.mark.parametrize("title,jt,expected", [
    ("Software Intern", "", "Internship"),
    ("Backend Engineer", "full_time", "Full-time"),
    ("Designer", "contract", "Contract"),
    ("Support", "part_time", "Part-time"),
])
def test_opportunity_type(title, jt, expected):
    assert C.detect_opportunity_type(mk(title=title, job_type_raw=jt)) == expected


def test_department_tag_does_not_force_internship():
    # A senior role tagged with an "Internship Program" department is Full-time.
    p = mk(title="Risk Analyst", tags=["Internship Program"])
    assert C.detect_opportunity_type(p) == "Full-time"


# ------------------------------ None-safety ------------------------------- #
def test_classify_none_fields_do_not_crash():
    p = Posting(source="s", external_id="1", title=None, company=None,
                apply_url="u", description_text=None, tags=[None])
    p.opportunity_type = C.detect_opportunity_type(p)
    # Must not raise:
    C.is_fresher(p)
    C.role_category(p)
    C.work_mode(p)
    C.extract_skills(p)
