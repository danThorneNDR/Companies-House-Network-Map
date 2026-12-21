"""Shared Companies House REST connection settings."""

import os
from pathlib import Path
import time

import requests

API_BASE_URL = "https://api.company-information.service.gov.uk"


def load_api_key():
    key = os.environ.get("COMPANIES_HOUSE_API_KEY")
    env = Path(__file__).with_name(".env")
    if not key and env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "COMPANIES_HOUSE_API_KEY":
                key = value
                break
    key = (key or "").strip().strip('"').strip("'")
    if not key or key == "your_api_key_here":
        raise SystemExit("Set COMPANIES_HOUSE_API_KEY in Actions secrets or your local .env file.")
    return key


def request(endpoint, api_key, params=None):
    response = requests.get(
        API_BASE_URL + endpoint, auth=(api_key, ""), params=params, timeout=30
    )
    time.sleep(0.5)  # Registry limit: 600 requests per five minutes.
    return response
