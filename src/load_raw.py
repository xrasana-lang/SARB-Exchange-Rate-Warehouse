"""Load SARB time series history into raw.sarb_observations.

Append-only and idempotent: identical records already stored are skipped.
Usage: uv run --env-file .env python src/load_raw.py START END
       e.g. ... src/load_raw.py 2026-11-01 2026-12-16
"""

import os
import sys
import uuid

import psycopg
import requests

from explore_sarb import BASE_URL

SERIES = ["EXCX135D", "MMRD000A", "CPI1000F"]

INSERT_SQL = """
INSERT INTO raw.sarb_observations (series_code, payload, source_url, load_id)
SELECT %(code)s, rec, %(url)s, %(load_id)s
FROM jsonb_array_elements(%(body)s::jsonb) AS rec
ON CONFLICT ON CONSTRAINT uq_sarb_observations_series_hash DO NOTHING
"""


def fetch_series(code, start, end):
    url = f"{BASE_URL}/WebIndicators/Shared/GetTimeseriesObservations/{code}/{start}/{end}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return url, response.text


def main(start, end):
    load_id = uuid.uuid4()
    print(f"load_id: {load_id}")

    # Fetch everything first, so a failed request leaves the database untouched.
    fetched = {code: fetch_series(code, start, end) for code in SERIES}

    conn = psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )
    with conn:  # one transaction: commits on success, rolls back on error
        with conn.cursor() as cur:
            for code, (url, body) in fetched.items():
                cur.execute(
                    INSERT_SQL,
                    {"code": code, "url": url, "load_id": load_id, "body": body},
                )
                print(f"{code}: inserted {cur.rowcount} new rows")
    conn.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: load_raw.py START END   (dates as yyyy-MM-dd)")
    main(sys.argv[1], sys.argv[2])