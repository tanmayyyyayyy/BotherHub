import os
import time

import httpx

from .scrapingdog import ProviderError


YAHOO_ENDPOINT = "https://serpapi.com/search"


def yahoo_params(query, country):
    return {"engine": "yahoo", "p": query, "vc": "uk" if country == "gb" else country}


def search_yahoo(params):
    key = os.getenv("SERPAPI_API_KEY", "").strip() or os.getenv("SERPAPI_KEY", "").strip()
    if not key:
        raise ProviderError("Yahoo Search needs a SerpApi key on the server")

    started = time.monotonic()
    try:
        response = httpx.get(YAHOO_ENDPOINT, params={**params, "api_key": key}, timeout=15)
    except httpx.HTTPError as exc:
        raise ProviderError(f"Yahoo Search request failed: {type(exc).__name__}") from None
    latency = round((time.monotonic() - started) * 1000)
    if response.status_code != 200:
        raise ProviderError(f"SerpApi returned HTTP {response.status_code}", response.status_code)
    try:
        data = response.json()
    except ValueError:
        raise ProviderError("SerpApi returned invalid JSON", response.status_code) from None
    if not isinstance(data, dict) or data.get("error") or (data.get("search_metadata") or {}).get("status") == "Error":
        raise ProviderError("SerpApi could not complete the Yahoo search", response.status_code)
    results = data.get("organic_results", [])
    if not isinstance(results, list):
        raise ProviderError("Unexpected Yahoo results format", response.status_code)
    return YAHOO_ENDPOINT, params, None, latency, response.status_code, [row for row in results if isinstance(row, dict)]
