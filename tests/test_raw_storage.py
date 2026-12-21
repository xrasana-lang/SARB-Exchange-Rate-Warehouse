from datetime import date
from uuid import UUID

import pytest

from raw_storage import build_object_key

LOAD_ID = UUID("3f1c2a9e-5b7d-4c1a-8e2f-0a9b8c7d6e5f")


def test_key_has_expected_layout():
    key = build_object_key("EXCX135D", date(2026, 12, 21), LOAD_ID)
    assert key == "raw/sarb/EXCX135D/2026/12/21/3f1c2a9e-5b7d-4c1a-8e2f-0a9b8c7d6e5f.json"


def test_month_and_day_are_zero_padded():
    key = build_object_key("CPI1000F", date(2026, 1, 5), LOAD_ID)
    assert "/2026/01/05/" in key


def test_uuid_and_text_load_id_give_same_key():
    as_uuid = build_object_key("EXCX135D", date(2026, 12, 21), LOAD_ID)
    as_text = build_object_key("EXCX135D", date(2026, 12, 21), str(LOAD_ID))
    assert as_uuid == as_text


def test_different_load_ids_give_different_keys():
    other = UUID("00000000-0000-4000-8000-000000000000")
    first = build_object_key("EXCX135D", date(2026, 12, 21), LOAD_ID)
    second = build_object_key("EXCX135D", date(2026, 12, 21), other)
    assert first != second


def test_different_series_give_different_keys():
    first = build_object_key("EXCX135D", date(2026, 12, 21), LOAD_ID)
    second = build_object_key("MMRD000A", date(2026, 12, 21), LOAD_ID)
    assert first != second


@pytest.mark.parametrize("bad_code", ["", "EX/CX", "../x", "EXCX 135"])
def test_bad_series_code_is_rejected(bad_code):
    with pytest.raises(ValueError):
        build_object_key(bad_code, date(2026, 12, 21), LOAD_ID)
