from pipelines.tier_bulk.companies_data import (
    ALL_CANDIDATES,
    KNOWN_ATS,
    MNC_CANDIDATE_COUNT,
    MNC_COMPANY_COUNT,
)


def test_all_candidates_are_normalized():
    assert ALL_CANDIDATES == sorted(set(ALL_CANDIDATES))
    assert all(slug == slug.strip() for slug in ALL_CANDIDATES)
    assert all(slug == slug.lower() for slug in ALL_CANDIDATES)


def test_known_ats_slugs_are_normalized():
    for slugs in KNOWN_ATS.values():
        assert slugs == sorted(set(slugs))
        assert all(slug == slug.strip() for slug in slugs)
        assert all(slug == slug.lower() for slug in slugs)


def test_mnc_expansion_is_large_enough_for_bulk_probe():
    assert MNC_COMPANY_COUNT >= 1000
    assert MNC_CANDIDATE_COUNT >= 5000
    assert len(ALL_CANDIDATES) >= 7500
