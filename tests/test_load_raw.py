"""Unit tests for the SARB raw loader. No database and no network."""

import pytest

import requests

import load_raw
from load_raw import iso_date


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
