"""Explore the SARB Web API: save raw responses and print their structure."""

import json
from datetime import date, timedelta
from pathlib import Path

import requests

BASE_URL = "https://custom.resbank.co.za/SarbWebApi"
RAW_DIR = Path("data/raw")

ENDPOINTS = {
    "home_page_rates": "WebIndicators/HomePageRates",
    "current_market_rates": "WebIndicators/CurrentMarketRates",
    "historical_exchange_rates_daily": "WebIndicators/HistoricalExchangeRatesDaily",
}


def describe(obj, indent=0, max_items=3):
    """Print the shape of a JSON value: keys, types, and a few sample values."""
    pad = "  " * indent
    if isinstance(obj, dict):
        print(f"{pad}dict with {len(obj)} keys")
        for key, value in obj.items():
            print(f"{pad}  - {key!r}: {type(value).__name__}")
            if isinstance(value, (dict, list)):
                describe(value, indent + 2, max_items)
            else:
                print(f"{pad}      sample: {value!r}")
    elif isinstance(obj, list):
        print(f"{pad}list with {len(obj)} items")
        for item in obj[:max_items]:
            describe(item, indent + 1, max_items)
    else:
        print(f"{pad}{type(obj).__name__}: {obj!r}")


def fetch_and_save(name, path):
    url = f"{BASE_URL}/{path}"
    print(f"\n{'=' * 70}\n{name}\nGET {url}\n{'=' * 70}")
    response = requests.get(url, timeout=30)
    print(f"status: {response.status_code}")
    print(f"content-type: {response.headers.get('Content-Type')}")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_file = RAW_DIR / f"{name}_{date.today().isoformat()}.json"

    try:
        payload = response.json()
    except ValueError:
        out_file = out_file.with_suffix(".txt")
        out_file.write_text(response.text)
        print("response was not JSON; first 500 chars:")
        print(response.text[:500])
        print(f"saved to {out_file}")
        return

    out_file.write_text(json.dumps(payload, indent=2))
    print(f"saved to {out_file}\n")
    describe(payload)


if __name__ == "__main__":
    for name, path in ENDPOINTS.items():
        try:
            fetch_and_save(name, path)
        except requests.RequestException as exc:
            print(f"\n{name} failed: {exc}")
            