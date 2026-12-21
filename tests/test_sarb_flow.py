"""Unit tests for sarb_flow helpers (no Prefect run, no database)."""

from uuid import UUID
import sys

from sarb_flow import build_summary, load_command, parse_dbt_result, parse_load_metrics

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
    assert "dbt build: PASS=28 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=28;" in summary


def test_reports_unknown_dbt_result_without_a_done_line():
    summary = build_summary(LOAD_LINES, ["Completed successfully"], 10)
    assert "dbt build: unknown;" in summary


def test_rounds_the_seconds():
    summary = build_summary(LOAD_LINES, TEST_LINES, 21.6)
    assert summary.endswith("took 22s")


def test_parses_machine_readable_load_metrics():
    lines = [
        "load_metrics: fetched_observations=512 inserted_rows=8 revised_periods=2"
    ]
    assert parse_load_metrics(lines) == {
        "fetched_observations": 512,
        "inserted_rows": 8,
        "revised_periods": 2,
    }


def test_returns_empty_metrics_when_loader_summary_is_missing():
    assert parse_load_metrics(["load completed"]) == {}


def test_load_command_propagates_run_id():
    run_id = UUID("11111111-1111-1111-1111-111111111111")
    assert load_command("2020-01-01", run_id) == [
        sys.executable,
        "src/load_raw.py",
        "--backfill-from",
        "2020-01-01",
        "--run-id",
        str(run_id),
    ]


def test_parse_dbt_result_returns_summary_or_unknown():
    assert parse_dbt_result(TEST_LINES) == "PASS=28 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=28"
    assert parse_dbt_result(["Completed successfully"]) == "unknown"
