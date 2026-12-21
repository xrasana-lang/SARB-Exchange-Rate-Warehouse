"""Tests for audit wiring in sarb_pipeline (no Prefect server or database)."""

import logging

import pytest

import sarb_flow

METRICS = {"fetched_observations": 24, "inserted_rows": 3, "revised_periods": 1}
DBT_LINES = ["Done. PASS=45"]


@pytest.fixture
def calls(monkeypatch):
    made = []

    def fake(name, result=None):
        def record(*args):
            made.append((name, *args))
            return result

        monkeypatch.setattr(sarb_flow, name, record)

    fake("start_run")
    fake("load_raw", METRICS)
    fake("dbt_build", DBT_LINES)
    fake("dbt_source_freshness")
    fake("finish_run")
    fake("fail_run")
    monkeypatch.setattr(sarb_flow, "get_run_logger", lambda: logging.getLogger("test"))
    return made


def names(calls):
    return [call[0] for call in calls]


def break_step(monkeypatch, name, error):
    def fail(*args):
        raise error

    monkeypatch.setattr(sarb_flow, name, fail)


def test_successful_run_is_started_then_finished(calls):
    sarb_flow.sarb_pipeline.fn()

    assert names(calls) == [
        "start_run", "load_raw", "dbt_build", "dbt_source_freshness", "finish_run"
    ]
    run_id = calls[0][1]
    assert calls[0] == ("start_run", run_id, None)
    assert calls[1][1] is None
    assert calls[-1] == ("finish_run", run_id, METRICS, "PASS=45")


def test_failed_step_marks_the_run_failed(calls, monkeypatch):
    break_step(monkeypatch, "dbt_build", RuntimeError("boom"))

    with pytest.raises(RuntimeError, match="boom"):
        sarb_flow.sarb_pipeline.fn()

    assert names(calls) == ["start_run", "load_raw", "fail_run"]
    assert calls[-1] == ("fail_run", calls[0][1], "boom")


def test_audit_failure_does_not_hide_the_original_error(calls, monkeypatch):
    break_step(monkeypatch, "dbt_build", RuntimeError("boom"))
    break_step(monkeypatch, "fail_run", ConnectionError("database down"))

    with pytest.raises(RuntimeError, match="boom"):
        sarb_flow.sarb_pipeline.fn()


def test_bad_backfill_date_writes_no_audit_record(calls):
    with pytest.raises(ValueError):
        sarb_flow.sarb_pipeline.fn("yesterday")

    assert calls == []


def test_backfill_date_reaches_the_audit_record_and_loader(calls):
    sarb_flow.sarb_pipeline.fn("2020-01-01")

    assert calls[0] == ("start_run", calls[0][1], "2020-01-01")
    assert calls[1][1] == "2020-01-01"
