"""Unit tests for the SARB raw loader. No database and no network."""

from datetime import datetime

import pytest

import requests

import load_raw
from load_raw import iso_date, plan_window


def test_iso_date_returns_valid_date_unchanged():
    assert iso_date("2020-01-31") == "2020-01-31"


def test_iso_date_normalises_compact_form():
    assert iso_date("20200131") == "2020-01-31"


@pytest.mark.parametrize(
    "bad",
    ["2020-13-01", "2020-02-30", "not-a-date", ""],
)
def test_iso_date_rejects_invalid_dates(bad):
    with pytest.raises(ValueError):
        iso_date(bad)


class FakeResponse:
    """Stands in for requests.Response: a body and an optional HTTP error."""

    def __init__(self, text="[]", error=None):
        self.text = text
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error


def test_fetch_series_builds_url_and_returns_body(monkeypatch):
    calls = []

    def fake_get(url, timeout):
        calls.append((url, timeout))
        return FakeResponse(text='[{"Value": "5.4000"}]')

    monkeypatch.setattr(load_raw.requests, "get", fake_get)

    url, body = load_raw.fetch_series("EXCX135D", "2026-12-01", "2026-12-17")

    expected = (
        f"{load_raw.BASE_URL}/WebIndicators/Shared/GetTimeseriesObservations/"
        "EXCX135D/2026-12-01/2026-12-17"
    )
    assert url == expected
    assert calls == [(expected, 30)]
    assert body == '[{"Value": "5.4000"}]'


def test_fetch_series_raises_on_http_error(monkeypatch):
    error = requests.HTTPError("500 Server Error")
    monkeypatch.setattr(
        load_raw.requests, "get", lambda url, timeout: FakeResponse(error=error)
    )

    with pytest.raises(requests.HTTPError):
        load_raw.fetch_series("EXCX135D", "2026-12-01", "2026-12-17")


def test_http_session_retries_transient_statuses():
    session = load_raw.build_http_session()
    retries = session.adapters["https://"].max_retries
    assert retries.total == 4
    assert retries.status_forcelist == (429, 500, 502, 503, 504)
    assert "GET" in retries.allowed_methods
    session.close()


@pytest.mark.parametrize("body", ["not-json", "{\"Value\": 5.4}", "[5.4]", "{}", "[]"])
def test_fetch_series_rejects_invalid_response_shapes(monkeypatch, body):
    monkeypatch.setattr(
        load_raw.requests,
        "get",
        lambda url, timeout: FakeResponse(text=body),
    )

    with pytest.raises(ValueError, match="SARB returned"):
        load_raw.fetch_series("EXCX135D", "2026-12-01", "2026-12-17")


END = "2026-12-19"


def test_plan_window_incremental_daily_uses_lookback():
    result = plan_window(14, datetime(2026, 12, 17), None, END, "2020-01-01", None)
    assert result == ("incremental", "2026-12-03", END)


def test_plan_window_incremental_cpi_uses_longer_lookback():
    result = plan_window(100, datetime(2026, 11, 30), None, END, "2020-01-01", None)
    assert result == ("incremental", "2026-08-22", END)


def test_plan_window_first_load_when_nothing_stored():
    result = plan_window(14, None, None, END, "2020-01-01", None)
    assert result == ("first_load", "2020-01-01", END)


def test_plan_window_backfill_ends_at_oldest_stored_period():
    result = plan_window(
        14, datetime(2026, 12, 17), datetime(2020, 1, 2), END, "2020-01-01", "2020-01-01"
    )
    assert result == ("backfill", "2020-01-01", "2020-01-02")


def test_plan_window_backfill_skips_when_start_equals_oldest():
    result = plan_window(
        14, datetime(2026, 12, 17), datetime(2020, 1, 2), END, "2020-01-01", "2020-01-02"
    )
    assert result == ("skip", "2020-01-02", "2020-01-02")


def test_plan_window_backfill_skips_when_start_is_after_oldest():
    result = plan_window(
        14, datetime(2026, 12, 17), datetime(2020, 1, 2), END, "2020-01-01", "2021-06-01"
    )
    assert result == ("skip", "2021-06-01", "2020-01-02")


def test_plan_window_backfill_with_nothing_stored_runs_to_today():
    result = plan_window(14, None, None, END, "2020-01-01", "2020-01-01")
    assert result == ("backfill", "2020-01-01", END)


def test_plan_window_reconcile_fetches_the_full_configured_history():
    result = plan_window(
        14, datetime(2026, 12, 17), datetime(2020, 1, 2), END, "2020-01-01", None, True
    )
    assert result == ("reconcile", "2020-01-01", END)
