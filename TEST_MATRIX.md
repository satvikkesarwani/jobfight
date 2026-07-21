# TEST MATRIX

Coverage of components × scenarios. Each confirmed bug from the audit has a
regression test. Risk: 🔴 high · 🟠 medium · 🟢 low.

| Component | Source | Test type | Scenario | Expected result | Test file | Status | Risk | Notes |
|---|---|---|---|---|---|---|---|---|
| models.dedup_key | — | unit | different query-id jobs | stay distinct | test_models | ✅ | 🔴 | bug B2 |
| models.dedup_key | — | unit | http/https/www variants | merge | test_models | ✅ | 🟠 | |
| models.dedup_key | — | unit | empty url, diff jobs | distinct via source\|id | test_models | ✅ | 🔴 | B2 |
| models.remote_flag | — | unit | default value | False | test_models | ✅ | 🟠 | B4 |
| classify.is_fresher | — | unit | intern/junior/newgrad/associate | fresher=True | test_classify | ✅ | 🟢 | |
| classify.is_fresher | — | unit | senior/staff/lead/"Senior Associate" | fresher=False | test_classify | ✅ | 🔴 | B5 |
| classify.is_fresher | — | unit | "1 to 3 years" range | fresher=False | test_classify | ✅ | 🟠 | B15 |
| classify.experience | — | unit | range/min/no-exp/4-yr-degree | correct req years | test_classify | ✅ | 🟠 | B15 |
| classify.role_category | — | unit | "Photographic"≠Design | correct category | test_classify | ✅ | 🟢 | B15 |
| classify.work_mode | — | unit | city + no remote flag | Onsite | test_classify | ✅ | 🟠 | B4 |
| classify | — | unit | None title/company/tags | no crash | test_classify | ✅ | 🟠 | |
| enrich.india_eligible | — | unit | Bristol/Istanbul ("ist") | not "Yes" | test_enrich | ✅ | 🔴 | B6 |
| enrich.salary_display | — | unit | inverted / 0-min / str | correct, no crash | test_enrich | ✅ | 🟠 | B13 |
| enrich.freshness/closing | — | unit | naive datetime | no crash | test_enrich | ✅ | 🟠 | B13 |
| enrich.graduation_batch | — | unit | "2023-24 batch" | parsed + tail expand | test_enrich | ✅ | 🟢 | B15 |
| enrich.row_as_list | — | security | =,+,-,@,tab,CR cells | neutralized `'` | test_enrich/test_security | ✅ | 🔴 | B1 |
| utils.parse_date | — | unit | huge epoch / ms / naive / bad | None or aware UTC | test_utils | ✅ | 🟠 | B10 |
| utils.parse_relative_date | — | unit | "a month ago", "3 weeks" | parsed | test_utils | ✅ | 🟢 | B16 |
| utils.fetch_json | — | resilience | permanent 404 | not retried (1 call) | test_utils | ✅ | 🟠 | B12 |
| utils.fetch_json | — | resilience | 429/5xx/transport | retried | test_utils | ✅ | 🟠 | B12 |
| utils.fetch_json | — | resilience | malformed JSON | not retried, raises | test_utils | ✅ | 🟠 | B12 |
| utils | — | resilience | Retry-After header | parsed | test_utils | ✅ | 🟢 | B12 |
| dedup | — | idempotency | run twice | stable, no dup | test_dedup | ✅ | 🔴 | B2 |
| dedup | — | idempotency | different jobs not merged | preserved | test_dedup | ✅ | 🔴 | B2 |
| runner.fetch_all | all | resilience | one source raises | others survive | test_runner | ✅ | 🔴 | isolation |
| runner.process | — | resilience | enrich raises on one | batch survives | test_runner | ✅ | 🟠 | B11 |
| runner.write_csv | — | security | atomic + formula cell | temp+rename, `'` | test_runner/test_security | ✅ | 🔴 | B1 |
| sheets_writer | — | idempotency | second run | no dup rows | test_sheets_writer | ✅ | 🔴 | B3 |
| sheets_writer | — | idempotency | empty apply_url | skipped, not dup | test_sheets_writer | ✅ | 🔴 | B3 |
| sheets_writer | — | idempotency | dup links in one batch | appended once | test_sheets_writer | ✅ | 🟠 | |
| sheets_writer | — | security | formula cell to sheet | neutralized | test_sheets_writer | ✅ | 🔴 | B1 |
| sheets_writer._col_letter | — | unit | 1/20/27 | A/T/AA | test_sheets_writer | ✅ | 🟢 | |
| config | — | security | tier_name "../.." | sanitized path | test_security | ✅ | 🟠 | B16 |
| sheets auth | — | security | token file perms | 0600 | test_security | ✅ | 🟠 | B16 |
| adapter contract | every source | contract | empty response | `[]` | test_adapter_contract | ✅ | 🟠 | |
| adapter contract | every source | contract | list-shaped JSON | `[]` no crash | test_adapter_contract | ✅ | 🔴 | B8 |
| adapter contract | every source | contract | garbage HTML | `[]` no crash | test_adapter_contract | ✅ | 🟠 | |
| parser field-map | greenhouse/lever/ashby/remoteok/remotive/jobicy/arbeitnow/themuse/unstop/internshala/freshersworld | unit | crafted fixture | correct fields | test_source_parsers | ✅ | 🟠 | B9,B14 |
| parser attribution | remoteok/remotive | unit | source + link retained | present | test_source_parsers | ✅ | 🟠 | |
| parser isolation | greenhouse | resilience | one bad record | good record kept | test_source_parsers | ✅ | 🟠 | |
| data quality | synthetic | quality | valid-link/title/dup thresholds | pass/fail correctly | test_data_quality | ✅ | 🟠 | |
| live smoke | remoteok/remotive/greenhouse | live | real endpoint schema | reachable + schema ok | test_live_smoke | ⏭️ opt-in | 🟢 | `-m live` |

## Not covered — component does not exist
| Area | Reason |
|---|---|
| Database migrations/txns/constraints | no database in system |
| Redis / queue / worker crash | no queue or workers |
| Scheduler daemon | runs are invoked, not daemonized |
| Notification dedup | no notification component |
| Load/perf at 100k rows | no persistence layer to load; see PRODUCTION_READINESS |

These are architectural gaps, tracked in `PRODUCTION_READINESS.md`, not test gaps.
