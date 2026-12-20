"""Unit tests for load_command in sarb_flow (no Prefect run, no database)."""

import sys

import pytest

from sarb_flow import load_command

PLAIN_COMMAND = [sys.executable, "src/load_raw.py"]


@pytest.mark.parametrize("backfill_from", [None, ""])
def test_no_backfill_gives_the_plain_loader_command(backfill_from):
    assert load_command(backfill_from) == PLAIN_COMMAND


def test_a_valid_date_is_passed_to_the_loader():
    assert load_command("2020-01-01") == PLAIN_COMMAND + [
        "--backfill-from",
        "2020-01-01",
    ]


@pytest.mark.parametrize("bad_date", ["2020-13-45", "2020-02-30", "not-a-date"])
def test_an_impossible_date_is_rejected(bad_date):
    with pytest.raises(ValueError):
        load_command(bad_date)


@pytest.mark.parametrize("other_form", ["20200101", "2020-W01-1"])
def test_other_iso_forms_are_rejected(other_form):
    with pytest.raises(ValueError, match="must look like"):
        load_command(other_form)
