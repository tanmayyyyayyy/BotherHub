import os
import re
import time
from urllib.parse import urlencode

import httpx


BASE = "https://api.scrapingdog.com"
TIMEOUT = float(os.getenv("SCRAPINGDOG_TIMEOUT_SECONDS", "40"))

# Estimates from Scrapingdog's endpoint documentation. Actual billing must be
# reconciled against the account API; the product never presents these as actual.
PROVIDERS = {
    "google_search": {"endpoint": "/google", "credits": 5, "label": "Google Search"},
    "google_news": {"endpoint": "/google_news/v2", "credits": 5, "label": "Google News v2"},
    "google_trends": {"endpoint": "/google_trends", "credits": 5, "label": "Google Trends"},
    "google_shopping": {"endpoint": "/google_shopping", "credits": 10, "label": "Google Shopping"},
    "google_jobs": {"endpoint": "/google_jobs", "credits": 5, "label": "Google Jobs"},
    "amazon_product": {"endpoint": "/amazon/product", "credits": 1, "label": "Amazon Product"},
}


class ProviderError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def _params(adapter, query, country, language, watch):
    if adapter not in PROVIDERS:
        raise ProviderError("Unsupported adapter")
    params = {"query": query, "country": country, "language": language}
    if adapter == "google_trends":
        params = {"query": query, "data_type": "TIMESERIES", "geo": country.upper(), "language": language, "date": "today 3-m"}
    elif adapter == "google_shopping":
        params["domain"] = {"in": "google.co.in", "gb": "google.co.uk", "us": "google.com"}.get(country, f"google.{country}")
    elif adapter == "google_jobs":
        params = {"query": query, "country": country, "language": f"{language}_{country}"}
    elif adapter == "amazon_product":
        anchor = (watch or {}).get("anchor", "").upper()
        match = re.search(r"(?:/DP/|/GP/PRODUCT/)?([A-Z0-9]{10})(?:[/?]|$)", anchor)
        if not match:
            raise ProviderError("Amazon Product requires a valid 10-character ASIN or product URL")
        params = {"asin": match.group(1), "domain": {"us": "com", "gb": "co.uk"}.get(country, country), "country": country}
    return params


def request_params(adapter, query, country, language, watch=None):
    return _params(adapter, query, country, language, watch)


def _trends_results(data, query, country):
    timeline = data.get("interest_over_time", {}).get("timeline_data", [])
    series = []
    for point in timeline if isinstance(timeline, list) else []:
        if not isinstance(point, dict):
            continue
        values = point.get("values") or []
        value = next((v for v in values if isinstance(v, dict) and (not v.get("query") or str(v["query"]).casefold() == query.casefold())), None)
        if not value and values and isinstance(values[0], dict):
            value = values[0]
        raw = (value or {}).get("value", (value or {}).get("extracted_value"))
        try:
            numeric = float(str(raw).replace(",", ""))
        except (ValueError, TypeError):
            continue
        series.append({"date": str(point.get("date") or point.get("timestamp") or ""), "value": numeric})
    if not series:
        return []
    country_code = country.upper()
    url = "https://trends.google.com/trends/explore?" + urlencode({"geo": country_code, "q": query})
    current = series[-1]["value"]
    previous = series[-2]["value"] if len(series) > 1 else None
    change = round(current - previous, 1) if previous is not None else None
    label = f"Google Trends relative interest: {current:g}/100"
    if change is not None:
        label += f" ({change:+g} index points from prior interval)"
    return [{"title": f"Search interest: {query}", "link": url, "snippet": label,
             "trend_series": series[-16:], "metric_value": current, "metric_change": change,
             "metric_label": "Google Trends relative index (0–100)"}]


def _extract(adapter, data, query, country):
    if adapter == "google_search":
        return data.get("organic_results", [])
    if adapter == "google_news":
        return data.get("news_results", [])
    if adapter == "google_shopping":
        return data.get("shopping_results", [])
    if adapter == "google_jobs":
        jobs = data.get("jobs_results", [])
        if isinstance(jobs, list):
            for job in jobs:
                if not isinstance(job, dict):
                    continue
                links = job.get("apply_links") or []
                job["link"] = (links[0].get("link") if links and isinstance(links[0], dict) else None) or job.get("share_link") or (
                    "https://www.google.com/search?" + urlencode({"ibp": "htl;jobs", "q": " ".join(filter(None, [job.get("title"), job.get("company_name"), query]))})
                )
        return jobs
    if adapter == "google_trends":
        return _trends_results(data, query, country)
    return [data] if data.get("title") or data.get("main_title") else []


def search(adapter, query, country="in", language="en", watch=None):
    api_key = os.getenv("SCRAPINGDOG_API_KEY", "").strip()
    if not api_key:
        raise ProviderError("SCRAPINGDOG_API_KEY is not configured")
    params = _params(adapter, query, country, language, watch)
    safe_params = dict(params)
    endpoint = PROVIDERS[adapter]["endpoint"]
    started = time.monotonic()
    try:
        response = httpx.get(BASE + endpoint, params={**params, "api_key": api_key}, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        raise ProviderError(f"Provider request failed: {type(exc).__name__}") from exc
    latency = round((time.monotonic() - started) * 1000)
    if response.status_code != 200:
        raise ProviderError(f"Scrapingdog returned HTTP {response.status_code}", response.status_code)
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderError("Scrapingdog returned invalid JSON", response.status_code) from exc
    if isinstance(data, list):
        data = {"organic_results": data} if adapter == "google_search" else {"news_results": data}
    if not isinstance(data, dict):
        raise ProviderError("Unexpected response shape", response.status_code)
    results = _extract(adapter, data, query, country)
    if not isinstance(results, list):
        results = []
    return endpoint, safe_params, PROVIDERS[adapter]["credits"], latency, response.status_code, results
