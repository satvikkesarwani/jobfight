"""Posting model + URL canonicalization + dedup_key. Covers bug B2, B4."""
from pipelines.common.models import Posting, canonical_url


def test_remote_flag_defaults_false():
    # B4: default must be False so onsite jobs aren't mislabeled Remote.
    assert Posting(source="s", external_id="1", title="t", company="c",
                   apply_url="u").remote_flag is False


def test_canonical_url_strips_tracking_keeps_identity():
    assert canonical_url("https://x.com/j/1?utm_source=li&utm_medium=x") == "x.com/j/1"
    # identity-bearing query params are preserved
    assert canonical_url("https://x.com/apply?jobId=123") == "x.com/apply?jobid=123"


def test_canonical_url_normalizes_scheme_www_slash():
    a = canonical_url("http://example.com/job/1/")
    b = canonical_url("https://www.example.com/job/1")
    assert a == b == "example.com/job/1"


def mk(**kw):
    base = dict(source="s", external_id="1", title="Eng", company="Acme",
                apply_url="https://acme.com/apply")
    base.update(kw)
    return Posting(**base)


def test_dedup_key_does_not_merge_different_query_ids():
    # B2: two different jobs distinguished only by a query id must stay distinct.
    a = mk(apply_url="https://acme.com/apply?jobId=111")
    b = mk(apply_url="https://acme.com/apply?jobId=222")
    assert a.dedup_key() != b.dedup_key()


def test_dedup_key_merges_scheme_www_variants():
    a = mk(apply_url="http://acme.com/j/1")
    b = mk(apply_url="https://www.acme.com/j/1/")
    assert a.dedup_key() == b.dedup_key()


def test_dedup_key_empty_url_uses_source_extid_not_company_title():
    # B2: empty apply_url must NOT collapse different jobs via company|title.
    a = mk(apply_url="", external_id="A", title="Engineer", company="Acme")
    b = mk(apply_url="", external_id="B", title="Engineer", company="Acme")
    assert a.dedup_key() != b.dedup_key()
    assert a.dedup_key() == "s|a"


def test_dedup_key_is_deterministic():
    p = mk(apply_url="https://acme.com/j/9?utm_campaign=z")
    assert p.dedup_key() == p.dedup_key()
