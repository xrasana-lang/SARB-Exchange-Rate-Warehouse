"""Write operational audit records for SARB pipeline runs."""

import os
from uuid import UUID

import psycopg


def connect():
    """Open a PostgreSQL connection using the pipeline environment."""
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def start_run(run_id: UUID, backfill_from: str | None = None) -> None:
    """Create a running audit record before pipeline work begins."""
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO ops.etl_run_audit (run_id, backfill_from)
            VALUES (%s, %s)
            """,
            (run_id, backfill_from),
        )


def finish_run(run_id: UUID, metrics: dict, dbt_test_result: str) -> None:
    """Mark a run successful and store its metrics and dbt result."""
    with connect() as conn:
        conn.execute(
            """
            UPDATE ops.etl_run_audit
            SET completed_at = now(),
                status = 'success',
                fetched_observations = %s,
                inserted_rows = %s,
                revised_periods = %s,
                dbt_test_result = %s,
                error_message = NULL
            WHERE run_id = %s
            """,
            (
                metrics.get("fetched_observations", 0),
                metrics.get("inserted_rows", 0),
                metrics.get("revised_periods", 0),
                dbt_test_result,
                run_id,
            ),
        )


def fail_run(run_id: UUID, error_message: str) -> None:
    """Mark a run failed and retain a bounded error message."""
    with connect() as conn:
        conn.execute(
            """
            UPDATE ops.etl_run_audit
            SET completed_at = now(),
                status = 'failed',
                error_message = %s
            WHERE run_id = %s
            """,
            (error_message[:4000], run_id),
        )
