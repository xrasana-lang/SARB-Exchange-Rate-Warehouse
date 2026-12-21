"""Load SARB time series history into raw.sarb_observations.

Normal mode: for each series, find the newest stored Period, re-fetch from a
lookback before it (to catch revised values), and insert.
Backfill mode: for each series, fetch the older range from BACKFILL_FROM up to
the oldest stored Period, and insert.
Append-only and idempotent in both modes.
Each fetched response is also stored as an object in S3-compatible storage
(see raw_storage.py) before the Postgres write.

Usage: uv run --env-file .env python src/load_raw.py [FIRST_LOAD_START]
       uv run --env-file .env python src/load_raw.py --backfill-from yyyy-MM-dd
       uv run --env-file .env python src/load_raw.py --reconcile
       FIRST_LOAD_START (yyyy-MM-dd) only matters for a series with no rows yet.
"""

import argparse
import json
import logging
import os
import sys
import uuid
from datetime import date, timedelta

import psycopg
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from explore_sarb import BASE_URL
from raw_storage import DEFAULT_REGION, build_object_key, ensure_bucket, make_client, upload_response

DEFAULT_FIRST_START = "2020-01-01"

log = logging.getLogger("load_raw")

HTTP_TIMEOUT_SECONDS = 30
HTTP_RETRY_STATUS_CODES = (429, 500, 502, 503, 504)
ADVISORY_LOCK_KEY = 716294381

# series code -> days to re-fetch before the newest stored Period
SERIES = {
    "EXCX135D": 14,   # USD/ZAR, daily
    "MMRD000A": 14,   # prime lending rate, daily
    "CPI1000F": 100,  # CPI, monthly: re-check roughly the last 3 months
}

LATEST_SQL = """
SELECT max((payload->>'Period')::timestamp)
FROM raw.sarb_observations
WHERE series_code = %s
"""

OLDEST_SQL = """
SELECT min((payload->>'Period')::timestamp)
FROM raw.sarb_observations
WHERE series_code = %s
"""

INSERT_SQL = """
INSERT INTO raw.sarb_observations (series_code, payload, source_url, load_id)
SELECT %(code)s, rec, %(url)s, %(load_id)s
FROM (
    SELECT DISTINCT rec
    FROM jsonb_array_elements(%(body)s::jsonb) AS rec
) AS incoming
WHERE rec IS DISTINCT FROM (
    -- the latest stored version of this period (NULL if there is none)
    SELECT stored.payload
    FROM raw.sarb_observations AS stored
    WHERE stored.series_code = %(code)s
      AND stored.payload->>'Period' = rec->>'Period'
    ORDER BY stored.loaded_at DESC, stored.raw_id DESC
    LIMIT 1
)
"""

REVISIONS_SQL = """
SELECT series_code, count(*)
FROM (
    SELECT series_code, payload->>'Period' AS period
    FROM raw.sarb_observations
    GROUP BY 1, 2
    HAVING count(*) > 1
) revised
GROUP BY series_code
ORDER BY 1
"""


def iso_date(text):
    """Validate yyyy-MM-dd and return it unchanged as a string."""
    return date.fromisoformat(text).isoformat()


