import os
import re
import threading
import time
from urllib.parse import urlencode, urlparse

import httpx


BASE = "https://api.scrapingdog.com"
TIMEOUT = float(os.getenv("SCRAPINGDOG_TIMEOUT_SECONDS", "40"))
CACHE_TTL_SECONDS = float(os.getenv("SCRAPINGDOG_CACHE_TTL_SECONDS", "180"))

# Estimates from Scrapingdog's endpoint documentation. Actual billing must be
# reconciled against the account API; the product never presents these as actual.
PROVIDERS = {
    "google_search": {"endpoint": "/google", "credits": 5, "label": "Google Search"},
    "google_ai_mode": {"endpoint": "/google/ai_mode", "credits": 10, "label": "Google AI Mode"},
    "google_news": {"endpoint": "/google_news/v2", "credits": 5, "label": "Google News v2"},
    "google_trends": {"endpoint": "/google_trends", "credits": 5, "label": "Google Trends"},
    "google_trends_autocomplete": {"endpoint": "/google_trends/autocomplete", "credits": 1, "label": "Google Trends Topics"},
    "google_shopping": {"endpoint": "/google_shopping", "credits": 10, "label": "Google Shopping"},
    "google_jobs": {"endpoint": "/google_jobs", "credits": 5, "label": "Google Jobs"},
    "google_ads_transparency": {"endpoint": "/google/ads_transparency", "credits": 5, "label": "Google Ads Transparency"},
    "google_finance": {"endpoint": "/google_finance", "credits": 5, "label": "Google Finance"},
    "google_patents": {"endpoint": "/google_patents", "credits": 5, "label": "Google Patents"},
    "google_play": {"endpoint": "/google_play", "credits": 5, "label": "Google Play Store"},
    "amazon_search": {"endpoint": "/amazon/search", "credits": 1, "label": "Amazon Search"},
    "amazon_product": {"endpoint": "/amazon/product", "credits": 1, "label": "Amazon Product"},
    "amazon_offers": {"endpoint": "/amazon/offers", "credits": 1, "label": "Amazon Offers"},
    "google_maps": {"endpoint": "/google_maps", "credits": 5, "label": "Google Maps"},
    "linkedin_company": {"endpoint": "/profile", "credits": 5, "label": "LinkedIn Company"},
    "linkedin_jobs": {"endpoint": "/linkedinjobs", "credits": 5, "label": "LinkedIn Jobs"},
    "x_profile": {"endpoint": "/x/profile", "credits": 5, "label": "X Profile"},
    "youtube_search": {"endpoint": "/youtube/search", "credits": 5, "label": "Social Signals (YouTube)"},
    "youtube_channel": {"endpoint": "/youtube/channel", "credits": 5, "label": "YouTube Channel"},
    "youtube_video": {"endpoint": "/youtube/video", "credits": 5, "label": "YouTube Video"},
    "youtube_comments": {"endpoint": "/youtube/comments", "credits": 5, "label": "YouTube Comments"},
    "instagram_profile": {"endpoint": "/instagram/profile", "credits": 5, "label": "Instagram Profile"},
    "bing_search": {"endpoint": "/bing/search", "credits": 5, "label": "Bing Search"},
    "duckduckgo_search": {"endpoint": "/duckduckgo/search", "credits": 5, "label": "DuckDuckGo Search"},
    "yahoo_search": {"endpoint": "/yahoo/search", "credits": 5, "label": "Yahoo Search"},
}

