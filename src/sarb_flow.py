"""Prefect flow for the SARB warehouse.

Runs the pipeline steps in order. Each step is a task, so Prefect records
its state, and a failed step fails the whole flow.

Usage: uv run --env-file .env python src/sarb_flow.py
"""

import re
import subprocess
import sys
import time
from pathlib import Path

from prefect import flow, get_run_logger, task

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


@task(retries=LOAD_RETRIES, retry_delay_seconds=LOAD_RETRY_DELAYS)
def load_raw():
    return run_command([sys.executable, "src/load_raw.py"])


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
def sarb_pipeline():
    logger = get_run_logger()
    started = time.monotonic()
    load_lines = load_raw()
    dbt_seed()
    dbt_run()
    test_lines = dbt_test()
    dbt_source_freshness()
    logger.info(
        "Run summary: %s",
        build_summary(load_lines, test_lines, time.monotonic() - started),
    )


if __name__ == "__main__":
    sarb_pipeline()
