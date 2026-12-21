"""Integration tests for run_audit: real SQL, rolled back after each test."""

import uuid
from contextlib import nullcontext
from datetime import date

import pytest

import run_audit
from test_load_raw_db import conn  # noqa: F401  (reuse the rollback fixture)

pytestmark = pytest.mark.integration


@pytest.fixture
def run_id(conn, monkeypatch):
    # nullcontext hands over the test connection without committing or closing it
    monkeypatch.setattr(run_audit, "connect", lambda: nullcontext(conn))
    return uuid.uuid4()


UNTOUCHED = ("running", None, False, 0, 0, 0, None, None)


def start_bystander(conn):
    """Start a second run that the code under test must leave alone."""
    other_id = uuid.uuid4()
    run_audit.start_run(other_id)
    return other_id


def audit_row(conn, run_id):
    return conn.execute(
        """
        SELECT status, backfill_from, completed_at IS NOT NULL,
               fetched_observations, inserted_rows, revised_periods,
               dbt_test_result, error_message
        FROM ops.etl_run_audit
        WHERE run_id = %s
        """,
        (run_id,),
    ).fetchone()


def test_start_run_records_a_running_run(conn, run_id):
    run_audit.start_run(run_id, "2020-01-01")

    assert audit_row(conn, run_id) == (
        "running", date(2020, 1, 1), False, 0, 0, 0, None, None
    )


def test_finish_run_records_success_and_clears_the_error(conn, run_id):
    other_id = start_bystander(conn)
    run_audit.start_run(run_id)
    run_audit.fail_run(run_id, "earlier problem")
    # fail_run set a finish time; clear it so finish_run has to set its own
    conn.execute(
        "UPDATE ops.etl_run_audit SET completed_at = NULL WHERE run_id = %s",
        (run_id,),
    )
    metrics = {"fetched_observations": 24, "inserted_rows": 3, "revised_periods": 1}

    run_audit.finish_run(run_id, metrics, "PASS=45")

    assert audit_row(conn, run_id) == (
        "success", None, True, 24, 3, 1, "PASS=45", None
    )
    assert audit_row(conn, other_id) == UNTOUCHED


def test_fail_run_records_failure_and_cuts_a_long_message(conn, run_id):
    other_id = start_bystander(conn)
    run_audit.start_run(run_id)

    run_audit.fail_run(run_id, "x" * 5000)

    assert audit_row(conn, run_id) == (
        "failed", None, True, 0, 0, 0, None, "x" * 4000
    )
    assert audit_row(conn, other_id) == UNTOUCHED
