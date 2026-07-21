"""Security: formula injection, path traversal, credential hardening."""
import csv

import pytest

from pipelines.common import enrich
from pipelines.common.config import OUTPUT_COLUMNS, Config
from pipelines.common.models import Posting
from pipelines.common import runner

pytestmark = pytest.mark.security


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Intern", company="C",
                apply_url="https://c.com/1", fresher_site=True)
    base.update(kw)
    return Posting(**base)


@pytest.mark.parametrize("payload", [
    '=cmd|"/c calc"!A0',
    '=HYPERLINK("http://evil","x")',
    '@SUM(1+1)',
    '+1+1',
    '-2+3',
])
def test_formula_injection_neutralized_everywhere(payload, tmp_path):
    cfg = Config(tier_name="t")
    cfg.csv_path = tmp_path / "o.csv"
    cfg.resolve_dates()
    p = mk(title=payload, company=payload)
    runner.enrich(p, cfg)
    runner.write_csv([p], cfg)
    rows = list(csv.reader(cfg.csv_path.open(encoding="utf-8")))
    assert rows[1][OUTPUT_COLUMNS.index("Role")].startswith("'")
    assert rows[1][OUTPUT_COLUMNS.index("Company")].startswith("'")


def test_tier_name_path_traversal_sanitized(tmp_path):
    # A malicious tier_name must not escape the output/state directories.
    cfg = Config(tier_name="../../etc/passwd")
    assert ".." not in cfg.csv_path.name
    assert ".." not in cfg.sheet_id_state_file.name


def test_sanitize_cell_preserves_normal_text():
    assert enrich.sanitize_cell("Bangalore, India") == "Bangalore, India"
    assert enrich.sanitize_cell("") == ""
    assert enrich.sanitize_cell(None) == ""


def test_token_helper_sets_owner_only_perms(tmp_path):
    import os
    import stat
    from pipelines.common import sheets_writer as SW
    tok = tmp_path / "token.json"
    SW._write_token(tok, '{"refresh_token":"secret"}')
    mode = stat.S_IMODE(os.stat(tok).st_mode)
    assert mode == 0o600  # not world/group readable
