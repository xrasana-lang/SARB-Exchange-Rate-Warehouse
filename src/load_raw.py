"""Incrementally load SARB time series history into raw.sarb_observations.

For each series: find the newest stored Period, re-fetch from a lookback
before it (to catch revised values), and insert. Append-only and idempotent.

Usage: uv run --env-file .env python src/load_raw.py [FIRST_LOAD_START]
       FIRST_LOAD_START (yyyy-MM-dd) only matters for a series with no rows yet.
"""

import os
import sys
import uuid
from datetime import date, timedelta

import psycopg
import requests

from explore_sarb import BASE_URL

DEFAULT_FIRST_START = "2020-01-01"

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

INSERT_SQL = """
INSERT INTO raw.sarb_observations (series_code, payload, source_url, load_id)
SELECT %(code)s, rec, %(url)s, %(load_id)s
FROM jsonb_array_elements(%(body)s::jsonb) AS rec
ON CONFLICT ON CONSTRAINT uq_sarb_observations_series_hash DO NOTHING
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


def fetch_series(code, start, end):
    url = f"{BASE_URL}/WebIndicators/Shared/GetTimeseriesObservations/{code}/{start}/{end}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return url, response.text


def main(first_start):
    load_id = uuid.uuid4()
    end = date.today().isoformat()
    print(f"load_id: {load_id}")

    conn = psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )

    # 1. Decide each series' window and fetch everything before writing anything.
    fetched = {}
    with conn.cursor() as cur:
        for code, lookback_days in SERIES.items():
            cur.execute(LATEST_SQL, (code,))
            latest = cur.fetchone()[0]
            if latest is None:
                start = first_start
                print(f"{code}: no data yet, first load from {start}")
            else:
                start = (latest.date() - timedelta(days=lookback_days)).isoformat()
                print(f"{code}: newest stored {latest.date()}, fetching {start} to {end}")
            fetched[code] = fetch_series(code, start, end)
    conn.rollback()  # the reads above opened a transaction; end it cleanly

    # 2. Write everything in one transaction.
    with conn.transaction():
        with conn.cursor() as cur:
            for code, (url, body) in fetched.items():
                cur.execute(
                    INSERT_SQL,
                    {"code": code, "url": url, "load_id": load_id, "body": body},
                )
                print(f"{code}: inserted {cur.rowcount} new rows")

    # 3. Report any period stored in more than one version (a revision).
    with conn.cursor() as cur:
        cur.execute(REVISIONS_SQL)
        revised = cur.fetchall()
    print("periods with more than one stored version:", dict(revised) or "none")
    conn.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FIRST_START)