def build_http_session():
    """Build a GET session with bounded retries for transient API failures."""
    retry = Retry(
        total=4,
        connect=4,
        read=4,
        status=4,
        backoff_factor=1,
        status_forcelist=HTTP_RETRY_STATUS_CODES,
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def fetch_series(code, start, end, session=None):
    url = f"{BASE_URL}/WebIndicators/Shared/GetTimeseriesObservations/{code}/{start}/{end}"
    client = session or requests
    response = client.get(url, timeout=HTTP_TIMEOUT_SECONDS)
    response.raise_for_status()
    try:
        payload = json.loads(response.text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"SARB returned invalid JSON for {code}") from exc
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise ValueError(f"SARB returned an unexpected response shape for {code}")
    if not payload:
        raise ValueError(f"SARB returned no observations for {code}")
    return url, response.text


def plan_window(lookback_days, latest, oldest, end, first_start, backfill_from, reconcile=False):
    """Decide one series' fetch window. Pure: no database, no network.

    latest / oldest: newest / oldest stored Period as datetimes, or None.
    Returns (mode, start, series_end); mode is 'skip', 'backfill',
    'first_load' or 'incremental'.
    """
    if reconcile:
        return "reconcile", first_start, end
    if backfill_from:
        series_end = oldest.date().isoformat() if oldest is not None else end
        if backfill_from >= series_end:
            return "skip", backfill_from, series_end
        return "backfill", backfill_from, series_end
    if latest is None:
        return "first_load", first_start, end
    start = (latest.date() - timedelta(days=lookback_days)).isoformat()
    return "incremental", start, end


def connect():
    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def main(first_start, backfill_from=None, run_id=None, reconcile=False):
    load_id = run_id or uuid.uuid4()
    today = date.today()
    end = today.isoformat()
    log.info(f"load_id: {load_id}")

    lock_conn = connect()
    try:
        # Serialize all loaders, including local, scheduled and manually started runs.
        lock_conn.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_KEY,))
        lock_conn.commit()

        # 1. Decide windows, close the read connection, then fetch from SARB.
        fetched = {}
        read_conn = connect()
        try:
            with read_conn.cursor() as cur:
                for code, lookback_days in SERIES.items():
                    cur.execute(LATEST_SQL, (code,))
                    latest = cur.fetchone()[0]
                    oldest = None
                    if backfill_from:
                        cur.execute(OLDEST_SQL, (code,))
                        oldest = cur.fetchone()[0]
                    mode, start, series_end = plan_window(
                        lookback_days, latest, oldest, end, first_start, backfill_from, reconcile
                    )
                    if mode == "skip":
                        log.info(f"{code}: backfill start {start} is not before {series_end}, nothing to fetch")
                        continue
                    if mode == "backfill":
                        log.info(f"{code}: backfill, fetching {start} to {series_end}")
                    elif mode == "reconcile":
                        log.info(f"{code}: reconciliation, fetching {start} to {series_end}")
                    elif mode == "first_load":
                        log.info(f"{code}: no data yet, first load from {start}")
                    else:
                        log.info(f"{code}: newest stored {latest.date()}, fetching {start} to {end}")
                    fetched[code] = (start, series_end)
        finally:
            read_conn.rollback()
            read_conn.close()

        with build_http_session() as http:
            fetched = {
                code: fetch_series(code, start, series_end, http)
                for code, (start, series_end) in fetched.items()
            }

        # 1b. Keep every response as an object before touching Postgres. If S3 fails,
        # nothing has been written to Postgres; if Postgres fails later, the object
        # is harmless because its key contains this run's load_id.
        s3 = make_client()
        bucket = os.environ["S3_BUCKET"]
        if ensure_bucket(s3, bucket, os.getenv("S3_REGION") or DEFAULT_REGION):
            log.info(f"created bucket {bucket}")
        for code, (url, body) in fetched.items():
            key = build_object_key(code, today, load_id)
            upload_response(s3, bucket, key, body)
            log.info(f"{code}: stored response as s3://{bucket}/{key}")

        fetched_observations = sum(len(json.loads(body)) for _, body in fetched.values())

        # 2. Write everything in one transaction on a short-lived connection.
        write_conn = connect()
        try:
            inserted_rows = 0
            with write_conn.transaction():
                with write_conn.cursor() as cur:
                    for code, (url, body) in fetched.items():
                        cur.execute(
                            INSERT_SQL,
                            {"code": code, "url": url, "load_id": load_id, "body": body},
                        )
                        inserted_rows += cur.rowcount
                        log.info(f"{code}: inserted {cur.rowcount} new rows")

            # 3. Report distinct periods stored in more than one version.
            with write_conn.cursor() as cur:
                cur.execute(REVISIONS_SQL)
                revised = cur.fetchall()
            revised_periods = sum(count for _, count in revised)
            log.info("periods with more than one stored version: %s", dict(revised) or "none")
            log.info(
                "load_metrics: fetched_observations=%d inserted_rows=%d revised_periods=%d",
                fetched_observations,
                inserted_rows,
                revised_periods,
            )
            return {
                "run_id": load_id,
                "fetched_observations": fetched_observations,
                "inserted_rows": inserted_rows,
                "revised_periods": revised_periods,
            }
        finally:
            write_conn.close()
    finally:
        try:
            lock_conn.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_KEY,))
            lock_conn.commit()
        finally:
            lock_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load SARB history into the raw layer.")
    parser.add_argument("first_start", nargs="?", default=DEFAULT_FIRST_START, type=iso_date)
    parser.add_argument("--backfill-from", type=iso_date, default=None)
    parser.add_argument("--run-id", type=uuid.UUID, default=None)
    parser.add_argument("--reconcile", action="store_true")
    logging.basicConfig(
        stream=sys.stdout,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parser.parse_args()
    try:
        main(args.first_start, args.backfill_from, args.run_id, args.reconcile)
    except Exception:
        log.exception("Load failed")
        sys.exit(1)
