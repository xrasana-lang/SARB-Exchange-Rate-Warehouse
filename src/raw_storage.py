"""Helpers for storing raw API responses as objects in S3-compatible storage.

Key layout: raw/sarb/<series_code>/<yyyy>/<mm>/<dd>/<load_id>.json
The date is the load date; the load_id makes every key unique, so a rerun can
never overwrite an earlier object.
"""

import re
from datetime import date
from uuid import UUID

KEY_PREFIX = "raw/sarb"

# Letters and digits only: a "/" or ".." would silently add folder levels.
SERIES_CODE_PATTERN = re.compile(r"[A-Za-z0-9]+")


def build_object_key(series_code: str, load_date: date, load_id: UUID | str) -> str:
    """Return the object key for one series' response in one load. Pure."""
    if not SERIES_CODE_PATTERN.fullmatch(series_code):
        raise ValueError(f"Invalid series code for an object key: {series_code!r}")
    return f"{KEY_PREFIX}/{series_code}/{load_date:%Y/%m/%d}/{load_id}.json"