CAPABILITY_REGISTRY = {
    "web": {"signal": "news_and_web", "providers": ["google_search", "google_news"], "fallback": ["yahoo_search", "bing_search"]},
    "ai_search": {"signal": "ai_vs_serp", "providers": ["google_search", "google_ai_mode", "google_news"], "fallback": ["yahoo_search"]},
    "comparison": {"signal": "entity_comparison", "providers": ["google_search", "google_news"], "fallback": ["yahoo_search"]},
    "business": {"signal": "business_and_hiring", "providers": ["google_search", "google_news", "google_jobs"], "fallback": ["google_news", "yahoo_search"]},
    "company_intel": {"signal": "company_360", "providers": ["linkedin_company", "linkedin_jobs", "google_ads_transparency", "google_patents", "google_finance"], "fallback": ["yahoo_search"]},
    "seo": {"signal": "serp_competitors", "providers": ["google_search"], "fallback": ["yahoo_search"]},
    "trends": {"signal": "trend_movement", "providers": ["google_trends", "google_trends_autocomplete", "google_search"], "fallback": ["google_news"]},
    "keyword_rank": {"signal": "serp_rank_check", "providers": ["google_search"], "fallback": ["yahoo_search"]},
    "products": {"signal": "product_pricing", "providers": ["amazon_search", "amazon_product", "amazon_offers", "google_shopping"], "fallback": ["amazon_search"]},
    "amazon_asin": {"signal": "product_exact", "providers": ["amazon_product", "amazon_offers"], "fallback": ["amazon_search"]},
    "jobs": {"signal": "hiring_signals", "providers": ["google_jobs", "linkedin_jobs", "google_search"], "fallback": ["google_jobs"]},
    "local": {"signal": "local_places", "providers": ["google_maps"], "fallback": ["yahoo_search"]},
    "keywords": {"signal": "keyword_serp", "providers": ["google_search", "bing_search", "yahoo_search"], "fallback": ["yahoo_search"]},
    "convergence": {"signal": "multi_signal_convergence", "providers": ["google_search", "google_ai_mode", "google_news", "google_ads_transparency", "linkedin_company", "linkedin_jobs", "google_patents", "google_finance", "x_profile", "youtube_search", "google_play"], "fallback": ["google_search"]},
    "influencer_eval": {"signal": "creator_performance", "providers": ["youtube_channel", "youtube_search", "instagram_profile"], "fallback": ["google_search"]},
}

_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple, tuple[float, tuple]] = {}


def clear_cache():
    with _CACHE_LOCK:
        _CACHE.clear()


class ProviderError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def _amazon_domain(norm_country):
    return {"us": "com", "gb": "co.uk"}.get(norm_country, norm_country or "com")


def _slugify(value):
    clean = re.sub(r"[^a-z0-9-]+", "-", (value or "").strip().lower()).strip("-")
    return clean or "company"


def extract_youtube_video_id(value):
    text = str(value or "").strip()
    if not text:
        return None
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", text):
        return text
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/embed/)([A-Za-z0-9_-]{11})", text)
    return m.group(1) if m else None


def _flatten_text_blocks(blocks):
    parts = []
    for blk in blocks if isinstance(blocks, list) else []:
        if not isinstance(blk, dict):
            continue
        snippet = blk.get("snippet") or blk.get("text")
        if snippet:
            parts.append(str(snippet))
        for item in blk.get("list") or []:
            if isinstance(item, dict) and (item.get("snippet") or item.get("title")):
                parts.append(f"{item.get('title', '')} {item.get('snippet', '')}".strip())
    return "\n".join(parts)


