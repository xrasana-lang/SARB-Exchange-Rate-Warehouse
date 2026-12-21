"""Integration tests: need a real Postgres.

Run with: uv run --env-file .env pytest -v
Every test runs in a transaction that is rolled back, so nothing is stored.
"""

import json
import os
import uuid

import psycopg
import pytest

from load_raw import INSERT_SQL

pytestmark = pytest.mark.integration

CODE = "TEST000X"
URL = "http://test.invalid/fake"


@pytest.fixture
def conn():
    if "POSTGRES_DB" not in os.environ:
        if os.environ.get("REQUIRE_DB"):
            pytest.fail("REQUIRE_DB is set but there are no database settings")
        pytest.skip("no database settings in the environment")
    connection = psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )
    yield connection
    connection.rollback()  # never commit: the test data disappears
    connection.close()


def record(period, value):
    return {
        "Period": period,
        "Timeseries": CODE,
        "Description": "test series",
        "Value": value,
        "FormatNumber": "",
        "FormatDate": "",
    }


def insert(conn, records):
    """Run the loader's real INSERT_SQL and return how many rows it added."""
    with conn.cursor() as cur:
        cur.execute(
            INSERT_SQL,
            {"code": CODE, "url": URL, "load_id": uuid.uuid4(), "body": json.dumps(records)},
        )
        return cur.rowcount


def stored(conn):
    """Return (rows, distinct periods) stored for the test series."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*), count(DISTINCT payload->>'Period') "
            "FROM raw.sarb_observations WHERE series_code = %s",
            (CODE,),
        )
        return cur.fetchone()


def test_inserting_the_same_payload_twice_stores_it_once(conn):
    records = [record("2026-12-14T00:00:00", 5.4), record("2026-12-15T00:00:00", 5.5)]

    assert insert(conn, records) == 2
    assert insert(conn, records) == 0
    assert stored(conn) == (2, 2)


def test_a_revised_value_is_stored_as_a_new_row(conn):
    assert insert(conn, [record("2026-12-15T00:00:00", 5.4)]) == 1
    assert insert(conn, [record("2026-12-15T00:00:00", 5.5)]) == 1
    assert stored(conn) == (2, 1)  # two versions of one period


def test_a_value_changed_back_is_stored_again(conn):
    assert insert(conn, [record("2026-12-15T00:00:00", 5.4)]) == 1
    assert insert(conn, [record("2026-12-15T00:00:00", 5.5)]) == 1
    assert insert(conn, [record("2026-12-15T00:00:00", 5.4)]) == 1
    assert stored(conn) == (3, 1)  # three versions of one period


def test_a_duplicate_inside_one_response_is_stored_once(conn):
    same = record("2026-12-15T00:00:00", 5.4)

    assert insert(conn, [same, same]) == 1
    assert stored(conn) == (1, 1)


def test_another_series_is_not_treated_as_the_latest_version(conn):
    records = [record("2026-12-15T00:00:00", 5.4)]
    assert insert(conn, records) == 1
    with conn.cursor() as cur:
        other = json.dumps([record("2026-12-15T00:00:00", 9.9)])
        cur.execute(INSERT_SQL, {"code": "TEST001X", "url": URL, "load_id": uuid.uuid4(), "body": other})
        assert cur.rowcount == 1

    assert insert(conn, records) == 0


def test_another_series_is_not_treated_as_the_latest_version(conn):
    records = [record("2026-12-15T00:00:00", 5.4)]
    assert insert(conn, records) == 1
    with conn.cursor() as cur:
        other = json.dumps([record("2026-12-15T00:00:00", 9.9)])
        cur.execute(INSERT_SQL, {"code": "TEST001X", "url": URL, "load_id": uuid.uuid4(), "body": other})
        assert cur.rowcount == 1

    assert insert(conn, records) == 0
