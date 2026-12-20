"""Prefect flow for the SARB warehouse.

Runs the pipeline steps in order. Each step is a task, so Prefect records
its state, and a failed step fails the whole flow.

Usage: uv run --env-file .env python src/sarb_flow.py
"""

import subprocess
import sys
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
    """Run a command from the project root; raise if it exits non-zero."""
    logger = get_run_logger()
    logger.info("Running: %s", " ".join(command))
    result = subprocess.run(
        command, cwd=PROJECT_ROOT, capture_output=True, text=True
    )
    if result.stdout:
        logger.info("Output:\n%s", result.stdout)
    if result.returncode != 0:
        logger.error("Error output:\n%s", result.stderr)
        raise RuntimeError(
            f"Command failed with exit code {result.returncode}: {' '.join(command)}"
        )


@task(retries=LOAD_RETRIES, retry_delay_seconds=LOAD_RETRY_DELAYS)
def load_raw():
    run_command([sys.executable, "src/load_raw.py"])


@task
def dbt_seed():
    run_command([DBT, "seed", *DBT_DIRS])


@task
def dbt_run():
    run_command([DBT, "run", *DBT_DIRS])


@task
def dbt_test():
    run_command([DBT, "test", *DBT_DIRS])


@task
def dbt_source_freshness():
    run_command([DBT, "source", "freshness", *DBT_DIRS])


@flow
def sarb_pipeline():
    load_raw()
    dbt_seed()
    dbt_run()
    dbt_test()
    dbt_source_freshness()


if __name__ == "__main__":
    sarb_pipeline()
