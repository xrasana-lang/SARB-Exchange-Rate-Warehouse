"""Unit tests for the SARB raw loader. No database and no network."""

import pytest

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
