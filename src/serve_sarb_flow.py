"""Serve the SARB pipeline on a schedule.

Registers a deployment with Prefect and waits for scheduled runs.
This process must stay running for runs to start.

Usage: uv run --env-file .env python src/serve_sarb_flow.py
"""

from prefect.schedules import Cron

from sarb_flow import sarb_pipeline

if __name__ == "__main__":
    sarb_pipeline.serve(
        name="sarb-pipeline-weekdays",
        schedule=Cron("0 18 * * 1-5", timezone="Africa/Johannesburg"),
    )