def _params(adapter, query, country, language, watch):
    if adapter not in PROVIDERS:
        raise ProviderError("Unsupported adapter")
    norm_country = (country or "us").lower()
    if norm_country == "unknown":
        norm_country = "us"
    norm_lang = (language or "en").lower()
    params = {"query": query, "country": norm_country, "language": norm_lang}
    if adapter == "google_search" and watch and watch.get("page") is not None:
        params["page"] = str(watch["page"])
    elif adapter == "google_ai_mode":
        params = {"query": query, "country": norm_country}
    elif adapter == "google_trends":
        params = {"query": query, "data_type": "TIMESERIES", "geo": norm_country.upper(), "language": norm_lang, "date": "today 3-m"}
    elif adapter == "google_trends_autocomplete":
        params = {"query": query, "language": norm_lang}
    elif adapter == "google_shopping":
        params["domain"] = {"in": "google.co.in", "gb": "google.co.uk", "us": "google.com"}.get(norm_country, f"google.{norm_country}")
    elif adapter == "google_jobs":
        params = {"query": query, "country": norm_country, "language": f"{norm_lang}_{norm_country}"}
    elif adapter == "google_ads_transparency":
        dom = (watch or {}).get("domain") or (query.strip().lower() if "." in query else f"{re.sub(r'[^a-z0-9]', '', query.lower())}.com")
        params = {"domain": dom, "text": (watch or {}).get("text") or query}
    elif adapter == "google_finance":
        ticker = (watch or {}).get("ticker") or query
        params = {"query": ticker}
    elif adapter == "google_patents":
        params = {"query": query}
    elif adapter == "google_play":
        params = {"query": query, "type": "search", "country": norm_country, "language": norm_lang}
    elif adapter == "google_maps":
        params = {"query": query, "type": "search"}
    elif adapter == "amazon_search":
        params = {"query": query, "domain": _amazon_domain(norm_country), "page": "1"}
    elif adapter in ("amazon_product", "amazon_offers"):
        asin = extract_asin((watch or {}).get("anchor"))
        if not asin:
            raise ProviderError(f"{PROVIDERS[adapter]['label']} requires a valid 10-character ASIN or product URL")
        params = {"asin": asin, "domain": _amazon_domain(norm_country)}
        if adapter == "amazon_product":
            params["country"] = norm_country
    elif adapter == "linkedin_company":
        params = {"id": (watch or {}).get("linkedin_id") or _slugify(query), "type": "company"}
    elif adapter == "linkedin_jobs":
        geoids = {"in": "102713980", "us": "103644278", "gb": "101165590", "ca": "101174742", "au": "101452733", "sg": "102454443", "ae": "104305776"}
        params = {"field": query, "geoid": geoids.get(norm_country, "103644278")}
    elif adapter == "x_profile":
        handle = (watch or {}).get("handle") or re.sub(r"[^A-Za-z0-9_]", "", query.strip())
        params = {"url": f"https://x.com/{handle}"}
    elif adapter == "youtube_search":
        params = {"search_query": query}
    elif adapter == "youtube_channel":
        raw_cid = str((watch or {}).get("channel_id") or query).strip()
        if raw_cid.startswith("http"):
            parsed_path = urlparse(raw_cid).path.strip("/").split("/")[-1]
            raw_cid = parsed_path or raw_cid
        if not raw_cid.startswith(("@", "UC")):
            raw_cid = "@" + re.sub(r"[^A-Za-z0-9_.-]", "", raw_cid)
        params = {"channel_id": raw_cid}
    elif adapter in ("youtube_video", "youtube_comments"):
        vid = extract_youtube_video_id((watch or {}).get("video_id") or query)
        if not vid:
            raise ProviderError(f"{PROVIDERS[adapter]['label']} requires a valid YouTube video URL or 11-character ID")
        params = {"v": vid}
    elif adapter == "instagram_profile":
        uname = str((watch or {}).get("username") or query).strip().lstrip("@")
        if uname.startswith("http"):
            uname = urlparse(uname).path.strip("/").split("/")[0]
        uname = re.sub(r"[^A-Za-z0-9_.]", "", uname)
        params = {"username": uname}
    elif adapter == "bing_search":
        # Bing Search: query + optional country/language
        params = {"query": query, "country": norm_country, "language": norm_lang}
    elif adapter == "duckduckgo_search":
        # DuckDuckGo: query + optional region code (kl) e.g. "in-en"
        kl = f"{norm_country}-{norm_lang}" if norm_country != "us" else "us-en"
        params = {"query": query, "kl": kl}
    elif adapter == "yahoo_search":
        params = {"query": query, "country": norm_country, "language": norm_lang}
    return params


def request_params(adapter, query, country, language, watch=None):
    return _params(adapter, query, country, language, watch)


def extract_asin(value):
    """Return an ASIN only for an exact 10-character value or an Amazon product URL."""
    candidate = str(value or "").strip()
    if re.fullmatch(r"B[A-Z0-9]{9}", candidate, re.IGNORECASE) and any(ch.isdigit() for ch in candidate):
        return candidate.upper()
    if re.fullmatch(r"\d{9}[\dX]", candidate, re.IGNORECASE):
        digits = [int(ch) for ch in candidate[:9]]
        checksum = sum((10 - index) * digit for index, digit in enumerate(digits))
        final = 10 if candidate[-1].upper() == "X" else int(candidate[-1])
        if (checksum + final) % 11 == 0:
            return candidate.upper()
    try:
        parsed = urlparse(candidate if "://" in candidate else f"https://{candidate}")
    except ValueError:
        return None
    if not parsed.hostname or not re.search(r"(?:^|\.)amazon\.", parsed.hostname.lower()):
        return None
    match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?:/|$)", parsed.path, re.IGNORECASE)
    return match.group(1).upper() if match else None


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
    country_code = (country or "US").upper()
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


def _resolve_google_redirect(link, displayed_link):
    """Resolve Google /url? redirect links into traceable target URLs via query params or displayed_link."""
    raw = str(link or "").strip()
    if not raw or "google.com/url" not in raw:
        return raw
    try:
        from urllib.parse import parse_qs
        qs = parse_qs(urlparse(raw).query)
        for key in ("url", "q"):
            cand = (qs.get(key) or [None])[0]
            if cand and cand.startswith(("http://", "https://")):
                return cand
    except Exception:
        pass
    disp = str(displayed_link or "").strip()
    if not disp.startswith(("http://", "https://")):
        return raw
    parts = [p.strip() for p in disp.split(" › ") if p.strip()]
    base = parts[0].rstrip("/")
    segs = parts[1:]
    if segs and all(re.fullmatch(r"[a-z0-9._-]+", s) and "..." not in s for s in segs):
        return f"{base}/{'/'.join(segs)}"
    return base


