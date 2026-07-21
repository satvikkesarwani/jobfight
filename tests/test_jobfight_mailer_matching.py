from tools import jobfight_mailer
from pipelines.common import category_taxonomy


def _getter(title: str, *, company: str = "Acme", opportunity_type: str = "Internship"):
    values = {
        "Role": title,
        "Company": company,
        "Opportunity Type": opportunity_type,
        "Location": "Online / Remote",
        "Work Mode": "Remote",
        "India Eligible": "Yes",
        "Experience Required": "",
        "Notes": "src=test",
        "Official Apply Link": "https://example.com/apply",
    }
    return lambda column: values.get(column, "")


def test_web_internship_expansion_matches_common_titles():
    terms = jobfight_mailer._terms(
        "Web Development Intern, Frontend Intern, Full Stack Intern"
    )
    terms = category_taxonomy.expand_role_terms(terms)

    assert jobfight_mailer.role_matches(
        _getter("Frontend Developer Internship"), terms)
    assert jobfight_mailer.role_matches(
        _getter("Full Stack Developer Internship"), terms)
    assert jobfight_mailer.role_matches(
        _getter("Software Development Engineering (Web)"), terms)
    assert jobfight_mailer.role_matches(
        _getter("MERN Stack Developer Internship"), terms)


def test_default_web_expansion_does_not_match_testing_roles():
    terms = jobfight_mailer._terms("Web Development Intern")
    terms = category_taxonomy.expand_role_terms(terms)

    assert not jobfight_mailer.role_matches(
        _getter("Manual Software Testing Internship"), terms)
    assert not jobfight_mailer.role_matches(
        _getter("QA Intern"), terms)


def test_analytics_expansion_matches_board_titles_without_intern_suffix():
    terms = category_taxonomy.expand_role_terms(
        "Data Analyst Intern, Business Analyst Intern, Data Analytics Intern"
    )

    assert jobfight_mailer.role_matches(_getter("Data Analytics"), terms)
    assert jobfight_mailer.role_matches(_getter("Business Analytics"), terms)


def test_finance_expansion_matches_board_titles_without_intern_suffix():
    terms = category_taxonomy.expand_role_terms(
        "Finance Intern, Accounting Intern, Financial Analyst Intern"
    )

    assert jobfight_mailer.role_matches(_getter("Finance"), terms)
    assert jobfight_mailer.role_matches(_getter("Accounting & Tally"), terms)
    assert jobfight_mailer.role_matches(_getter("Financial Analyst"), terms)


def test_design_expansion_matches_board_titles_without_intern_suffix():
    terms = category_taxonomy.expand_role_terms(
        "Graphic Design Intern, UI UX Intern, Video Editor Intern"
    )

    assert jobfight_mailer.role_matches(_getter("Graphic Design"), terms)
    assert jobfight_mailer.role_matches(_getter("UI/UX Design"), terms)
    assert jobfight_mailer.role_matches(_getter("Video Editor (Part Time)"), terms)


def test_content_expansion_matches_board_titles_without_intern_suffix():
    terms = category_taxonomy.expand_role_terms(
        "Content Writing Intern, Content Writer Intern, Content Creator Intern"
    )

    assert jobfight_mailer.role_matches(_getter("Content Writing"), terms)
    assert jobfight_mailer.role_matches(_getter("Content Creator"), terms)
    assert jobfight_mailer.role_matches(_getter("Content and Social Media Marketing"), terms)


def test_rank_keeps_same_title_at_different_companies():
    columns = [
        "Role", "Company", "Opportunity Type", "Location", "Work Mode",
        "India Eligible", "Experience Required", "Notes", "Official Apply Link",
        "Date Posted",
    ]
    idx = {name: i for i, name in enumerate(columns)}
    rows = [
        [
            "Full Stack Developer Internship", "Company A", "Internship",
            "Online / Remote", "Remote", "Yes", "", "src=test",
            "https://example.com/a", "2026-07-15",
        ],
        [
            "Full Stack Developer Internship", "Company B", "Internship",
            "Online / Remote", "Remote", "Yes", "", "src=test",
            "https://example.com/b", "2026-07-15",
        ],
    ]
    terms = category_taxonomy.expand_role_terms("web development internship")

    picks = jobfight_mailer.rank(
        rows, idx, terms, ["remote", "india"], top_n=10,
        strict=True, internships_only=True,
    )

    assert [row[idx["Company"]] for row in picks] == ["Company A", "Company B"]


def test_audit_needs_review_when_strict_match_coverage_is_too_low():
    assert jobfight_mailer.audit_needs_review({
        "rows": 50,
        "after_basic_filters_total": 40,
        "role_matches_total": 5,
        "after_sent_dedupe": 50,
        "after_basic_filters": 40,
        "role_matches": 5,
    })
    assert not jobfight_mailer.audit_needs_review({
        "rows": 50,
        "after_basic_filters_total": 40,
        "role_matches_total": 12,
        "after_sent_dedupe": 50,
        "after_basic_filters": 40,
        "role_matches": 12,
    })
    assert not jobfight_mailer.audit_needs_review({
        "rows": 50,
        "after_basic_filters_total": 40,
        "role_matches_total": 18,
        "after_sent_dedupe": 20,
        "after_basic_filters": 20,
        "role_matches": 3,
    })
