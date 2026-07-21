"""Google Sheets upsert idempotency + safety, driven by a fake Sheets service.
Covers B1 (sanitized cells reach the sheet), B3 (empty-url idempotency),
apply-idx derivation, and _col_letter."""
import pytest

from pipelines.common import sheets_writer as SW
from pipelines.common.config import OUTPUT_COLUMNS, Config
from pipelines.common.models import Posting

pytestmark = pytest.mark.idempotency

APPLY_IDX = OUTPUT_COLUMNS.index("Official Apply Link")


# ------------------------------ fake service ------------------------------ #
class _Exec:
    def __init__(self, result):
        self._result = result

    def execute(self):
        return self._result


class FakeValues:
    def __init__(self, store):
        self.store = store

    def get(self, spreadsheetId, range):
        if range.strip().endswith("1"):            # header row range A1:T1
            return _Exec({"values": [self.store["header"]] if self.store["header"] else []})
        return _Exec({"values": list(self.store["rows"])})  # data range A2:T

    def update(self, spreadsheetId, range, valueInputOption, body):
        self.store["header"] = body["values"][0]
        return _Exec({})

    def append(self, spreadsheetId, range, valueInputOption, insertDataOption, body):
        self.store["rows"].extend(body["values"])
        self.store["append_calls"] += 1
        return _Exec({})

    def batchUpdate(self, spreadsheetId, body):
        for entry in body["data"]:
            rng = entry["range"]              # e.g. Jobs!A5:T5
            rownum = int(rng.split("!A")[1].split(":")[0])
            self.store["rows"][rownum - 2] = entry["values"][0]
        self.store["update_calls"] += 1
        return _Exec({})


class FakeSpreadsheets:
    def __init__(self, store):
        self._values = FakeValues(store)

    def values(self):
        return self._values

    def create(self, body, fields):
        return _Exec({"spreadsheetId": "FAKE_SID"})


class FakeService:
    def __init__(self, store):
        self._ss = FakeSpreadsheets(store)

    def spreadsheets(self):
        return self._ss


@pytest.fixture
def store():
    return {"header": list(OUTPUT_COLUMNS), "rows": [],
            "append_calls": 0, "update_calls": 0}


@pytest.fixture
def cfg(store, monkeypatch):
    c = Config(tier_name="t", spreadsheet_id="FAKE_SID")
    c.resolve_dates()
    monkeypatch.setattr(SW, "_service", lambda cfg: FakeService(store))
    return c


def mk(**kw) -> Posting:
    base = dict(source="s", external_id="1", title="Data Intern", company="Acme",
                apply_url="https://acme.com/1", fresher_site=True)
    base.update(kw)
    return Posting(**base)


def enriched(p, cfg):
    from pipelines.common.enrich import enrich
    return enrich(p, cfg)


# --------------------------------- tests ---------------------------------- #
def test_col_letter():
    assert SW._col_letter(1) == "A"
    assert SW._col_letter(20) == "T"
    assert SW._col_letter(27) == "AA"


def test_first_run_appends_all(cfg, store):
    posts = [enriched(mk(external_id="1", apply_url="https://acme.com/1"), cfg),
             enriched(mk(external_id="2", apply_url="https://acme.com/2"), cfg)]
    new, updated = SW.write(posts, cfg, OUTPUT_COLUMNS)
    assert (new, updated) == (2, 0)
    assert len(store["rows"]) == 2


def test_second_run_is_idempotent(cfg, store):
    posts = [enriched(mk(external_id="1", apply_url="https://acme.com/1"), cfg),
             enriched(mk(external_id="2", apply_url="https://acme.com/2"), cfg)]
    SW.write(posts, cfg, OUTPUT_COLUMNS)          # run 1 -> 2 rows
    new, updated = SW.write(posts, cfg, OUTPUT_COLUMNS)  # run 2 -> update, no append
    assert new == 0 and updated == 2
    assert len(store["rows"]) == 2                # B3: no duplicate rows


def test_empty_apply_url_not_appended(cfg, store):
    # B3: rows without a stable apply URL can't be upserted; skip, don't dup.
    posts = [enriched(mk(external_id="x", apply_url=""), cfg)]
    new, updated = SW.write(posts, cfg, OUTPUT_COLUMNS)
    assert new == 0 and updated == 0
    assert len(store["rows"]) == 0


def test_formula_cell_sanitized_in_sheet(cfg, store):
    p = enriched(mk(company="=IMPORTXML(1)", apply_url="https://acme.com/9"), cfg)
    SW.write([p], cfg, OUTPUT_COLUMNS)
    company_cell = store["rows"][0][OUTPUT_COLUMNS.index("Company")]
    assert company_cell.startswith("'")


def test_duplicate_links_in_one_batch_appended_once(cfg, store):
    posts = [enriched(mk(external_id="1", apply_url="https://acme.com/dup"), cfg),
             enriched(mk(external_id="2", apply_url="https://acme.com/dup"), cfg)]
    new, _ = SW.write(posts, cfg, OUTPUT_COLUMNS)
    assert new == 1 and len(store["rows"]) == 1