def _extract(adapter, data, query, country):
    if adapter == "google_search":
        results = data.get("organic_results", [])
        ai_ov = data.get("ai_overview") if isinstance(data.get("ai_overview"), dict) else None
        if isinstance(results, list):
            for idx, item in enumerate(results, start=1):
                if not isinstance(item, dict):
                    continue
                if "position" not in item:
                    item["position"] = idx
                item["link"] = _resolve_google_redirect(item.get("link"), item.get("displayed_link"))
            if results and isinstance(results[0], dict) and ai_ov:
                results[0]["_ai_overview"] = ai_ov
        return results
    if adapter == "google_ai_mode":
        answer_text = _flatten_text_blocks(data.get("text_blocks"))
        refs = data.get("references") or []
        web_res = data.get("web_results") or []
        out = [{
            "title": f"Google AI Mode Synthesis: {query}",
            "link": "https://www.google.com/search?" + urlencode({"q": query, "udm": "50"}),
            "snippet": answer_text[:1200] if answer_text else "AI Mode synthesis retrieved.",
            "ai_mode": True,
            "ai_answer_text": answer_text,
            "references": refs,
        }]
        for r in (refs + web_res)[:12]:
            if isinstance(r, dict) and (r.get("link") or r.get("url")):
                out.append({
                    "title": r.get("title") or r.get("source") or r.get("link") or r.get("url"),
                    "link": r.get("link") or r.get("url"),
                    "snippet": r.get("snippet") or r.get("source") or "",
                    "ai_cited": True,
                })
        return out
    if adapter == "google_news":
        return data.get("news_results", [])
    if adapter == "google_shopping":
        return data.get("shopping_results", [])
    if adapter == "google_ads_transparency":
        total = (data.get("search_information") or {}).get("total_results", 0)
        creatives = data.get("ad_creatives") or []
        out = []
        for idx, c in enumerate(creatives[:15]):
            if not isinstance(c, dict):
                continue
            out.append({
                "title": f"{c.get('advertiser') or query} Ad Creative ({c.get('format') or 'ad'})",
                "link": c.get("details_link") or c.get("link") or f"https://adstransparency.google.com/?text={query}",
                "snippet": f"Format: {c.get('format') or 'unknown'} · Creative ID: {c.get('ad_creative_id') or idx} · Total ads observed: {total}",
                "advertiser": c.get("advertiser") or query,
                "ad_format": c.get("format"),
                "ad_creative_id": c.get("ad_creative_id"),
                "total_ads": total,
            })
        if not out:
            out.append({
                "title": f"Google Ads Transparency check for {query}",
                "link": f"https://adstransparency.google.com/?text={query}",
                "snippet": f"Observed total ad creatives matching query: {total}",
                "advertiser": query,
                "total_ads": total,
            })
        return out
    if adapter == "google_finance":
        summary = data.get("summary") or {}
        if not isinstance(summary, dict) or not summary.get("title"):
            return []
        pm = summary.get("price_movement") or {}
        mv = pm.get("movement") or ""
        pct = pm.get("percentage") or pm.get("price_change") or ""
        return [{
            "title": f"{summary.get('title')} ({summary.get('stock') or query})",
            "link": f"https://www.google.com/finance/quote/{summary.get('stock') or query}",
            "snippet": f"Price: {summary.get('price') or 'N/A'} · Exchange: {summary.get('exchange') or ''} · Movement: {mv} {pct}".strip(),
            "price": summary.get("price"),
            "stock": summary.get("stock"),
            "exchange": summary.get("exchange"),
            "price_movement": pm,
            "key_stats": (data.get("knowledge_graph") or {}).get("key_stats") or [],
            "market_news": data.get("market_news") or [],
        }]
    if adapter == "google_patents":
        patents = data.get("organic_results", [])
        out = []
        for p in patents if isinstance(patents, list) else []:
            if not isinstance(p, dict) or not p.get("title"):
                continue
            pid = p.get("patent_id") or ""
            out.append({
                **p,
                "link": p.get("link") or (f"https://patents.google.com/patent/{pid}" if pid else "https://patents.google.com/"),
                "snippet": p.get("snippet") or f"Patent ID: {pid}" + (f" · Assignee: {p.get('assignee')}" if p.get("assignee") else ""),
                "patent_id": pid,
            })
        return out
    if adapter == "google_play":
        apps = data.get("organic_results", [])
        out = []
        hl = data.get("app_highlight")
        if isinstance(hl, dict) and hl.get("title"):
            apps = [hl] + list(apps or [])
        for a in apps if isinstance(apps, list) else []:
            if not isinstance(a, dict) or not a.get("title"):
                continue
            out.append({
                **a,
                "link": a.get("link") or f"https://play.google.com/store/search?q={query}",
                "snippet": a.get("description") or f"Developer: {a.get('author') or a.get('developer') or 'Unknown'} · Rating: {a.get('rating') or 'N/A'}",
                "rating": a.get("rating"),
            })
        return out
    if adapter == "google_maps":
        places = data.get("search_results", [])
        if isinstance(places, list):
            for place in places:
                if not isinstance(place, dict):
                    continue
                if not place.get("link"):
                    place["link"] = place.get("google_maps_url") or (
                        "https://www.google.com/maps/search/?api=1&query=" + urlencode({"q": place.get("title") or query})[2:]
                    )
                if not place.get("snippet"):
                    parts = [place.get("type"), place.get("address"), place.get("open_state")]
                    place["snippet"] = " · ".join(str(p) for p in parts if p)
        return places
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
    if adapter == "google_trends_autocomplete":
        out = []
        for s in data.get("suggestions", []) if isinstance(data.get("suggestions"), list) else []:
            if not isinstance(s, dict) or not s.get("title"):
                continue
            mid = s.get("mid") or ""
            topic_url = s.get("link") or ("https://trends.google.com/trends/explore?" + urlencode({"q": mid or s["title"], "geo": (country or "US").upper()}))
            if mid and "mid" not in topic_url:
                sep = "&" if "?" in topic_url else "?"
                topic_url = f"{topic_url}{sep}mid={mid}"
            out.append({
                "title": s["title"],
                "link": topic_url,
                "snippet": f"Google Trends topic ({s.get('type') or 'Topic'}) · MID: {mid}" if mid else (s.get("type") or "Google Trends topic"),
                "trend_topic": True,
                "mid": mid,
                "topic_type": s.get("type") or "Topic",
            })
        return out
    norm_country = (country or "us").lower()
    domain = _amazon_domain("us" if norm_country == "unknown" else norm_country)
    if adapter == "amazon_search":
        items = data.get("results", [])
        out = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            asin = extract_asin(item.get("asin")) or extract_asin(item.get("url"))
            canonical_url = f"https://www.amazon.{domain}/dp/{asin}" if asin else (item.get("url") or "")
            out.append({
                **item,
                "asin": asin or item.get("asin"),
                "link": canonical_url or item.get("url"),
                "price": item.get("price_string") or item.get("price"),
                "rating": item.get("rating") or item.get("stars"),
                "reviews": item.get("reviews") or item.get("total_reviews"),
                "seller": item.get("seller") or "Amazon",
                "source": "Amazon",
            })
        return out
    if adapter == "amazon_product":
        if not (data.get("title") or data.get("main_title")):
            return []
        asin = extract_asin(data.get("asin")) or extract_asin(data.get("url"))
        link = data.get("url") or (f"https://www.amazon.{domain}/dp/{asin}" if asin else "")
        return [{
            **data,
            "title": data.get("title") or data.get("main_title"),
            "asin": asin or data.get("asin"),
            "link": link,
            "rating": data.get("rating") or data.get("average_rating"),
            "reviews": data.get("reviews") or data.get("total_reviews"),
            "seller": data.get("seller") or data.get("sold_by") or data.get("brand") or "Amazon",
            "availability": data.get("availability_status") or data.get("availability"),
            "source": "Amazon",
        }]
    if adapter == "amazon_offers":
        offers = data.get("offers", [])
        out = []
        for o in offers if isinstance(offers, list) else []:
            if not isinstance(o, dict):
                continue
            seller_obj = o.get("seller") if isinstance(o.get("seller"), dict) else {}
            price_obj = o.get("price") if isinstance(o.get("price"), dict) else {}
            deliv_obj = o.get("delivery") if isinstance(o.get("delivery"), dict) else {}
            seller_name = seller_obj.get("name") or "Amazon Seller"
            price_raw = price_obj.get("raw") or o.get("price")
            out.append({
                "title": f"{data.get('title') or query} — Offer by {seller_name}",
                "link": seller_obj.get("link") or data.get("link") or f"https://www.amazon.{domain}/dp/{data.get('asin') or ''}",
                "snippet": f"Price: {price_raw} · Condition: {(o.get('condition') or {}).get('title', 'New')} · Delivery: {deliv_obj.get('comments') or deliv_obj.get('date') or 'Standard'}",
                "price": price_raw,
                "seller": seller_name,
                "seller_rating": seller_obj.get("rating"),
                "buybox_winner": o.get("buybox_winner", False),
                "delivery": deliv_obj.get("comments") or deliv_obj.get("date"),
                "asin": data.get("asin"),
                "source": "Amazon Offers",
            })
        return out
    if adapter == "linkedin_company":
        rows = data.get("items") or ([data] if isinstance(data, dict) and data.get("company_name") else [])
        out = []
        for co in rows:
            if not isinstance(co, dict) or not co.get("company_name"):
                continue
            out.append({
                **co,
                "title": f"{co.get('company_name')} — LinkedIn Company Profile",
                "link": co.get("company_link") or f"https://www.linkedin.com/company/{co.get('universal_name_id') or _slugify(query)}",
                "snippet": co.get("tagline") or co.get("about") or f"{co.get('industry') or ''} · {co.get('company_size') or ''} · {co.get('followers') or ''}".strip(" ·"),
            })
        return out
    if adapter == "linkedin_jobs":
        rows = data.get("items") or data.get("jobs") or []
        out = []
        for j in rows:
            if not isinstance(j, dict) or not j.get("job_position"):
                continue
            out.append({
                **j,
                "title": j.get("job_position"),
                "company_name": j.get("company_name"),
                "location": j.get("job_location"),
                "date": j.get("job_posting_date"),
                "link": j.get("job_link") or "https://www.linkedin.com/jobs/",
                "snippet": f"{j.get('company_name') or ''} · {j.get('job_location') or ''} · Posted {j.get('job_posting_date') or 'recently'}",
            })
        return out
    if adapter == "x_profile":
        prof = data.get("profile") if isinstance(data.get("profile"), dict) else data
        if not isinstance(prof, dict) or not (prof.get("name") or prof.get("username")):
            return []
        uname = str(prof.get("username") or query).lstrip("@")
        return [{
            "title": f"{prof.get('name') or uname} (@{uname}) on X",
            "link": f"https://x.com/{uname}",
            "snippet": prof.get("description") or "X profile signal observed.",
            "followers_count": prof.get("followers_count") or prof.get("followers"),
            "username": f"@{uname}",
        }]
    if adapter == "youtube_search":
        vids = data.get("video_results", [])
        out = []
        for v in vids if isinstance(vids, list) else []:
            if not isinstance(v, dict) or not v.get("title"):
                continue
            ch = v.get("channel") if isinstance(v.get("channel"), dict) else {}
            out.append({
                "title": v.get("title"),
                "link": v.get("link"),
                "date": v.get("published_date"),
                "snippet": f"Channel: {ch.get('name') or v.get('channel') or 'Creator'} · Views: {v.get('views') or 'N/A'} · Published {v.get('published_date') or 'recently'}",
                "views": v.get("views"),
                "channel": ch.get("name") if isinstance(ch, dict) else v.get("channel"),
                "channel_link": ch.get("link") if isinstance(ch, dict) else None,
                "social_signal": True,
            })
        for ch_res in data.get("channel_results") or []:
            if not isinstance(ch_res, dict) or not ch_res.get("title"):
                continue
            out.append({
                "title": f"{ch_res.get('title')} — YouTube Channel",
                "link": ch_res.get("link") or f"https://www.youtube.com/{ch_res.get('handle') or ''}",
                "snippet": ch_res.get("description") or f"Handle: {ch_res.get('handle') or ''} · Subscribers: {ch_res.get('subscribers') or 'N/A'}",
                "channel_match": True,
                "channel_name": ch_res.get("title"),
                "handle": ch_res.get("handle"),
                "subscribers_raw": ch_res.get("subscribers"),
                "verified": bool(ch_res.get("verified")),
                "thumbnail": ch_res.get("thumbnail"),
            })
        return out
    if adapter == "youtube_channel":
        about = data.get("about") if isinstance(data.get("about"), dict) else {}
        ch = data.get("channel") if isinstance(data.get("channel"), dict) else {}
        subs = about.get("subscribers_extracted")
        title = ch.get("title") or query
        handle = ch.get("handle") or ""
        if not (title or subs):
            return []
        return [{
            "title": f"{title} — YouTube Channel Stats",
            "link": handle if str(handle).startswith("http") else f"https://www.youtube.com/{handle or query}",
            "snippet": about.get("description") or ch.get("description") or f"{about.get('subscribers') or ''} · {about.get('views') or ''}",
            "channel_name": title,
            "channel_id": ch.get("id"),
            "handle": handle,
            "subscribers_exact": subs,
            "subscribers_text": about.get("subscribers") or ch.get("subscribers"),
            "total_views_text": about.get("views"),
            "videos_count_text": about.get("videos") or ch.get("videos"),
            "description": about.get("description") or ch.get("description") or "",
            "social_signal": True,
        }]
    if adapter == "youtube_video":
        vid_info = data.get("video_results") if isinstance(data.get("video_results"), dict) else data
        if not isinstance(vid_info, dict) or not (vid_info.get("title") or vid_info.get("views") is not None or vid_info.get("likes") is not None):
            return []
        vid_id = extract_youtube_video_id(query) or vid_info.get("id") or ""
        return [{
            "title": vid_info.get("title") or query,
            "link": vid_info.get("link") or (f"https://www.youtube.com/watch?v={vid_id}" if vid_id else ""),
            "views": vid_info.get("views") or vid_info.get("view_count"),
            "likes": vid_info.get("likes") or vid_info.get("like_count"),
            "comment_count": vid_info.get("comment_count") or vid_info.get("comments_count"),
            "published_date": vid_info.get("published_date") or vid_info.get("date"),
            "snippet": vid_info.get("description") or "",
            "social_signal": True,
        }]
    if adapter == "youtube_comments":
        raw_comments = data.get("comments") or data.get("comments_results") or (data if isinstance(data, list) else [])
        out = []
        for c in raw_comments[:60] if isinstance(raw_comments, list) else []:
            if not isinstance(c, dict):
                continue
            txt = (c.get("comment") or c.get("text") or c.get("content") or "").strip()
            if not txt:
                continue
            out.append({
                "text": txt,
                "author": c.get("author") or c.get("author_name") or "",
                "likes": c.get("likes") or c.get("votes") or 0,
                "published_time": c.get("published_time") or c.get("date") or "",
            })
        return out
    if adapter == "instagram_profile":
        if not (data.get("username") or data.get("full_name") or data.get("followers_count") is not None):
            return []
        uname = str(data.get("username") or query).lstrip("@")
        media = (data.get("owner_to_timeline_media") or {}).get("media") or []
        captions = [m.get("caption") for m in media[:10] if isinstance(m, dict) and m.get("caption")]
        likes_vals = []
        comments_vals = []
        views_vals = []
        for m in media[:12]:
            if not isinstance(m, dict):
                continue
            for lk in (m.get("likes"), (m.get("preview_likes") or {}).get("count") if isinstance(m.get("preview_likes"), dict) else None):
                if isinstance(lk, (int, float)) and lk >= 0:
                    likes_vals.append(int(lk))
                    break
            cm = m.get("comment")
            if isinstance(cm, dict):
                cm = cm.get("count")
            if isinstance(cm, (int, float)) and cm >= 0:
                comments_vals.append(int(cm))
            vw = m.get("video_view_count")
            if isinstance(vw, (int, float)) and vw > 0:
                views_vals.append(int(vw))
        return [{
            "title": f"{data.get('full_name') or uname} (@{uname}) — Instagram",
            "link": f"https://www.instagram.com/{uname}/",
            "snippet": data.get("bio") or data.get("business_category_name") or "Instagram creator profile observed.",
            "username": f"@{uname}",
            "full_name": data.get("full_name"),
            "followers_count": data.get("followers_count"),
            "following_count": data.get("following_count"),
            "is_verified": bool(data.get("is_verified")),
            "category": data.get("business_category_name") or data.get("category_name"),
            "bio": data.get("bio") or "",
            "recent_captions": captions,
            "media_count": len(media),
            "avg_likes": round(sum(likes_vals) / len(likes_vals)) if likes_vals else None,
            "avg_comments": round(sum(comments_vals) / len(comments_vals)) if comments_vals else None,
            "avg_reel_views": round(sum(views_vals) / len(views_vals)) if views_vals else None,
            "avatar": data.get("profile_pic_url_hd") or data.get("profile_pic_url"),
            "social_signal": True,
        }]
    if adapter == "bing_search":
        # bing_data: [{title, displayed_link, link, snippet}, ...]
        items = data.get("bing_data", [])
        kg = data.get("knowledge_graph") or {}
        out = []
        if kg.get("title"):
            out.append({
                "title": f"{kg.get('title')} — Bing Knowledge",
                "link": kg.get("website") or kg.get("link") or f"https://www.bing.com/search?q={query}",
                "snippet": kg.get("description") or kg.get("subtitle") or "",
                "source_engine": "Bing",
                "knowledge_graph": True,
            })
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            out.append({
                "title": item.get("title"),
                "link": item.get("link") or item.get("displayed_link") or "",
                "snippet": item.get("snippet") or "",
                "displayed_link": item.get("displayed_link"),
                "source_engine": "Bing",
            })
        return out
    if adapter == "duckduckgo_search":
        # organic_results: [{title, link, snippet, ...}, ...]
        items = data.get("organic_results", [])
        out = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            out.append({
                "title": item.get("title"),
                "link": item.get("link") or "",
                "snippet": item.get("snippet") or "",
                "displayed_link": item.get("displayed_link") or item.get("link"),
                "source_engine": "DuckDuckGo",
            })
        return out
    if adapter == "yahoo_search":
        # organic_results: [{title, link, snippet, source, displayed_link, ...}, ...]
        items = data.get("organic_results", [])
        out = []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict) or not item.get("title"):
                continue
            out.append({
                "title": item.get("title"),
                "link": item.get("link") or "",
                "snippet": item.get("snippet") or "",
                "displayed_link": item.get("displayed_link") or item.get("source"),
                "source_engine": "Yahoo",
            })
        return out
    return [data] if data.get("title") or data.get("main_title") else []


