"""Test the SARB GetTimeseriesObservations endpoint on our three series."""

import json
from datetime import date
from pathlib import Path

import requests

from explore_sarb import BASE_URL, RAW_DIR, describe

SERIES = {
    "usd_zar": ("EXCX135D", "2026-11-01", "2026-12-16"),
    "prime_rate": ("MMRD000A", "2026-11-01", "2026-12-16"),
    "cpi": ("CPI1000F", "2025-12-01", "2026-12-16"),
}


def fetch_history(label, code, start, end):
    url = f"{BASE_URL}/WebIndicators/Shared/GetTimeseriesObservations/{code}/{start}/{end}"
    print(f"\n{'=' * 70}\n{label} ({code})\nGET {url}\n{'=' * 70}")
    response = requests.get(url, timeout=30)
    print(f"status: {response.status_code}")
    print(f"content-type: {response.headers.get('Content-Type')}")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_file = RAW_DIR / f"history_{label}_{date.today().isoformat()}.json"

    try:
        payload = response.json()
    except ValueError:
        print("response was not JSON; first 500 chars:")
        print(response.text[:500])
        return

    out_file.write_text(json.dumps(payload, indent=2))
    print(f"saved to {out_file}\n")
    describe(payload, max_items=2)

    if isinstance(payload, list) and payload:
        print(f"\nfirst record: {payload[0]}")
        print(f"last record:  {payload[-1]}")


if __name__ == "__main__":
    for label, (code, start, end) in SERIES.items():
        try:
            fetch_history(label, code, start, end)
        except requests.RequestException as exc:
            print(f"\n{label} failed: {exc}")