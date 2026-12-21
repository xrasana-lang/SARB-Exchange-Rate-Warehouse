"""Prefect flow for the SARB warehouse.

Usage: uv run --env-file .env python src/sarb_flow.py [--backfill-from YYYY-MM-DD] [--reconcile]
"""

import argparse
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from prefect import flow, get_run_logger, task

from load_raw import DEFAULT_FIRST_START, main as load_raw_main
from run_audit import fail_run, finish_run, start_run

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DBT = str(Path(sys.executable).parent / "dbt")
DBT_DIRS = ["--project-dir", "dbt", "--profiles-dir", "dbt"]

LOAD_RETRIES = 3
LOAD_RETRY_DELAYS = [30, 120, 300]


def run_command(command):
    """Run a command from the project root and return its non-empty output lines."""
    logger = get_run_logger()
    logger.info("Running: %s", " ".join(command))
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    lines = []
    for line in process.stdout:
        if line.strip():
            logger.info("%s", line.rstrip())
            lines.append(line.rstrip())
    returncode = process.wait()
    if returncode != 0:
        raise RuntimeError(
            f"Command failed with exit code {returncode}: {' '.join(command)}"
        )
    return lines


def build_summary(metrics, dbt_lines, seconds):
    """Build a run summary from structured loader metrics and dbt output."""
    if not isinstance(metrics, dict):
        metrics = parse_load_metrics(metrics)
    new_rows = str(metrics.get("inserted_rows", "unknown"))
    dbt_result = parse_dbt_result(dbt_lines)
    return f"new raw rows: {new_rows}; dbt build: {dbt_result}; took {seconds:.0f}s"


def parse_load_metrics(load_lines):
    """Compatibility helper for older callers; new flow tasks return a dict."""
    if isinstance(load_lines, dict):
        return load_lines
    pattern = re.compile(
        r"load_metrics: fetched_observations=(\d+) inserted_rows=(\d+) revised_periods=(\d+)"
    )
    for line in load_lines:
        match = pattern.search(line)
        if match:
            return {
                "fetched_observations": int(match.group(1)),
                "inserted_rows": int(match.group(2)),
                "revised_periods": int(match.group(3)),
            }
    inserted = [
        int(n)
        for line in load_lines
        for n in re.findall(r"inserted (\d+) new rows", line)
    ]
    if inserted:
        return {"inserted_rows": sum(inserted)}
    return {}


def parse_dbt_result(test_lines):
    """Return the dbt summary after its Done. marker, if present."""
    line = next((line for line in test_lines if "Done." in line), "")
    return line.split("Done.", 1)[1].strip() if line else "unknown"


def load_command(backfill_from=None, run_id: UUID | None = None, reconcile=False):
    """Build the standalone loader command; reject bad dates before execution."""
    command = [sys.executable, "src/load_raw.py"]
    if backfill_from:
        parsed = date.fromisoformat(backfill_from)
        if parsed.isoformat() != backfill_from:
            raise ValueError(
                f"backfill_from must look like 2020-01-01, got {backfill_from!r}"
            )
        command += ["--backfill-from", backfill_from]
    if reconcile:
        command += ["--reconcile"]
    if run_id:
        command += ["--run-id", str(run_id)]
    return command


@task(retries=LOAD_RETRIES, retry_delay_seconds=LOAD_RETRY_DELAYS)
def load_raw(backfill_from=None, run_id=None, reconcile=False):
    """Load raw data directly and return machine-readable metrics."""
    return load_raw_main(
        DEFAULT_FIRST_START,
        backfill_from=backfill_from,
        run_id=run_id,
        reconcile=reconcile,
    )


@task
def dbt_build():
    return run_command([DBT, "build", *DBT_DIRS])


@task
def dbt_source_freshness():
    run_command([DBT, "source", "freshness", *DBT_DIRS])


@flow
def sarb_pipeline(backfill_from: str | None = None, reconcile: bool = False):
    logger = get_run_logger()
    started = time.monotonic()
    run_id = uuid4()
    if backfill_from:
        parsed = date.fromisoformat(backfill_from)
        if parsed.isoformat() != backfill_from:
            raise ValueError(
                f"backfill_from must look like 2020-01-01, got {backfill_from!r}"
            )
    start_run(run_id, backfill_from)
    if backfill_from:
        logger.info("Backfill requested from %s", backfill_from)
    if reconcile:
        logger.info("Historical reconciliation requested")
    logger.info("Pipeline audit run_id: %s", run_id)
    try:
        metrics = load_raw(backfill_from, run_id, reconcile)
        dbt_lines = dbt_build()
        dbt_source_freshness()
        finish_run(run_id, metrics, parse_dbt_result(dbt_lines))
        logger.info(
            "Run summary: %s",
            build_summary(metrics, dbt_lines, time.monotonic() - started),
        )
    except Exception as exc:
        try:
            fail_run(run_id, str(exc))
        except Exception:
            logger.exception("Could not mark audit run %s as failed", run_id)
        logger.exception("Pipeline failed; audit run %s marked failed", run_id)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the SARB pipeline once.")
    parser.add_argument("--backfill-from", metavar="YYYY-MM-DD")
    parser.add_argument(
        "--reconcile",
        action="store_true",
        help="re-fetch the full configured history to find late revisions",
    )
    args = parser.parse_args()
    sarb_pipeline(backfill_from=args.backfill_from, reconcile=args.reconcile)
