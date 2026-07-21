from tools.scrape_hr_recruiting import is_strict_hr_role
from pipelines.common.models import Posting


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Role", company="C", apply_url="u")
    base.update(kw)
    return Posting(**base)


def test_accepts_explicit_hr_titles():
    assert is_strict_hr_role(mk(title="HR Intern")) is True
    assert is_strict_hr_role(mk(title="Talent Acquisition Intern")) is True
    assert is_strict_hr_role(mk(title="Recruiting Coordinator")) is True
    assert is_strict_hr_role(mk(title="People Operations Intern")) is True


def test_accepts_hr_department_tag_when_title_is_clean():
    assert is_strict_hr_role(mk(title="Intern", tags=["Talent Acquisition"])) is True


def test_rejects_non_hr_technical_roles():
    assert is_strict_hr_role(mk(title="Software Engineering Intern")) is False
    assert is_strict_hr_role(mk(title="Backend Developer")) is False


def test_rejects_non_hr_business_roles():
    assert is_strict_hr_role(mk(title="Marketing Intern")) is False
    assert is_strict_hr_role(mk(title="Business Development Associate")) is False


def test_rejects_noisy_tag_only_match_when_title_is_non_hr():
    assert is_strict_hr_role(mk(title="Operations Intern", tags=["People Team"])) is False
