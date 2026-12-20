"""Unit tests for build_summary in sarb_flow (no Prefect run, no database)."""

from sarb_flow import build_summary

LOAD_LINES = [
    "2026-12-19 18:00:01,000 INFO load_raw: EXCX135D: inserted 1 new rows",
    "2026-12-19 18:00:01,100 INFO load_raw: MMRD000A: inserted 2 new rows",
    "2026-12-19 18:00:01,200 INFO load_raw: CPI1000F: inserted 0 new rows",
]
NOTHING_NEW_LINES = [
    "2026-12-19 18:00:01,000 INFO load_raw: EXCX135D: inserted 0 new rows",
    "2026-12-19 18:00:01,100 INFO load_raw: MMRD000A: inserted 0 new rows",
    "2026-12-19 18:00:01,200 INFO load_raw: CPI1000F: inserted 0 new rows",
]
TEST_LINES = [
    "09:24:09  Completed successfully",
    "09:24:09  Done. PASS=28 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=28",
]


def test_adds_up_rows_inserted_across_all_series():
    summary = build_summary(LOAD_LINES, TEST_LINES, 10)
    assert "new raw rows: 3;" in summary


def test_reports_zero_when_the_loader_inserted_nothing():
    summary = build_summary(NOTHING_NEW_LINES, TEST_LINES, 10)
    assert "new raw rows: 0;" in summary


def test_reports_unknown_rows_when_the_loader_wording_is_not_recognised():
    summary = build_summary(["something else entirely"], TEST_LINES, 10)
    assert "new raw rows: unknown;" in summary


def test_takes_the_dbt_result_from_the_done_line():
    summary = build_summary(LOAD_LINES, TEST_LINES, 10)
    assert "dbt test: PASS=28 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=28;" in summary


def test_reports_unknown_dbt_result_without_a_done_line():
    summary = build_summary(LOAD_LINES, ["Completed successfully"], 10)
    assert "dbt test: unknown;" in summary


def test_rounds_the_seconds():
    summary = build_summary(LOAD_LINES, TEST_LINES, 21.6)
    assert summary.endswith("took 22s")