def _perform_request(adapter, query, country="in", language="en", watch=None, use_cache=True):
    api_key = os.getenv("SCRAPINGDOG_API_KEY", "").strip()
    if not api_key:
        raise ProviderError("SCRAPINGDOG_API_KEY is not configured")
    params = _params(adapter, query, country, language, watch)
    safe_params = dict(params)
    endpoint = PROVIDERS[adapter]["endpoint"]
    cache_key = (adapter, tuple(sorted(safe_params.items())))

    if use_cache and CACHE_TTL_SECONDS > 0:
        with _CACHE_LOCK:
            cached = _CACHE.get(cache_key)
            if cached and (time.monotonic() - cached[0]) < CACHE_TTL_SECONDS:
                ep, sp, cr, _, st, res = cached[1]
                return ep, sp, 0.0, 0, st, res, "CACHED"

    response = None
    latency = 0
    for attempt in range(2):
        started = time.monotonic()
        req_timeout = min(TIMEOUT, 18.0) if attempt == 0 else min(TIMEOUT, 20.0)
        try:
            response = httpx.get(BASE + endpoint, params={**params, "api_key": api_key}, timeout=req_timeout)
        except httpx.TimeoutException as exc:
            if attempt == 0:
                continue
            raise ProviderError("Scrapingdog request timed out", 504) from exc
        except httpx.HTTPError as exc:
            if attempt == 0:
                continue
            raise ProviderError(f"Provider request failed: {type(exc).__name__}") from exc
        latency = round((time.monotonic() - started) * 1000)

        if response.status_code in (401, 403):
            raise ProviderError(f"Scrapingdog authentication failed (HTTP {response.status_code})", response.status_code)
        if response.status_code == 429:
            if attempt == 0:
                time.sleep(0.8)
                continue
            raise ProviderError("Scrapingdog rate limit reached (HTTP 429)", 429)
        if response.status_code >= 500 and attempt == 0:
            time.sleep(0.4)
            continue
        break

    if response.status_code != 200:
        raise ProviderError(f"Scrapingdog returned HTTP {response.status_code}", response.status_code)
    try:
        data = response.json()
    except ValueError as exc:
        raise ProviderError("Scrapingdog returned invalid JSON", response.status_code) from exc
    if isinstance(data, list):
        if adapter == "google_search":
            data = {"organic_results": data}
        elif adapter in ("linkedin_company", "linkedin_jobs"):
            data = {"items": data}
        else:
            data = {"news_results": data}
    if not isinstance(data, dict):
        raise ProviderError("Unexpected response shape", response.status_code)
    results = _extract(adapter, data, query, country)
    if not isinstance(results, list):
        results = []

    result_tuple = (endpoint, safe_params, PROVIDERS[adapter]["credits"], latency, response.status_code, results)
    if use_cache and CACHE_TTL_SECONDS > 0:
        with _CACHE_LOCK:
            _CACHE[cache_key] = (time.monotonic(), result_tuple)
    return (*result_tuple, "LIVE")


def search(adapter, query, country="in", language="en", watch=None):
    ep, sp, cr, lat, st, res, _ = _perform_request(adapter, query, country, language, watch, use_cache=True)
    return ep, sp, cr, lat, st, res


def search_with_meta(adapter, query, country="in", language="en", watch=None, use_cache=True):
    return _perform_request(adapter, query, country, language, watch, use_cache=use_cache)
