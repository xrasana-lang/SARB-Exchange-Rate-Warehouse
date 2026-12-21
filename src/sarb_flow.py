"""Prefect flow for the SARB warehouse.

Runs the pipeline steps in order. Each step is a task, so Prefect records
its state, and a failed step fails the whole flow.

Usage: uv run --env-file .env python src/sarb_flow.py [--backfill-from YYYY-MM-DD]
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

from run_audit import fail_run, finish_run, start_run

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DBT = str(Path(sys.executable).parent / "dbt")
DBT_DIRS = ["--project-dir", "dbt", "--profiles-dir", "dbt"]

# load_raw is safe to retry: it fetches first, writes in one transaction, and
# skips rows it already stored. Delays are in seconds (30 s, 2 min, 5 min).
LOAD_RETRIES = 3
LOAD_RETRY_DELAYS = [30, 120, 300]


def run_command(command):
    """Run a command from the project root; raise if it exits non-zero.

    Returns the non-empty output lines so the flow can summarise them.
    """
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


def build_summary(load_lines, test_lines, seconds):
    """One line describing the run, built from what the commands printed."""
    inserted = [
        int(n)
        for line in load_lines
        for n in re.findall(r"inserted (\d+) new rows", line)
    ]
    new_rows = str(sum(inserted)) if inserted else "unknown"
    dbt_line = next((line for line in test_lines if "Done." in line), "")
    dbt_result = dbt_line.split("Done.", 1)[1].strip() if dbt_line else "unknown"
    return f"new raw rows: {new_rows}; dbt test: {dbt_result}; took {seconds:.0f}s"


def parse_load_metrics(load_lines):
    """Extract machine-readable metrics emitted by load_raw."""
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
    return {}


def parse_dbt_result(test_lines):
    """Return the dbt summary after its Done. marker, if present."""
    line = next((line for line in test_lines if "Done." in line), "")
    return line.split("Done.", 1)[1].strip() if line else "unknown"


def load_command(backfill_from=None, run_id: UUID | None = None):
    """Build the loader command; reject a bad date before anything runs."""
    command = [sys.executable, "src/load_raw.py"]
    if backfill_from:
        parsed = date.fromisoformat(backfill_from)
        if parsed.isoformat() != backfill_from:
            raise ValueError(
                f"backfill_from must look like 2020-01-01, got {backfill_from!r}"
            )
        command += ["--backfill-from", backfill_from]
    if run_id:
        command += ["--run-id", str(run_id)]
    return command


@task(retries=LOAD_RETRIES, retry_delay_seconds=LOAD_RETRY_DELAYS)
def load_raw(command):
    return run_command(command)


@task
def dbt_seed():
    run_command([DBT, "seed", *DBT_DIRS])


@task
def dbt_run():
    run_command([DBT, "run", *DBT_DIRS])


@task
def dbt_test():
    return run_command([DBT, "test", *DBT_DIRS])


@task
def dbt_source_freshness():
    run_command([DBT, "source", "freshness", *DBT_DIRS])


@flow
def sarb_pipeline(backfill_from: str | None = None):
    logger = get_run_logger()
    started = time.monotonic()
    run_id = uuid4()
    command = load_command(backfill_from, run_id)
    start_run(run_id, backfill_from)
    if backfill_from:
        logger.info("Backfill requested from %s", backfill_from)
    logger.info("Pipeline audit run_id: %s", run_id)
    try:
        load_lines = load_raw(command)
        dbt_seed()
        dbt_run()
        test_lines = dbt_test()
        dbt_source_freshness()
        metrics = parse_load_metrics(load_lines)
        finish_run(run_id, metrics, parse_dbt_result(test_lines))
        logger.info(
            "Run summary: %s",
            build_summary(load_lines, test_lines, time.monotonic() - started),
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
    parser.add_argument(
        "--backfill-from",
        metavar="YYYY-MM-DD",
        help="also backfill history from this date (passed to load_raw.py)",
    )
    args = parser.parse_args()
    sarb_pipeline(backfill_from=args.backfill_from)
