import os
import re
import time
import httpx


BASE = "https://api.scrapingdog.com"
API_KEY = os.getenv("SCRAPINGDOG_API_KEY", "").strip()
TIMEOUT = float(os.getenv("SCRAPINGDOG_TIMEOUT_SECONDS", "60"))


class ProviderError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def search(adapter, query, country="in", language="en", watch=None):
    if not API_KEY:
        raise ProviderError("SCRAPINGDOG_API_KEY is not configured")
    if adapter == "google_search":
        endpoint = "/google"
        params = {"query": query, "country": country, "language": language}
        credits = 5
    elif adapter == "google_news":
        endpoint = "/google_news/v2"
        params = {"query": query, "country": country, "language": language}
        credits = 5
    elif adapter == "amazon_product":
        match = re.search(r"(?:/DP/|/GP/PRODUCT/)?([A-Z0-9]{10})(?:[/?]|$)", (watch or {}).get("anchor", "").upper())
        if not match:
            raise ProviderError("Amazon Product requires a valid 10-character ASIN or product URL")
        asin = match.group(1)
        endpoint = "/amazon/product"
        amazon_domain = {"us": "com", "gb": "co.uk"}.get(country, country)
        params = {"asin": asin, "domain": amazon_domain, "country": country}
        # Public docs conflict on India request cost (1 vs 5 credits); reserve the higher documented amount.
        credits = 1 if country == "us" else 5
    else:
        raise ProviderError("Unsupported adapter")
    safe = dict(params)
    start = time.monotonic()
    try:
        response = httpx.get(BASE + endpoint, params={**params, "api_key": API_KEY}, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise ProviderError(f"Provider request failed: {type(exc).__name__}") from exc
    latency = round((time.monotonic() - start) * 1000)
    if response.status_code != 200:
        raise ProviderError(f"Scrapingdog returned HTTP {response.status_code}", response.status_code)
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderError("Scrapingdog returned invalid JSON", response.status_code) from exc
    if not isinstance(data, dict):
        raise ProviderError("Unexpected response shape", response.status_code)
    if adapter == "google_search":
        results = data.get("organic_results", [])
    elif adapter == "google_news":
        results = data.get("news_results", [])
    else:
        results = [data] if data.get("title") or data.get("main_title") else []
    if not isinstance(results, list):
        results = []
    return endpoint, safe, credits, latency, response.status_code, results
