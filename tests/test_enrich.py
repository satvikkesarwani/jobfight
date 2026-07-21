"""Enrichment: India eligibility, salary, freshness, batch, row assembly.
Covers B1 (formula injection), B6 (ist), B13 (salary/naive-dt), B15 (batch)."""
from datetime import datetime, timezone

import pytest

from pipelines.common import enrich
from pipelines.common.config import OUTPUT_COLUMNS, Config
from pipelines.common.models import Posting


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Engineer", company="C",
                apply_url="https://c.com/1")
    base.update(kw)
    return Posting(**base)


@pytest.fixture
def cfg():
    return Config(tier_name="t")


# --------------------------- India eligibility ---------------------------- #
@pytest.mark.parametrize("region,expected", [
    ("Bangalore, India", "Yes"),
    ("Worldwide", "Yes"),
    ("Anywhere", "Yes"),
    ("US only", "No"),
    ("United States", "No"),
    ("Bristol, UK", "Maybe"),      # B6: 'ist' must NOT match Br-ist-ol
    ("Istanbul, Turkey", "Maybe"),  # B6
    ("", "Maybe"),
])
def test_india_eligible(region, expected, cfg):
    assert enrich.india_eligible(mk(region_raw=region), cfg) == expected


# ------------------------------- salary ----------------------------------- #
def test_salary_orders_inverted_range(cfg):
    assert enrich.salary_display(mk(salary_min=100000, salary_max=50000)) == "$50,000–$100,000"


def test_salary_keeps_zero_min(cfg):
    # B13: a legitimate 0 must not be dropped as falsy.
    assert enrich.salary_display(mk(salary_min=0, salary_max=90000)) == "$0–$90,000"


def test_salary_string_input_no_crash(cfg):
    assert enrich.salary_display(mk(salary_min="50,000")) == "$50,000"


def test_salary_raw_wins(cfg):
    assert enrich.salary_display(mk(salary_raw="₹ 15,000 /month")) == "₹ 15,000 /month"


# ----------------------- freshness / closing (naive) ---------------------- #
def test_freshness_handles_naive_datetime():
    # B13: naive datetime must not crash the aware-UTC subtraction.
    assert enrich.freshness_label(datetime(2020, 1, 1)) != "Unknown"


def test_closing_soon_handles_naive_datetime():
    future = datetime(2999, 1, 1)  # naive
    assert enrich.closing_soon(future, 7) in ("No", "") or "left" in enrich.closing_soon(future, 7)


def test_closing_soon_past_is_closed():
    past = datetime(2000, 1, 1, tzinfo=timezone.utc)
    assert enrich.closing_soon(past, 7) == "Closed"


# --------------------------- graduation batch ----------------------------- #
def test_graduation_batch_explicit():
    out = enrich.graduation_batch(mk(description_text="Open to 2025 batch only"))
    assert "2025" in out and "inferred" not in out


def test_graduation_batch_year_before_keyword():
    # B15: "2023-24 batch" (keyword after year) must be picked up + tail expanded.
    out = enrich.graduation_batch(mk(description_text="Eligible: 2023-24 batch"))
    assert "2023" in out and "2024" in out and "inferred" not in out


def test_graduation_batch_inferred_when_absent():
    assert "inferred" in enrich.graduation_batch(mk(description_text="no batch info"))


# -------------------- formula injection (B1, security) -------------------- #
@pytest.mark.parametrize("dangerous", ["=HYPERLINK(1)", "+1+1", "-2+3", "@SUM(A1)",
                                       "\t=cmd", "\r=cmd"])
def test_row_as_list_neutralizes_formulas(dangerous):
    row = {c: "" for c in OUTPUT_COLUMNS}
    row["Company"] = dangerous
    out = enrich.row_as_list(row, OUTPUT_COLUMNS)
    company = out[OUTPUT_COLUMNS.index("Company")]
    assert company.startswith("'"), f"unsanitized: {company!r}"


def test_row_as_list_leaves_safe_values_untouched():
    row = {c: "" for c in OUTPUT_COLUMNS}
    row["Company"] = "Acme Corp"
    out = enrich.row_as_list(row, OUTPUT_COLUMNS)
    assert out[OUTPUT_COLUMNS.index("Company")] == "Acme Corp"


# ------------------------------ to_row shape ------------------------------ #
def test_to_row_populates_all_columns_without_crash_on_nones(cfg):
    p = mk(title="Eng", posted_date=None, deadline=None, salary_min=None)
    enrich.enrich(p, cfg)
    row = enrich.to_row(p, is_new=True)
    assert set(row.keys()) == set(OUTPUT_COLUMNS)
    assert row["New"] == "🆕"
    # every value is a string (safe for CSV/Sheets)
    assert all(isinstance(v, str) for v in row.values())
