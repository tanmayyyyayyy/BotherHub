import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from .scoring import freshness_score

STOPWORDS = {
    "and", "the", "for", "with", "from", "this", "that", "are", "was", "were",
    "has", "have", "had", "into", "about", "over", "under", "your", "you",
    "can", "will", "not", "but", "all", "new", "how", "what", "why", "when",
    "best", "top", "near", "vs",
}

COUNTRY_META = {
    "in": {"code": "IN", "name": "India", "region": "South Asia", "language": "en-IN", "short_lang": "en"},
    "us": {"code": "US", "name": "United States", "region": "North America", "language": "en-US", "short_lang": "en"},
    "gb": {"code": "GB", "name": "United Kingdom", "region": "Europe", "language": "en-GB", "short_lang": "en"},
    "ca": {"code": "CA", "name": "Canada", "region": "North America", "language": "en-CA", "short_lang": "en"},
    "au": {"code": "AU", "name": "Australia", "region": "Oceania", "language": "en-AU", "short_lang": "en"},
    "sg": {"code": "SG", "name": "Singapore", "region": "Southeast Asia", "language": "en-SG", "short_lang": "en"},
    "ae": {"code": "AE", "name": "United Arab Emirates", "region": "Middle East", "language": "en-AE", "short_lang": "en"},
}

_GEO_CACHE_LOCK = threading.Lock()
_GEO_CACHE: dict[str, tuple[float, dict]] = {}
_GEO_TTL_SECONDS = 15.0


def meaningful_terms(text: str | None) -> set[str]:
    return {
        term.lower()
        for term in re.findall(r"[\w]+", text or "")
        if len(term) > 2 and term.lower() not in STOPWORDS
    }


def root_domain(url_or_domain: str | None) -> str:
    raw = (url_or_domain or "").strip().lower()
    if "://" in raw:
        raw = urlparse(raw).hostname or ""
    raw = raw.removeprefix("www.").removeprefix("m.")
    return raw


def _country_payload(code: str, source: str, region_name: str | None = None) -> dict:
    norm = (code or "").strip().lower()
    detected_at = datetime.now(timezone.utc).isoformat()
    if norm in COUNTRY_META:
        meta = COUNTRY_META[norm]
        return {
            "country": norm,
            "country_code": meta["code"],
            "country_name": meta["name"],
            "region": region_name or meta["region"],
            "language": meta["language"],
            "source": source,
            "detected_at": detected_at,
            "ip_stored": False,
        }
    if norm and len(norm) == 2 and norm.isalpha():
        return {
            "country": norm,
            "country_code": norm.upper(),
            "country_name": norm.upper(),
            "region": region_name or norm.upper(),
            "language": f"en-{norm.upper()}",
            "source": source,
            "detected_at": detected_at,
            "ip_stored": False,
        }
    return {
        "country": "unknown",
        "country_code": "UNKNOWN",
        "country_name": "Unknown",
        "region": "Unknown",
        "language": "en",
        "source": source,
        "detected_at": detected_at,
        "ip_stored": False,
    }


def resolve_network_region(client_host: str | None, headers: dict, manual_country: str | None = None, refresh: bool = False) -> dict:
    """Resolve country/region without storing or returning the visitor's raw IP address."""
    manual = (manual_country or "").strip().lower()
    if manual and manual != "auto":
        if manual in COUNTRY_META:
            return _country_payload(manual, "manual")
        if manual == "unknown":
            return _country_payload("unknown", "manual")

    lowered = {k.lower(): v for k, v in (headers or {}).items()}
    for header in ("cf-ipcountry", "x-vercel-ip-country", "x-country-code"):
        val = (lowered.get(header) or "").strip().lower()
        if val and val != "xx" and len(val) == 2 and val.isalpha():
            return _country_payload(val, "edge")

    host = (client_host or "").strip()
    is_local = (
        not host
        or host in {"127.0.0.1", "::1", "localhost", "testclient"}
        or host.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18.", "172.19.", "172.2", "172.30.", "172.31."))
    )
    cache_key = "outbound" if is_local else f"ip:{host}"
    now_mono = time.monotonic()

    if not refresh:
        with _GEO_CACHE_LOCK:
            cached = _GEO_CACHE.get(cache_key)
            if cached and (now_mono - cached[0]) < _GEO_TTL_SECONDS:
                return {**cached[1], "detected_at": datetime.now(timezone.utc).isoformat()}

    lookup_url = "https://ipwho.is/" if is_local else f"https://ipwho.is/{host}"
    try:
        resp = httpx.get(lookup_url, timeout=2.5)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("success") is not False and data.get("country_code"):
                code = str(data["country_code"]).lower()
                region_str = str(data.get("region") or data.get("country") or "")
                payload = _country_payload(code, "ip_geolocation", region_name=region_str or None)
                if data.get("country"):
                    payload["country_name"] = str(data["country"])
                with _GEO_CACHE_LOCK:
                    _GEO_CACHE[cache_key] = (now_mono, payload)
                return payload
    except Exception:
        pass

    return _country_payload("unknown", "unavailable")


def build_personalization_context(profile: dict, detected_region: dict | None = None, intent: str = "research") -> dict:
    """Single centralized PersonalizationContext consumed across all intelligence modules."""
    raw_country = (profile.get("country") or "").strip().lower()
    if not raw_country or raw_country == "unknown":
        raw_country = (detected_region or {}).get("country", "unknown").lower()

    meta = COUNTRY_META.get(raw_country)
    country_code = meta["code"] if meta else ("UNKNOWN" if raw_country == "unknown" else raw_country.upper())
    country_name = meta["name"] if meta else ("Unknown" if country_code == "UNKNOWN" else country_code)
    language = meta["language"] if meta else ("en" if country_code == "UNKNOWN" else f"en-{country_code}")
    prefs = profile.get("preferences") or {}

    return {
        "authenticated": not str(profile.get("id", "")).startswith("guest_"),
        "country": country_code,
        "country_param": "us" if country_code == "UNKNOWN" else raw_country,
        "country_name": country_name,
        "language": language,
        "short_language": (profile.get("language") or "en").lower(),
        "interests": list(prefs.get("interests") or []),
        "entities": list(prefs.get("entities") or []),
        "objective": profile.get("objective") or "business",
        "profile_type": profile.get("profile_type") or "business",
        "intent": intent,
    }


def detect_research_intent(query: str, requested_mode: str = "web") -> str:
    if requested_mode in {"news", "trends", "products", "jobs", "keywords", "seo", "local", "business", "ai_search", "company_intel", "convergence", "patents", "finance"}:
        return requested_mode
    q = (query or "").strip().lower()
    if any(k in q for k in ("near me", "cafes in ", "restaurants in ", "hotels in ", "gyms in ", "clinics in ", "shops in ")):
        return "local"
    if any(k in q for k in ("seo", "serp", "ranking domains", "keyword overlap")):
        return "seo"
    if " vs " in q or " versus " in q or "compare " in q:
        return "comparison"
    if any(k in q for k in ("hiring", "jobs", "careers", "open roles")):
        return "jobs"
    return "web"


def to_unified_signal(
    signal_id: str,
    title: str,
    summary: str,
    source: str,
    source_url: str,
    provider: str,
    observed_at: str,
    region: str,
    entity_id: str = "",
    entity_type: str = "topic",
    signal_type: str = "web_observation",
    published_at: str | None = None,
    value_before=None,
    value_after=None,
    change=None,
    evidence: list | None = None,
    freshness: str = "LIVE",
) -> dict:
    """Common internal Signal representation across all adapters."""
    norm_freshness = freshness if freshness in {"LIVE", "CACHED", "HISTORICAL", "UNKNOWN"} else "UNKNOWN"
    return {
        "id": signal_id,
        "entity_id": entity_id,
        "entity_type": entity_type,
        "signal_type": signal_type,
        "title": title,
        "summary": summary,
        "source": source,
        "source_url": source_url,
        "provider": provider,
        "published_at": published_at,
        "observed_at": observed_at,
        "region": region,
        "value_before": value_before,
        "value_after": value_after,
        "change": change,
        "evidence": evidence or [{"source": source, "source_url": source_url, "provider": provider, "observed_at": observed_at, "freshness": norm_freshness}],
        "freshness": norm_freshness,
        "confidence": "heuristic",
    }


def compute_seo_intelligence(query: str, sources: list[dict], context: dict) -> dict:
    """Extract real SERP ranking domains, keyword overlap, and heuristic competitor strength."""
    q_terms = meaningful_terms(query)
    domain_stats: dict[str, dict] = {}

    for idx, src in enumerate(sources):
        pos = src.get("position") or (idx + 1)
        dom = root_domain(src.get("domain") or src.get("url"))
        if not dom:
            continue
        text = f"{src.get('title', '')} {src.get('snippet', '')} {dom}".lower()
        overlap_count = len(q_terms & meaningful_terms(text))
        overlap_pct = round(100 * overlap_count / max(len(q_terms), 1))

        entry = domain_stats.setdefault(
            dom,
            {
                "domain": dom,
                "competitor": dom.split(".")[0].capitalize(),
                "positions": [],
                "overlaps": [],
                "urls": [],
                "titles": [],
                "observed_at": src.get("observed_at") or "",
                "result_types": set(),
            },
        )
        entry["positions"].append(int(pos))
        entry["overlaps"].append(overlap_pct)
        entry["urls"].append(src.get("url"))
        entry["titles"].append(src.get("title"))
        entry["result_types"].add("news" if "google_news" in (src.get("engines") or []) else "organic")

    competitors = []
    for dom, st in domain_stats.items():
        appearances = len(st["positions"])
        avg_pos = round(sum(st["positions"]) / appearances, 1)
        best_pos = min(st["positions"])
        max_overlap = max(st["overlaps"])
        ranking_strength = max(0.0, (11.0 - min(avg_pos, 10.0)) / 10.0) * 100.0
        presence_score = min(100.0, appearances * 35.0)
        comp_score = round(0.35 * max_overlap + 0.30 * presence_score + 0.35 * ranking_strength, 1)
        strength_label = "High" if comp_score >= 65 else "Medium" if comp_score >= 40 else "Low"
        presence_label = "High" if appearances >= 2 or avg_pos <= 3 else "Medium" if avg_pos <= 7 else "Low"
        competitors.append(
            {
                "keyword": query,
                "country": context["country"],
                "domain": dom,
                "competitor": st["competitor"],
                "best_position": best_pos,
                "appearances": appearances,
                "avg_position": avg_pos,
                "keyword_overlap": max_overlap,
                "serp_presence": presence_label,
                "competitor_score": comp_score,
                "strength": strength_label,
                "result_type": ", ".join(sorted(st["result_types"])),
                "sample_url": st["urls"][0],
                "sample_title": st["titles"][0],
                "observed_at": st["observed_at"],
                "confidence": "heuristic",
                "score_label": "Heuristic SEO competitor score",
            }
        )

    competitors.sort(key=lambda c: (c["competitor_score"], -c["avg_position"]), reverse=True)
    return {
        "keyword": query,
        "target_country": context["country"],
        "language": context["language"],
        "total_domains": len(competitors),
        "competitors": competitors[:12],
        "confidence": "heuristic",
        "score_label": "Heuristic SEO competitor score",
    }


def compute_trend_summary(query: str, sources: list[dict], context: dict) -> dict:
    """Calculate heuristic TrendScore using real observations without fabricating trend series."""
    trend_source = next((s for s in sources if "google_trends" in (s.get("engines") or []) and s.get("trend_series")), None)
    distinct_domains = {root_domain(s.get("domain") or s.get("url")) for s in sources if s.get("url")}
    cross_source = min(1.0, len(distinct_domains) / 5.0)

    recency_vals = [freshness_score(s.get("published_at") or s.get("observed_at")) for s in sources[:10]]
    recency = sum(recency_vals) / max(len(recency_vals), 1) if recency_vals else 0.0

    interest_terms = {t for i in context.get("interests", []) for t in meaningful_terms(i)}
    q_terms = meaningful_terms(query)
    interest_match = len(interest_terms & q_terms) / max(len(q_terms), 1) if interest_terms and q_terms else 0.3

    region_vals = [s.get("ranking_factors", {}).get("regional_hint", 0.35) for s in sources[:10]]
    region_rel = sum(region_vals) / max(len(region_vals), 1) if region_vals else 0.35

    growth = None
    observed_trend = "Trend series unavailable; score based on live search/news signals."
    if trend_source:
        mv = trend_source.get("metric_value")
        mc = trend_source.get("metric_change")
        if isinstance(mc, (int, float)):
            growth = max(0.0, min(1.0, 0.5 + (mc / 50.0)))
        observed_trend = f"Google Trends relative index: {mv}/100" + (f" ({mc:+.1f} vs prior interval)" if mc is not None else "") + "."

    score = round(100 * (0.28 * recency + 0.24 * (growth if growth is not None else 0.45) + 0.20 * region_rel + 0.14 * interest_match + 0.14 * cross_source), 1)
    topic_suggestions = [
        {"title": s.get("title"), "type": s.get("topic_type") or "Topic", "mid": s.get("mid") or "", "url": s.get("url")}
        for s in sources if "google_trends_autocomplete" in (s.get("engines") or []) and s.get("title")
    ][:6]
    if trend_source:
        interp = f"Google Trends series score ({score}/100) reflects index movement, recency, {len(distinct_domains)} distinct sources, and {context['country_name']} relevance."
    else:
        interp = f"Trend series unavailable; heuristic TrendScore ({score}/100, not from Google Trends) is derived from live Search + News recency, {len(distinct_domains)} distinct sources, and {context['country_name']} relevance."
    return {
        "trend_score": score,
        "confidence": "heuristic",
        "observed_trend": observed_trend,
        "interpretation": interp,
        "has_timeseries": bool(trend_source),
        "distinct_sources": len(distinct_domains),
        "topic_suggestions": topic_suggestions,
    }


def synthesize_research(
    query: str,
    intent: str,
    sources: list[dict],
    engines: list[dict],
    context: dict,
    related_watches: list[dict],
    related_signals: list[dict],
) -> dict:
    """Build structured, evidence-backed Research output from real retrieved sources."""
    distinct_domains = {root_domain(s.get("domain") or s.get("url")) for s in sources if s.get("url")}
    corroboration = "Cross-source confirmation" if len(distinct_domains) >= 2 else "Single-source observation"
    fresh_states = {s.get("freshness", "LIVE") for s in sources}
    freshness = "CACHED" if fresh_states == {"CACHED"} else "LIVE" if "LIVE" in fresh_states else "UNKNOWN"

    top = sources[:5]
    key_findings = []
    for s in top:
        detail = s.get("snippet") or s.get("title")
        if s.get("price") is not None:
            detail = f"Price: {s['price']}" + (f" · Seller: {s['seller']}" if s.get("seller") else "")
        elif s.get("rating") is not None and "google_maps" in (s.get("engines") or []):
            detail = f"Rating {s['rating']}" + (f" ({s['reviews']} reviews)" if s.get("reviews") else "") + (f" · {s['address']}" if s.get("address") else "")
        elif s.get("company"):
            detail = f"{s['company']}" + (f" ({s['location']})" if s.get("location") else "")
        key_findings.append(
            {
                "claim": s.get("title"),
                "evidence": detail,
                "detail": detail,
                "source": s.get("domain") or s.get("seller") or "Web source",
                "source_url": s.get("url"),
                "timestamp": s.get("published_at") or s.get("observed_at"),
                "freshness": s.get("freshness", "LIVE"),
            }
        )

    if not sources:
        answer = f'No live sources were returned for "{query}" in {context["country_name"]}.'
    elif intent == "seo":
        seo = compute_seo_intelligence(query, sources, context)
        leaders = ", ".join(c["domain"] for c in seo["competitors"][:3]) or "none identified"
        answer = f'Top SERP competitors for "{query}" in {context["country_name"]} ({context["language"]}) include {leaders}, ranked across {len(sources)} live search results.'
    elif intent == "local":
        top_names = ", ".join(s["title"] for s in sources[:3])
        answer = f'Found {len(sources)} local places for "{query}", including {top_names}, with ratings and locations from Google Maps.'
    elif intent == "products":
        priced = [s for s in sources if s.get("price") is not None]
        has_amz = any(e in ("amazon_product", "amazon_search") for s in sources for e in (s.get("engines") or []))
        has_gshop = any("google_shopping" in (s.get("engines") or []) for s in sources)
        prov_note = "Amazon & Google Shopping" if (has_amz and has_gshop) else ("Amazon" if has_amz else "Google Shopping")
        if priced:
            top_prov = "Amazon" if any(e in ("amazon_product", "amazon_search") for e in (priced[0].get("engines") or [])) else "Google Shopping"
            answer = f'Found {len(sources)} product listings for "{query}" via {prov_note}. Top {top_prov} observation: {priced[0]["title"]} at {priced[0]["price"]}' + (f' ({priced[0]["seller"]})' if priced[0].get("seller") else "") + "."
        else:
            answer = f'Found {len(sources)} product observations for "{query}" across {prov_note}.'
    elif intent == "business":
        news_cnt = sum(1 for s in sources if "google_news" in (s.get("engines") or []))
        jobs_cnt = sum(1 for s in sources if "google_jobs" in (s.get("engines") or []))
        answer = f'Compiled business intelligence for "{query}" in {context["country_name"]} from {len(sources)} live web, news ({news_cnt}), and hiring ({jobs_cnt}) signals across {len(distinct_domains)} domains.'
    elif intent == "jobs":
        companies = []
        for s in sources:
            if s.get("company") and s["company"] not in companies:
                companies.append(s["company"])
        comp_str = ", ".join(companies[:4]) if companies else "multiple employers"
        answer = f'Found {len(sources)} active job listings for "{query}" in {context["country_name"]} from {comp_str}.'
    else:
        answer = f'Analyzed {len(sources)} unique live sources across {len(distinct_domains)} distinct domains for "{query}" ({context["country_name"]}, {context["language"]}). Top evidence: {sources[0]["title"]}.'

    out = {
        "intent": intent,
        "direct_answer": answer,
        "corroboration": corroboration,
        "distinct_domains": len(distinct_domains),
        "freshness": freshness,
        "regional_context": f"Localized for {context['country_name']} ({context['country']}, {context['language']}). Ranking weights user interests ({', '.join(context['interests'][:4]) or 'general'}).",
        "key_findings": key_findings,
        "related_watches_count": len(related_watches),
        "related_signals_count": len(related_signals),
    }
    if intent == "seo":
        out["seo"] = compute_seo_intelligence(query, sources, context)
    if intent == "trends":
        out["trend_summary"] = compute_trend_summary(query, sources, context)
    return out


def generate_ripple_brief(
    title: str,
    snippet: str = "",
    domain: str = "",
    query: str = "",
    country_name: str = "Global",
    objective: str = "business",
) -> dict:
    """Build a transparent, falsifiable multi-order Ripple hypothesis for a live news observation."""
    lower = f"{title} {snippet}".lower()
    subject = " ".join(title.split()[:6]).strip(" :-—") or (query or "Topic")
    area = country_name if country_name and country_name != "Unknown" else "target markets"

    if any(w in lower for w in ("price", "discount", "cut", "tariff", "cost", "inr", "rs", "$")):
        first_order = f"Pricing and margin pressure around {subject} may trigger fast promotional matching by direct competitors in {area}."
        second_order = "Downstream channel partners and comparison shoppers delay purchases or shift share toward discounted SKUs."
        predicted_signal = "Follow-up retailer repricing, exchange offers, or competing promo announcements within 7 days."
        falsifier = "If competing listings hold stable MSRP over the next 2 weeks without matching promotions."
        impact_areas = ["Pricing", "Retail Channels", "Buyer Demand"]
        followup = f"{query or subject} price cut competitor response {area}".strip()
    elif any(w in lower for w in ("launch", "release", "unveil", "update", "model", "chip", "ai", "agent")):
        first_order = f"Product momentum around {subject} can accelerate buyer evaluation and force feature-parity responses across peers in {area}."
        second_order = "Ecosystem integrations, developer tooling, and enterprise procurement benchmarks re-anchor around new capabilities."
        predicted_signal = "Rising comparison reviews, partner announcements, or migration guides in public web results."
        falsifier = "If follow-up web coverage shows minimal adoption or postponed rollout timelines."
        impact_areas = ["Product Roadmap", "Ecosystem Partners", "Search Demand"]
        followup = f"{query or subject} competitor reaction adoption {area}".strip()
    elif any(w in lower for w in ("ban", "policy", "regulation", "rule", "law", "fine", "probe", "compliance")):
        first_order = f"Regulatory scrutiny noted in '{subject}' creates compliance overhead and operational pause risk in {area}."
        second_order = "Enterprise buyers audit vendor compliance earlier in procurement, creating openings for compliant alternatives."
        predicted_signal = "Official agency notices, vendor compliance updates, or enterprise switching news."
        falsifier = "If formal guidance exempts commercial deployments or enforcement is deferred."
        impact_areas = ["Compliance", "Enterprise Risk", "Legal & Policy"]
        followup = f"{query or subject} regulation industry impact {area}".strip()
    elif any(w in lower for w in ("hire", "hiring", "layoff", "funding", "acquire", "acquisition", "invest", "ipo")):
        first_order = f"Capital or talent movement signaled by '{subject}' reshapes execution capacity and competitive intensity in {area}."
        second_order = "Regional hiring demand, supplier contracts, or M&A consolidation follow within adjacent segments."
        predicted_signal = "New role postings, partner contract wins, or follow-on funding coverage."
        falsifier = "If headcount or capital deployment stalls over the next quarter."
        impact_areas = ["Talent & Hiring", "Capital Flow", "Market Consolidation"]
        followup = f"{query or subject} market impact jobs partnerships {area}".strip()
    else:
        first_order = f"Headline activity around '{subject}' may shift short-term attention and buyer sentiment in {area}."
        second_order = f"Secondary media coverage and {objective} commentary amplify category comparison across adjacent players."
        predicted_signal = "Additional independent domain reporting confirming follow-on actions within 48–72 hours."
        falsifier = "If coverage remains a single-cycle story without downstream announcements."
        impact_areas = ["Market Sentiment", "Media Velocity", "Competitive Watch"]
        followup = f"{query or subject} follow up {area}".strip()

    return {
        "trigger": title,
        "source_domain": domain or "news",
        "first_order": first_order,
        "second_order": second_order,
        "predicted_signal": predicted_signal,
        "falsifier": falsifier,
        "impact_areas": impact_areas,
        "followup_query": followup[:160],
        "confidence": "heuristic",
        "label": "Ripple Hypothesis · Heuristic (trace to verify)",
    }


def classify_news_category(title: str, snippet: str = "") -> str:
    """Differentiate news items into clear functional categories for Home display."""
    text = f"{title} {snippet}".lower()
    if any(k in text for k in ("policy", "court", "law", "regulation", "government", "ban", "eu ", "doj", "ftc", "copyright", "tariff", "minister", "election")):
        return "Policy & Global"
    if any(k in text for k in ("iphone", "samsung", "pixel", "phone", "laptop", "device", "price", "sale", "deal", "review", "battery", "amazon", "flipkart", "app store")):
        return "Products & Consumer"
    if any(k in text for k in ("funding", "revenue", "stock", "market", "ipo", "billion", "million", "acquire", "acquisition", "earnings", "profit", "bank", "investor", "hire", "layoff")):
        return "Business & Markets"
    return "AI & Tech"


def compute_ai_search_intelligence(
    query: str,
    serp_sources: list[dict],
    ai_overview: dict | None,
    ai_mode_items: list[dict],
) -> dict:
    """Compare Traditional SERP ranking domains against Google AI Overview & AI Mode citations."""
    serp_domains = []
    seen_s = set()
    for s in serp_sources[:10]:
        dom = root_domain(s.get("domain") or s.get("url"))
        if dom and dom not in seen_s:
            seen_s.add(dom)
            serp_domains.append({"domain": dom, "title": s.get("title"), "position": s.get("position"), "url": s.get("url")})

    ai_mode_lead = next((x for x in ai_mode_items if x.get("ai_mode")), None)
    ai_answer = (ai_mode_lead or {}).get("ai_answer_text") or ""
    if not ai_answer and isinstance(ai_overview, dict):
        blocks = ai_overview.get("text_blocks") or []
        ai_answer = " ".join(str(b.get("snippet") or "") for b in blocks if isinstance(b, dict)).strip()

    ai_cited_refs = []
    raw_refs = list((ai_mode_lead or {}).get("references") or []) + list((ai_overview or {}).get("references") or [])
    for item in ai_mode_items:
        if item.get("ai_cited"):
            raw_refs.append(item)
    seen_ref = set()
    for r in raw_refs:
        if not isinstance(r, dict):
            continue
        url = r.get("link") or r.get("url")
        dom = root_domain(url)
        if dom and dom not in seen_ref:
            seen_ref.add(dom)
            ai_cited_refs.append({"domain": dom, "title": r.get("title") or r.get("source") or dom, "url": url})

    serp_only = [s["domain"] for s in serp_domains if s["domain"] not in seen_ref]
    both = [s["domain"] for s in serp_domains if s["domain"] in seen_ref]
    overlap_pct = round(100 * len(both) / max(len(serp_domains), 1)) if serp_domains else 0

    if serp_only and ai_cited_refs:
        gap_insight = f"{serp_only[0]} ranks in traditional Google SERPs, but is absent from observed AI Overview/AI Mode citations (overlap: {overlap_pct}%)."
    elif both:
        gap_insight = f"{both[0]} appears across both traditional Google SERPs and AI citations ({overlap_pct}% SERP-to-AI overlap)."
    else:
        gap_insight = "Compared traditional Google SERP domains against retrieved Google AI citations."

    return {
        "query": query,
        "has_ai_overview": bool(ai_overview),
        "has_ai_mode": bool(ai_mode_lead),
        "ai_answer": ai_answer[:1600] or "No synthesized Google AI block returned for this exact query.",
        "traditional_domains": serp_domains[:8],
        "ai_cited_domains": ai_cited_refs[:8],
        "serp_only_domains": serp_only[:6],
        "overlap_pct": overlap_pct,
        "insight": gap_insight,
        "confidence": "heuristic",
    }


def compute_customer_pain_intelligence(
    query: str,
    reviews: list[dict],
    offers: list[dict],
    ratings_distribution: list | None = None,
    ai_summary: str | None = None,
) -> dict:
    """Extract recurring customer complaint & praise themes from verified product reviews & offers."""
    themes = {
        "Battery": ("battery", "drain", "mah", "charging", "charge"),
        "Heating / Thermal": ("heat", "overheat", "warm", "hot", "thermal"),
        "Camera & Display": ("camera", "photo", "video", "display", "screen", "120 hz", "hz"),
        "Performance": ("smooth", "fast", "chip", "lag", "slow", "hang"),
        "Price & Value": ("price", "expensive", "cost", "worth", "overpriced", "value", "discount"),
        "Delivery & Packaging": ("delivery", "packaged", "package", "damaged", "late", "fake", "seal"),
    }
    neg_words = ("bad", "poor", "issue", "problem", "drain", "overheat", "slow", "lag", "expensive", "damaged", "late", "worst", "disappoint")
    theme_stats = []
    total = len(reviews)
    for label, kws in themes.items():
        matched = 0
        neg_hits = 0
        sample = None
        for rev in reviews:
            txt = f"{rev.get('review_title', '')} {rev.get('review_snippet', '')}".lower()
            if any(w in txt for w in kws):
                matched += 1
                is_neg = any(nw in txt for nw in neg_words) or str(rev.get("rating", "")).startswith(("1", "2"))
                if is_neg:
                    neg_hits += 1
                if not sample:
                    sample = (rev.get("review_snippet") or rev.get("review_title") or "")[:160]
        if matched > 0:
            pct = round(100 * matched / max(total, 1))
            sentiment = "Pain / Complaint" if neg_hits > matched / 2 else "Mixed" if neg_hits > 0 else "Positive"
            theme_stats.append({
                "theme": label,
                "mentions": matched,
                "share_pct": pct,
                "sentiment": sentiment,
                "sample": sample,
            })
    theme_stats.sort(key=lambda t: t["mentions"], reverse=True)

    return {
        "query": query,
        "reviews_analyzed": total,
        "ai_summarized_review": ai_summary or "",
        "ratings_distribution": ratings_distribution or [],
        "themes": theme_stats,
        "offers_count": len(offers),
        "offers": offers[:8],
        "note": (
            f"Analyzed {total} verified customer reviews embedded in Amazon Product + {len(offers)} seller offers."
            if total or offers
            else "Standalone /amazon/reviews is currently gated upstream; embed customer_reviews via product ASIN discovery when available."
        ),
        "confidence": "heuristic",
    }


def compute_linkedin_intelligence(query: str, company_rows: list[dict], job_rows: list[dict]) -> dict:
    """Derive hiring, regional expansion, and tech-focus observations from LinkedIn data."""
    co = company_rows[0] if company_rows else {}
    tech_kws = ("ai", "agentic", "ml", "machine learning", "llm", "python", "cloud", "rust", "react", "data")
    tech_counts: dict[str, int] = {}
    locations: dict[str, int] = {}
    for j in job_rows:
        loc = str(j.get("job_location") or j.get("location") or "").strip()
        if loc:
            locations[loc] = locations.get(loc, 0) + 1
        title_l = str(j.get("job_position") or j.get("title") or "").lower()
        for kw in tech_kws:
            if kw in title_l:
                tech_counts[kw] = tech_counts.get(kw, 0) + 1

    top_locs = sorted(locations.items(), key=lambda x: x[1], reverse=True)[:4]
    top_tech = sorted(tech_counts.items(), key=lambda x: x[1], reverse=True)[:4]
    total_jobs = len(job_rows)

    summary_parts = []
    if total_jobs:
        summary_parts.append(f"Observed {total_jobs} active LinkedIn job listings matching '{query}'")
    if top_locs:
        summary_parts.append(f"leading locations include {', '.join(f'{k} ({v})' for k, v in top_locs[:2])}")
    if top_tech:
        summary_parts.append(f"role titles frequently reference {', '.join(k.upper() for k, _ in top_tech[:3])}")
    observation = "; ".join(summary_parts) + " — observational hiring inference only." if summary_parts else "No LinkedIn roles observed for this query."

    return {
        "company_name": co.get("company_name") or query,
        "industry": co.get("industry"),
        "followers": co.get("followers") or co.get("follower_count"),
        "company_size": co.get("company_size"),
        "headquarters": co.get("headquarters") or co.get("location"),
        "last_round_funding": co.get("last_round_funding"),
        "company_link": co.get("company_link") or co.get("link"),
        "total_jobs_observed": total_jobs,
        "top_locations": [{"location": k, "count": v} for k, v in top_locs],
        "tech_signals": [{"keyword": k, "count": v} for k, v in top_tech],
        "observation": observation,
        "confidence": "heuristic",
    }


def compute_signal_convergence(entity: str, dimensions: list[dict], all_sources: list[dict]) -> dict:
    """Correlate independent web, market, hiring, ad, patent, review, and social dimensions."""
    active_dims = [d for d in dimensions if d.get("active")]
    conv_count = len(active_dims)
    total_dims = len(dimensions)
    distinct_domains = len({root_domain(s.get("url") or s.get("link")) for s in all_sources if (s.get("url") or s.get("link"))})

    # Bother Score weighted by convergence breadth + domain diversity + ads/patents/news signals
    breadth_ratio = conv_count / max(total_dims, 1)
    domain_bonus = min(1.0, distinct_domains / 12.0)
    bother_score = round(min(98.0, 100.0 * (0.68 * breadth_ratio + 0.32 * domain_bonus)), 1)
    evidence_floor_met = conv_count >= 3 and distinct_domains >= 3
    if not evidence_floor_met:
        bother_score = min(bother_score, 41.9)
    tier_label = "High" if bother_score >= 68 else "Medium" if bother_score >= 42 else "Low"

    headline = (
        f"Signal Convergence: {conv_count} independent intelligence dimensions active for '{entity}'"
        if conv_count >= 3
        else f"Observed {conv_count} active signal dimension(s) for '{entity}'"
    )
    why = (
        f"Multiple independent public sources ({distinct_domains} distinct domains across {', '.join(d['name'] for d in active_dims[:4])}) show concurrent activity around '{entity}'."
        if active_dims
        else f"Limited public activity returned across inspected dimensions for '{entity}'."
    )
    action = (
        f"Create a watch for '{entity}' and monitor News Ripples, Ad Creatives, and hiring/review shifts over the next 7 days."
    )
    return {
        "entity": entity,
        "convergence_count": conv_count,
        "total_dimensions_checked": total_dims,
        "distinct_domains": distinct_domains,
        "bother_score": bother_score,
        "evidence_floor_met": evidence_floor_met,
        "priority_tier": tier_label,
        "headline": headline,
        "why_matters": why,
        "recommended_action": action,
        "dimensions": dimensions,
        "confidence": "heuristic",
    }


def parse_compact_metric(value) -> int | None:
    """Parse view/subscriber strings like '1.67M subscribers' or '931,706 views' into integers."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value) if value >= 0 else None
    text = str(value).strip().lower().replace(",", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*([kmb])?", text)
    if not m:
        return None
    num = float(m.group(1))
    mult = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000}.get(m.group(2) or "", 1)
    return int(round(num * mult))


def _classify_influencer(
    followers: int | None,
    avg_views: int | None,
    ratio: float | None,
    match_pct: float | None,
) -> tuple[str, str]:
    """Classify influencer into High Value, Low Reach/High Risk, Awareness Only, or Niche Test Candidate."""
    if avg_views is None or followers is None or followers <= 0:
        return "Needs Analytics Screenshot", "Missing real average views or follower count; request creator YouTube/IG analytics screenshot."
    r = ratio or 0.0
    m = match_pct if match_pct is not None else 50.0
    if m >= 55 and (r >= 18.0 or (followers <= 250_000 and r >= 12.0)):
        return "High Value", f"Strong reach ({r:.1f}% view-to-follower ratio) with high audience/niche match ({m:.0f}%)."
    if r < 8.0 and (followers >= 500_000 or m < 45):
        return "Low Reach, High Risk", f"Low views relative to followers ({r:.1f}% ratio on {followers:,} followers) risks wasted spend."
    if m < 45 and (r >= 8.0 or avg_views >= 100_000):
        return "Awareness Only", f"Good view volume ({avg_views:,} avg views) but lower audience match ({m:.0f}%); better for broad recall than direct sales."
    return "Niche Test Candidate", f"Targeted niche fit ({m:.0f}% match) with {avg_views:,} avg views; strong candidate for a low-budget test campaign."


def _resolve_creator_metrics(cand: dict) -> tuple[int | None, str, int | None, str, float | None]:
    """Resolve live vs user-supplied followers, median views, and view-to-follower ratio."""
    from statistics import median

    followers = cand.get("live_followers") if cand.get("live_followers") is not None else cand.get("supplied_followers")
    followers_source = (
        "live_api"
        if cand.get("live_followers") is not None
        else ("user_supplied" if cand.get("supplied_followers") else "missing")
    )

    video_views = [int(v) for v in (cand.get("recent_video_views") or []) if isinstance(v, (int, float)) and v > 0]
    if video_views:
        avg_views = int(round(median(video_views[:15])))
        views_source = f"live_median_{len(video_views[:15])}_videos"
    elif cand.get("live_avg_views"):
        avg_views = int(cand["live_avg_views"])
        views_source = "live_profile_media"
    elif cand.get("supplied_avg_views"):
        avg_views = int(cand["supplied_avg_views"])
        views_source = "user_supplied"
    else:
        avg_views = None
        views_source = "missing_needs_screenshot"

    ratio = round(100.0 * avg_views / followers, 1) if (avg_views is not None and followers and followers > 0) else None
    return followers, followers_source, avg_views, views_source, ratio


def evaluate_influencers(business: dict, candidates: list[dict]) -> dict:
    """Evaluate and rank influencers on real median views, view-to-follower ratio, audience match, CPM, and cost per relevant view."""
    product = str(business.get("product") or "").strip()
    target_aud = str(business.get("target_audience") or "").strip()
    goal = str(business.get("goal") or "sales").strip().lower()
    budget = float(business.get("budget") or 0)
    platform = str(business.get("platform") or "youtube").strip().lower()

    biz_terms = meaningful_terms(f"{product} {target_aud}")
    evaluated = []

    for cand in candidates:
        handle = str(cand.get("handle") or "").strip()
        followers, followers_source, avg_views, views_source, ratio = _resolve_creator_metrics(cand)

        creator_text = " ".join([
            handle,
            str(cand.get("display_name") or ""),
            str(cand.get("bio_or_description") or ""),
            " ".join(cand.get("recent_titles") or []),
        ])
        creator_terms = meaningful_terms(creator_text)
        overlap_terms = sorted(biz_terms & creator_terms)

        if cand.get("supplied_audience_match_pct") is not None:
            match_pct = float(cand["supplied_audience_match_pct"])
            match_source = "creator_analytics"
        elif biz_terms and creator_terms:
            # Heuristic niche fit based on observed titles/bio overlap; private demographics still require screenshots.
            raw_fit = len(overlap_terms) / max(min(len(biz_terms), 6), 1)
            match_pct = round(min(85.0, max(20.0, 22.0 + 63.0 * raw_fit)), 1)
            match_source = "heuristic_assumption"
        else:
            match_pct = None
            match_source = "missing_needs_screenshot"

        relevant_views = int(round(avg_views * (match_pct / 100.0))) if (avg_views is not None and match_pct is not None) else None
        fee = float(cand["fee"]) if cand.get("fee") is not None and float(cand["fee"]) > 0 else None
        cpm = round((fee / avg_views) * 1000.0, 2) if (fee and avg_views and avg_views > 0) else None
        cost_per_relevant_view = round(fee / relevant_views, 2) if (fee and relevant_views and relevant_views > 0) else None

        verdict, reason = _classify_influencer(followers, avg_views, ratio, match_pct)

        missing_items = []
        if followers is None:
            missing_items.append("Follower/subscriber count missing")
        if avg_views is None:
            missing_items.append("Last 10–15 posts median views screenshot needed")
        if match_source != "creator_analytics":
            missing_items.append("Audience demographics (age/gender/city screenshot) — currently heuristic assumption")
        if fee is None:
            missing_items.append("Creator rate card / sponsorship fee quote")

        evaluated.append({
            "handle": handle,
            "display_name": cand.get("display_name") or handle,
            "platform": cand.get("platform") or platform,
            "profile_url": cand.get("profile_url"),
            "followers": followers,
            "followers_source": followers_source,
            "avg_views": avg_views,
            "views_source": views_source,
            "sample_videos": cand.get("sample_videos") or [],
            "view_to_follower_ratio": ratio,
            "audience_match_pct": match_pct,
            "audience_match_source": match_source,
            "matched_topics": overlap_terms[:8],
            "relevant_views": relevant_views,
            "fee": fee,
            "cpm": cpm,
            "cost_per_relevant_view": cost_per_relevant_view,
            "engagement_note": cand.get("engagement_note") or "Public likes/saves unavailable or hidden; verify saves & shares in creator analytics.",
            "verdict": verdict,
            "reason": reason,
            "missing_items": missing_items,
            "evidence_links": cand.get("evidence_links") or [],
        })

    # Rank: valid data first, then lowest cost_per_relevant_view (when fees provided), else highest relevant_views & ratio.
    evaluated.sort(
        key=lambda x: (
            1 if x["verdict"] == "Needs Analytics Screenshot" else 0,
            x["cost_per_relevant_view"] if x["cost_per_relevant_view"] is not None else 1e9,
            -(x["relevant_views"] or 0),
            -(x["view_to_follower_ratio"] or 0.0),
        )
    )
    for idx, row in enumerate(evaluated, start=1):
        row["rank"] = idx

    test_min = round(budget * 0.20) if budget > 0 else None
    test_max = round(budget * 0.30) if budget > 0 else None
    top = evaluated[0] if evaluated else None

    if goal in ("sales", "leads"):
        strategy_headline = "Split budget across high-fit niche/mid-tier creators instead of one mega creator."
        budget_split = "Test 20%–30% across 2–3 Niche/High-Value creators first, then allocate remaining 70%–80% to the lowest cost-per-sale winner."
    elif goal == "awareness":
        strategy_headline = "Prioritize lowest CPM creators whose audience geography & age still match your market."
        budget_split = "Run a 20%–30% initial burst on top-reach creators, verify engagement comments, then scale top view drivers."
    else:
        strategy_headline = "Hybrid 70/30 mix: 70% on targeted niche creators for conversions + 30% on 1 high-match macro creator for awareness."
        budget_split = (
            f"₹{round(budget * 0.70):,} (~70%) on niche High-Value creators + ₹{round(budget * 0.30):,} (~30%) on 1 verified-match macro creator."
            if budget > 0
            else "70% on niche High-Value creators + 30% on 1 verified-match macro creator."
        )

    return {
        "business": {
            "product": product,
            "price": business.get("price"),
            "target_audience": target_aud,
            "goal": goal,
            "budget": budget,
            "platform": platform,
        },
        "ranked_influencers": evaluated,
        "recommendation": {
            "top_pick": top["display_name"] if top else None,
            "top_verdict": top["verdict"] if top else None,
            "strategy_headline": strategy_headline,
            "budget_split": budget_split,
            "test_campaign": {
                "budget_pct": "20%–30%",
                "budget_amount_range": f"₹{test_min:,} – ₹{test_max:,}" if test_min is not None else "Set total budget to calculate exact ₹ test allocation",
                "creators_count": "2–3 creators",
                "tracking_setup": "Assign each creator a unique UTM link and dedicated promo code (e.g. CREATOR10) before scaling.",
            },
            "metrics_to_track": [
                "Median / Total Views vs creator's normal baseline",
                "Engagement quality: saves, shares, and buying-intent comments ('Link?', 'Price?')",
                "Trackable UTM link clicks",
                "Conversions: orders / leads via promo codes & landing page UTMs",
                "ROI = (Revenue Generated - Campaign Cost) / Campaign Cost",
            ],
        },
        "confidence": "heuristic",
    }




_NICHE_CPM_INR = {
    "finance": (450, 700, 950),
    "saas": (450, 680, 920),
    "coding": (380, 560, 780),
    "tech": (300, 460, 650),
    "auto": (280, 440, 620),
    "beauty": (220, 360, 520),
    "fitness": (220, 350, 500),
    "gaming": (140, 230, 340),
    "lifestyle": (180, 290, 420),
}


def _detect_niche_cpm(niche_text: str, country: str = "in") -> tuple[str, tuple[int, int, int], str]:
    """Return matched niche label, (low, mid, high) CPM benchmark, and currency symbol."""
    low_text = (niche_text or "").lower()
    has = lambda *words: any(re.search(rf"\b{re.escape(w)}\b", low_text) for w in words)
    matched = "lifestyle"
    if has("finance", "investing", "invest", "stocks", "stock", "crypto", "mutual", "tax", "money"):
        matched = "finance"
    elif has("saas", "b2b", "startup", "marketing", "software"):
        matched = "saas"
    elif has("tech", "gadgets", "gadget", "laptop", "laptops", "pc", "phone", "smartphones", "audio", "earbuds", "hardware"):
        matched = "tech"
    elif has("code", "coding", "ai", "developer", "python", "react", "programming"):
        matched = "coding"
    elif has("car", "cars", "bike", "bikes", "auto", "automotive", "ev"):
        matched = "auto"
    elif has("beauty", "skincare", "makeup", "fashion"):
        matched = "beauty"
    elif has("fitness", "gym", "health", "nutrition"):
        matched = "fitness"
    elif has("gaming", "gamer", "esports", "bgmi", "valorant", "ps5"):
        matched = "gaming"

    inr_band = _NICHE_CPM_INR[matched]
    c = (country or "in").lower()
    if c == "in":
        return matched, inr_band, "₹"
    # International markets (US/UK/CA/AU/SG/AE) carry roughly 3.5x INR CPM in USD terms (~$10-$30).
    usd_band = tuple(max(6, round(v / 32)) for v in inr_band)
    return matched, usd_band, "$"


def audit_creator_brand(
    niche: str,
    country: str,
    creator: dict,
    peers: list[dict] | None = None,
    sponsor_leads: list[dict] | None = None,
    retention_pct: float | None = None,
    core_audience_pct: float | None = None,
) -> dict:
    """Audit an individual creator's real performance, compute fair sponsorship rate card, and compare peers."""
    followers, followers_source, avg_views, views_source, ratio = _resolve_creator_metrics(creator)
    platform = str(creator.get("platform") or "youtube").lower()
    niche_key, (cpm_low, cpm_mid, cpm_high), currency = _detect_niche_cpm(
        f"{niche} {creator.get('bio_or_description') or ''}",
        country=country,
    )

    if avg_views is None or followers is None or followers <= 0:
        health_tier = "Needs Analytics Screenshot"
        health_summary = "Public median views or follower count is missing; enter your last 10–15 posts median views to calculate fair rates."
    elif (ratio or 0) >= 25.0:
        health_tier = "Viral / Algorithmic Momentum"
        health_summary = f"Strong {ratio:.1f}% view-to-follower ratio — platform algorithms are actively pushing your content beyond subscribers."
    elif (ratio or 0) >= 10.0:
        health_tier = "Healthy Active Audience"
        health_summary = f"Consistent {ratio:.1f}% view-to-follower ratio shows loyal repeat viewers suitable for brand integrations."
    else:
        health_tier = "Reach Fatigue / Rebuild Focus"
        health_summary = f"Low {ratio:.1f}% view-to-follower ratio vs {followers:,} followers — brands will discount fees until median views recover."

    # Reach & verified analytics premium multiplier
    multiplier = 1.0
    if ratio is not None and ratio >= 25.0:
        multiplier += 0.20
    elif ratio is not None and ratio < 8.0:
        multiplier -= 0.20
    if retention_pct is not None and retention_pct >= 45.0:
        multiplier += 0.15
    if core_audience_pct is not None and core_audience_pct >= 65.0:
        multiplier += 0.15
    multiplier = max(0.65, min(1.50, round(multiplier, 2)))

    rate_card = None
    if avg_views and avg_views > 0:
        k_views = avg_views / 1000.0
        ded_low = int(round(k_views * cpm_low * multiplier / 100.0) * 100)
        ded_mid = int(round(k_views * cpm_mid * multiplier / 100.0) * 100)
        ded_high = int(round(k_views * cpm_high * multiplier / 100.0) * 100)
        if currency == "$":
            ded_low = int(round(k_views * cpm_low * multiplier / 10.0) * 10)
            ded_mid = int(round(k_views * cpm_mid * multiplier / 10.0) * 10)
            ded_high = int(round(k_views * cpm_high * multiplier / 10.0) * 10)
        rate_card = {
            "currency": currency,
            "niche_category": niche_key,
            "cpm_benchmark_range": f"{currency}{cpm_low}–{currency}{cpm_high}",
            "multiplier_applied": multiplier,
            "pricing_basis": "market_benchmark_assumption_on_real_median_views",
            "dedicated_video_low": ded_low,
            "dedicated_video_mid": ded_mid,
            "dedicated_video_high": ded_high,
            "integrated_mention_mid": int(round(ded_mid * 0.55)),
            "shorts_or_reel_mid": int(round(ded_mid * 0.40)),
            "bundle_package_mid": int(round(ded_mid * 1.35)),
        }

    peer_rows = []
    for p in peers or []:
        pf, pfs, pv, pvs, pr = _resolve_creator_metrics(p)
        peer_rows.append({
            "handle": p.get("handle"),
            "display_name": p.get("display_name") or p.get("handle"),
            "platform": p.get("platform") or platform,
            "followers": pf,
            "followers_source": pfs,
            "avg_views": pv,
            "views_source": pvs,
            "view_to_follower_ratio": pr,
        })

    proof_checklist = []
    if views_source == "missing_needs_screenshot":
        proof_checklist.append("Attach screenshot of last 10–15 posts median views from YouTube Studio / IG Insights.")
    if core_audience_pct is None:
        proof_checklist.append("Add Top Cities & Country % screenshot — 65%+ Tier-1/target market audience unlocks +15–20% higher CPM.")
    if retention_pct is None:
        proof_checklist.append("Add Average View Duration / Retention % screenshot (45%+ retention proves real watch depth).")
    proof_checklist.append("Include 1 past brand click/promo-code conversion proof in your Media Kit to justify high-band pricing.")

    return {
        "creator": {
            "handle": creator.get("handle"),
            "display_name": creator.get("display_name") or creator.get("handle"),
            "platform": platform,
            "followers": followers,
            "followers_source": followers_source,
            "avg_views": avg_views,
            "views_source": views_source,
            "view_to_follower_ratio": ratio,
            "health_tier": health_tier,
            "health_summary": health_summary,
            "sample_videos": creator.get("sample_videos") or [],
            "bio_or_description": creator.get("bio_or_description") or "",
        },
        "rate_card": rate_card,
        "peer_benchmarks": peer_rows,
        "sponsor_leads": sponsor_leads or [],
        "media_kit_checklist": proof_checklist,
    }


INFLUENCER_CATEGORY_META: dict[str, dict] = {
    "tech": {
        "label": "Tech & Gaming",
        "default_product": "Gaming Earbuds",
        "default_audience": "18-30 Indian gamers, tech enthusiasts, PC & smartphone buyers",
        "youtube": [
            ("@VenomsTech", "Venom's Tech", "Mid-Tier", 180000, "Deep PC, laptop & audio hardware reviews with high buyer intent"),
            ("@GyanTherapy", "Gyan Therapy", "Mid-Tier", 220000, "Honest gadget & smartphone testing trusted by Indian buyers"),
            ("@TechBurner", "Tech Burner", "Macro", 550000, "Mass-market consumer tech & unboxings with huge reach"),
            ("@Beebom", "Beebom", "Macro", 380000, "Structured tech explainers, apps, and accessory roundups"),
            ("@TechnoRuhez", "Techno Ruhez", "Macro", 320000, "Daily tech news, smartphone comparisons, and budget picks"),
            ("@TrakinTech", "Trakin Tech", "Macro", 480000, "High-volume Indian smartphone & consumer electronics channel"),
            ("@Geekyranjit", "Geekyranjit", "Mid-Tier", 240000, "No-nonsense long-term hardware & audio reviews"),
            ("@C4ETech", "C4ETech", "Mid-Tier", 190000, "Detailed specs breakdown and camera/audio comparisons"),
            ("@TechBar", "TechBar", "Mid-Tier", 260000, "Crisp consumer tech & lifestyle gadget storytelling"),
            ("@GuptaInformationSystems", "Gupta Information Systems", "Micro", 110000, "High-engagement budget tech & peripheral reviews"),
        ],
        "instagram": [
            ("@techburner", "Shlok Srivastava", "Macro", 450000, "High-energy tech reels with strong youth recall"),
            ("@venomstech", "Venom's Tech", "Mid-Tier", 140000, "Gaming gear & desk setup reels"),
            ("@gyantherapy", "Gyan Therapy", "Mid-Tier", 160000, "Short-form gadget & audio tests"),
            ("@techbar", "Sanchit Shokeen", "Mid-Tier", 190000, "Clean aesthetic tech reels & comparisons"),
            ("@beebomco", "Beebom", "Mid-Tier", 210000, "Quick tech tips & trending hardware reels"),
            ("@trakintech", "Arun Prabhudesai", "Macro", 320000, "Mass consumer electronics & launch coverage"),
            ("@technoruhez", "Ruhez Amrelia", "Mid-Tier", 180000, "Smartphone & accessory short reviews"),
            ("@igyaan", "iGyaan", "Mid-Tier", 150000, "Consumer tech & lifestyle hardware"),
            ("@techwiser", "TechWiser", "Mid-Tier", 170000, "Practical software, AI & gadget reels"),
            ("@gadgetstouse", "GadgetsToUse", "Micro", 95000, "How-to & budget gadget recommendations"),
        ],
    },
    "finance": {
        "label": "Finance & Investing",
        "default_product": "Zero-Brokerage Investing App",
        "default_audience": "22-38 salaried professionals, retail investors, personal finance learners in India",
        "youtube": [
            ("@LabourLawAdvisor", "Labour Law Advisor", "Macro", 350000, "High-trust personal finance, tax & compliance explainers"),
            ("@PranjalKamra", "Pranjal Kamra", "Macro", 320000, "Long-term stock investing & mutual fund education"),
            ("@warikoo", "Ankur Warikoo", "Macro", 450000, "Broad personal finance & career money habits"),
            ("@CARachanaRanade", "CA Rachana Ranade", "Macro", 380000, "Stock market fundamentals & beginner investor audience"),
            ("@SharanHegde", "Finance With Sharan", "Macro", 400000, "Engaging personal finance reels & tax hacks"),
            ("@AkshatZayn", "Akshat Shrivastava", "Mid-Tier", 280000, "Macro investing, wealth building & fintech tools"),
            ("@assetYogi", "Asset Yogi", "Mid-Tier", 220000, "Real estate, mutual funds & practical money guides"),
            ("@PushkarRajThakurOfficial", "Pushkar Raj Thakur", "Macro", 340000, "Trading & financial literacy mass audience"),
            ("@neerajjoshi", "Neeraj Joshi", "Micro", 120000, "Actionable mutual fund & SIP comparisons"),
            ("@Bekifaayati", "Bekifaayati", "Micro", 110000, "Frugal living, credit cards & smart personal finance"),
        ],
        "instagram": [
            ("@financewithsharan", "Sharan Hegde", "Macro", 420000, "Viral personal finance & credit card reels"),
            ("@ankurwarikoo", "Ankur Warikoo", "Macro", 400000, "Money mindset & investing basics"),
            ("@ca_rachanaranade", "CA Rachana Ranade", "Mid-Tier", 240000, "Stock market & financial literacy"),
            ("@pranjalkamra", "Pranjal Kamra", "Mid-Tier", 200000, "Value investing & portfolio discipline"),
            ("@bekifaayati", "Bekifaayati", "Mid-Tier", 180000, "Personal finance, UPI & savings tips"),
            ("@finology_official", "Finology", "Micro", 110000, "Clean fintech & market explainers"),
            ("@labourlawadvisor", "Labour Law Advisor", "Mid-Tier", 220000, "Tax, PF & consumer rights reels"),
            ("@neha_nagar", "Neha Nagar", "Mid-Tier", 190000, "Tax saving & wealth management for millennials"),
            ("@anushka_rathod", "Anushka Rathod", "Mid-Tier", 210000, "Fintech, macro & smart money reels"),
            ("@sayali_rai", "Sayali Rai", "Micro", 95000, "Beginner personal finance & budgeting"),
        ],
    },
    "beauty": {
        "label": "Beauty & Skincare",
        "default_product": "Vitamin C + Niacinamide Serum",
        "default_audience": "18-34 Indian women & men interested in skincare routines, clean beauty, and dermatology-backed products",
        "youtube": [
            ("@JovitaGeorge", "Jovita George", "Mid-Tier", 190000, "Honest skincare & makeup reviews for Indian skin tones"),
            ("@ShreyaJain", "Shreya Jain", "Mid-Tier", 210000, "Long-standing Indian beauty & skincare authority"),
            ("@MalvikaSitlani", "Malvika Sitlani", "Mid-Tier", 230000, "Makeup tutorials & premium skincare hauls"),
            ("@Corallista", "Corallista", "Micro", 110000, "Ingredient-focused beauty & skincare testing"),
            ("@DebasreeBanerjee", "Debasree Banerjee", "Micro", 120000, "Editorial beauty & everyday skincare routines"),
            ("@AashnaHegde", "Aashna Hegde", "Mid-Tier", 220000, "Gen-Z beauty, lifestyle & product favourites"),
            ("@DrAnchal", "Dr. Anchal Panth", "Mid-Tier", 200000, "Dermatologist-led skincare science with high trust"),
            ("@SejalKumar", "Sejal Kumar", "Mid-Tier", 210000, "Lifestyle, beauty & self-care routines"),
            ("@PrakritiSingh", "Prakriti Singh", "Micro", 115000, "Wear-test makeup & affordable skincare picks"),
            ("@MridulSharma", "Mridul Sharma", "Mid-Tier", 230000, "High-engagement beauty, wellness & lifestyle vlogs"),
        ],
        "instagram": [
            ("@jovitag", "Jovita George", "Mid-Tier", 170000, "Skincare & makeup reels for Indian skin"),
            ("@shreyajain26", "Shreya Jain", "Mid-Tier", 180000, "Beauty testing & product breakdowns"),
            ("@dr.anchal.md", "Dr. Anchal Panth", "Mid-Tier", 210000, "Clinical dermatology & ingredient trust"),
            ("@tarini_peshawaria", "Tarini Peshawaria", "Mid-Tier", 190000, "Viral skincare routine & barrier repair reels"),
            ("@rubina_g", "Rubina Guleria", "Micro", 95000, "Clean beauty & glass-skin routines"),
            ("@mridul_sharmaa", "Mridul Sharma", "Mid-Tier", 220000, "Gen-Z beauty & lifestyle favourites"),
            ("@corallistablog", "Corallista", "Micro", 90000, "Swatch & skincare formulation reviews"),
            ("@komal_basith", "Komal Basith", "Micro", 105000, "Beauty editor picks & honest skincare"),
            ("@ria_daswani", "Ria Daswani", "Micro", 85000, "Acne-safe & budget skincare testing"),
            ("@aashnahegde", "Aashna Hegde", "Mid-Tier", 200000, "High-reach beauty & fashion reels"),
        ],
    },
    "fitness": {
        "label": "Fitness & Health",
        "default_product": "Whey Protein Isolate",
        "default_audience": "18-35 gym-goers, runners, and health-conscious Indians looking for clean nutrition",
        "youtube": [
            ("@FitTuber", "Fit Tuber", "Macro", 380000, "Mass-appeal clean nutrition & ingredient label breakdowns"),
            ("@YatinderSinghOfficial", "Yatinder Singh", "Mid-Tier", 240000, "Dedicated bodybuilding & workout form authority"),
            ("@JeetSelalAesthetics", "Jeet Selal", "Macro", 300000, "Science-backed training & supplement education"),
            ("@RohitKhatriFitness", "Rohit Khatri", "Macro", 320000, "High-volume fitness & diet transformation content"),
            ("@GauravTaneja", "Flying Beast", "Macro", 450000, "Mainstream fitness, family & lifestyle reach"),
            ("@SaketGokhale", "Saket Gokhale", "Mid-Tier", 220000, "High-retention aesthetic physique & gym vlogs"),
            ("@BeerBiceps", "BeerBiceps", "Macro", 420000, "Fitness, wellness & self-improvement audience"),
            ("@AbhinavMahajan", "Abhinav Mahajan", "Micro", 110000, "Practical fat-loss & nutrition coaching"),
            ("@GuruMannFitness", "Guru Mann", "Mid-Tier", 230000, "Structured diet plans & supplement guides"),
            ("@GunjanShouts", "Gunjan Shouts", "Mid-Tier", 180000, "Home workouts & sustainable women's fitness"),
        ],
        "instagram": [
            ("@saketgokhale", "Saket Gokhale", "Mid-Tier", 220000, "High-engagement gym & aesthetic fitness reels"),
            ("@fittuber", "Vivek Mittal", "Macro", 310000, "Ingredient checks & healthy swaps"),
            ("@yatindersingh_official", "Yatinder Singh", "Mid-Tier", 210000, "Strength training & nutrition discipline"),
            ("@jeetselal", "Jeet Selal", "Mid-Tier", 230000, "Evidence-based fitness & supplement reels"),
            ("@gunjanshouts", "Gunjan Taneja", "Mid-Tier", 170000, "Sustainable fitness & healthy recipes"),
            ("@yasminkarachiwala", "Yasmin Karachiwala", "Mid-Tier", 200000, "Pilates & celebrity wellness authority"),
            ("@rohitkhatrifitness", "Rohit Khatri", "Mid-Tier", 210000, "Daily workout & protein tips"),
            ("@abhinavfit", "Abhinav Mahajan", "Micro", 95000, "Calorie & macro-friendly Indian meals"),
            ("@namratapurohit", "Namrata Purohit", "Mid-Tier", 160000, "Mobility, pilates & active lifestyle"),
            ("@ranveerallahbadia", "Ranveer Allahbadia", "Macro", 360000, "Wellness, biohacking & fitness"),
        ],
    },
    "food": {
        "label": "Food & Cooking",
        "default_product": "Cold-Pressed Olive Oil & Air Fryer",
        "default_audience": "22-45 home cooks, foodies, and urban families across India",
        "youtube": [
            ("@KabitasKitchen", "Kabita's Kitchen", "Macro", 360000, "Massive Indian home-cooking trust & everyday recipes"),
            ("@RanveerBrar", "Chef Ranveer Brar", "Macro", 420000, "Premium culinary storytelling & kitchen brand fit"),
            ("@YourFoodLab", "Your Food Lab", "Macro", 400000, "High-production recipes with strong urban buyer match"),
            ("@Kunalkapur", "Chef Kunal Kapur", "Mid-Tier", 260000, "Authentic Indian cooking & appliance integration"),
            ("@bharatzkitchenHINDI", "bharatzkitchen HINDI", "Macro", 340000, "Science-of-cooking approach with loyal home cooks"),
            ("@HebbarsKitchen", "Hebbar's Kitchen", "Macro", 350000, "Fast, visual vegetarian recipes with huge saves"),
            ("@NishaMadhulika", "Nisha Madhulika", "Macro", 330000, "Family kitchen staple across Tier-1 & Tier-2 India"),
            ("@sanjeevkapoorkhazana", "Sanjeev Kapoor Khazana", "Macro", 320000, "Household culinary authority"),
            ("@VillageCookingChannel", "Village Cooking Channel", "Macro", 480000, "Massive viral reach for broad FMCG awareness"),
            ("@CookWithParul", "Cook With Parul", "Mid-Tier", 210000, "Quick everyday snacks & kitchen hacks"),
        ],
        "instagram": [
            ("@sanjyotkeer", "Sanjyot Keer (Your Food Lab)", "Macro", 350000, "Viral high-craft recipe reels"),
            ("@ranveer.brar", "Ranveer Brar", "Macro", 360000, "Culinary storytelling & cookware"),
            ("@chefkunal", "Kunal Kapur", "Mid-Tier", 230000, "Quick recipes & kitchen tips"),
            ("@salonikukreja", "Saloni Kukreja", "Mid-Tier", 190000, "Modern dessert & cafe-style home recipes"),
            ("@bakewithshivesh", "Shivesh Bhatia", "Mid-Tier", 220000, "High-save baking & dessert reels"),
            ("@kabitaskitchen", "Kabita Singh", "Mid-Tier", 210000, "Everyday Indian home recipes"),
            ("@hebbars.kitchen", "Hebbar's Kitchen", "Mid-Tier", 240000, "Short step-by-step veg reels"),
            ("@natashamadhvani", "Natasha Madhvani", "Micro", 95000, "Healthy bowls & urban kitchen"),
            ("@masterchefpankajbhadouria", "Pankaj Bhadouria", "Mid-Tier", 170000, "Family recipes & appliance demos"),
            ("@passionateaboutbaking", "Deeba Rajpal", "Micro", 105000, "Artisanal baking & ingredient styling"),
        ],
    },
    "fashion": {
        "label": "Fashion & Lifestyle",
        "default_product": "Everyday Minimalist Sneakers",
        "default_audience": "18-32 urban Gen-Z and millennial style shoppers in metro India",
        "youtube": [
            ("@KomalPandey", "Komal Pandey", "Mid-Tier", 260000, "High-impact fashion styling & editorial reels"),
            ("@SejalKumar", "Sejal Kumar", "Mid-Tier", 220000, "Relatable everyday fashion, hauls & lifestyle"),
            ("@KritikaKhurana", "That Boho Girl", "Mid-Tier", 230000, "Mass-appeal styling & seasonal lookbooks"),
            ("@BeerBiceps", "Ranveer Allahbadia", "Macro", 360000, "Men's grooming, lifestyle & mindset"),
            ("@BeYourBest", "BeYourBest", "Mid-Tier", 190000, "Men's grooming, wardrobe & sneaker guides"),
            ("@FormalEdit", "Formal Edit", "Micro", 110000, "Men's smart-casual styling & footwear reviews"),
            ("@AashnaShroff", "Aashna Shroff", "Mid-Tier", 210000, "Premium fashion & travel lifestyle"),
            ("@MasoomMinawala", "Masoom Minawala", "Mid-Tier", 240000, "Luxury & Indian designer fashion"),
            ("@TheFormalEdit", "The Formal Edit", "Micro", 105000, "Affordable men's wardrobe essentials"),
            ("@SukhmaniGambhir", "Sukhmani Gambhir", "Micro", 95000, "Curated streetwear & everyday outfits"),
        ],
        "instagram": [
            ("@komalpandeyofficial", "Komal Pandey", "Macro", 340000, "Editorial fashion & high-save styling reels"),
            ("@kushakapila", "Kusha Kapila", "Macro", 380000, "Lifestyle, fashion & comedy reach"),
            ("@thatbohogirl", "Kritika Khurana", "Mid-Tier", 250000, "Outfit transitions & brand collabs"),
            ("@dollysingh", "Dolly Singh", "Mid-Tier", 240000, "Relatable lifestyle & fashion storytelling"),
            ("@siddharth93batra", "Siddharth Batra", "Mid-Tier", 190000, "Men's fashion & grooming reels"),
            ("@sanket_mehta", "Sanket Mehta", "Mid-Tier", 200000, "Gen-Z streetwear & sneaker styling"),
            ("@masoomminawala", "Masoom Minawala", "Mid-Tier", 230000, "Luxury & global Indian fashion"),
            ("@aashnashroff", "Aashna Shroff", "Mid-Tier", 210000, "Fashion, beauty & travel"),
            ("@juhigodambe", "Juhi Godambe", "Mid-Tier", 180000, "Clean aesthetic outfit & accessory reels"),
            ("@sukhmanigambhir", "Sukhmani Gambhir", "Micro", 95000, "Everyday wearable style & hauls"),
        ],
    },
    "education": {
        "label": "Education & Career",
        "default_product": "AI & Full-Stack Upskilling Cohort",
        "default_audience": "18-28 college students, freshers, and early-career software & product professionals",
        "youtube": [
            ("@ApnaCollegeOfficial", "Apna College", "Macro", 340000, "Massive student & coding placement audience"),
            ("@CodeWithHarry", "CodeWithHarry", "Macro", 320000, "High-trust programming tutorials & dev tools"),
            ("@takeUforward", "Striver (takeUforward)", "Mid-Tier", 210000, "Top DSA & software engineering career intent"),
            ("@harkirat1", "Harkirat Singh", "Mid-Tier", 190000, "Full-stack, open source & high-intent tech cohort"),
            ("@IshanSharma7390", "Ishan Sharma", "Mid-Tier", 220000, "College career, AI tools & freelancing"),
            ("@KunalKushwaha", "Kunal Kushwaha", "Mid-Tier", 170000, "DevOps, cloud & developer community"),
            ("@PiyushGargDev", "Piyush Garg", "Micro", 110000, "Practical full-stack & system design tutorials"),
            ("@ChaiAurCode", "Hitesh Choudhary (Chai aur Code)", "Mid-Tier", 180000, "Engaging Hindi/English coding & career prep"),
            ("@anshmehra", "Ansh Mehra", "Micro", 105000, "UI/UX design, AI workflows & portfolio prep"),
            ("@ezSnippet", "Neeraj Walia (ezSnippet)", "Mid-Tier", 175000, "Viral coding reels & developer humor"),
        ],
        "instagram": [
            ("@ezsnippet", "Neeraj Walia", "Mid-Tier", 200000, "Viral developer reels & tech career reach"),
            ("@shradhakhapra", "Shradha Khapra", "Mid-Tier", 220000, "Student & coding placement audience"),
            ("@codewithharry", "Harry", "Mid-Tier", 180000, "Programming tips & dev tools"),
            ("@anshmehra.in", "Ansh Mehra", "Micro", 100000, "AI tools, UX & career storytelling"),
            ("@ishansharma7390", "Ishan Sharma", "Mid-Tier", 190000, "AI, startups & college side-hustles"),
            ("@harkirat.singh", "Harkirat Singh", "Micro", 110000, "Full-stack & engineering cohorts"),
            ("@piyushgarg_dev", "Piyush Garg", "Micro", 90000, "Backend & cloud dev reels"),
            ("@hiteshchoudharyofficial", "Hitesh Choudhary", "Micro", 115000, "Practical coding & tech education"),
            ("@kunal_kushwaha", "Kunal Kushwaha", "Micro", 85000, "Open source & DevOps career"),
            ("@striver_79", "Raj Vikramaditya (Striver)", "Micro", 120000, "SDE interview prep & placement"),
        ],
    },
    "business": {
        "label": "Business & Startups",
        "default_product": "B2B SaaS CRM & WhatsApp Automation",
        "default_audience": "24-45 startup founders, D2C operators, agency owners, and SMB decision-makers in India",
        "youtube": [
            ("@ThinkSchool", "Think School", "Macro", 340000, "Deep Indian business & D2C case studies"),
            ("@RajShamani", "Raj Shamani", "Macro", 420000, "Founder podcasts, entrepreneurship & brand building"),
            ("@NikhilKamath", "Nikhil Kamath", "Macro", 480000, "High-caliber founder & investor conversations"),
            ("@AevyTV", "Aevy TV", "Mid-Tier", 220000, "Sharp business, creator economy & media breakdowns"),
            ("@BackstageWithMillionaires", "Backstage with Millionaires", "Mid-Tier", 180000, "Indian startup ecosystem & founder stories"),
            ("@JayKapoor", "Jay Kapoor", "Mid-Tier", 170000, "D2C, consumer brands & growth marketing"),
            ("@VarunMayya", "Varun Mayya", "Mid-Tier", 210000, "AI, tech startups & product building"),
            ("@LabourLawAdvisor", "Labour Law Advisor", "Macro", 320000, "SMB compliance, GST & business finance"),
            ("@AdityaSaini", "Aditya Saini", "Micro", 95000, "Marketing & business breakdowns"),
            ("@GrowthSchool", "GrowthSchool", "Micro", 110000, "Performance marketing, AI & SaaS workflows"),
        ],
        "instagram": [
            ("@rajshamani", "Raj Shamani", "Macro", 380000, "Founder mindset & business clips"),
            ("@thinkschool", "Ganeshprasad S", "Mid-Tier", 230000, "Business case study reels"),
            ("@varunmayya", "Varun Mayya", "Mid-Tier", 210000, "AI, SaaS & startup execution"),
            ("@jaykapoor24", "Jay Kapoor", "Mid-Tier", 160000, "D2C growth & marketing reels"),
            ("@aevytv", "Aevy TV", "Mid-Tier", 180000, "Business & creator economy"),
            ("@vaibhavsisinty", "Vaibhav Sisinty", "Mid-Tier", 175000, "LinkedIn, AI & B2B growth"),
            ("@ananya_narang", "Ananya Narang", "Micro", 95000, "Startup & brand storytelling"),
            ("@nikhil.kamath", "Nikhil Kamath", "Macro", 350000, "Founders & capital insights"),
            ("@sanjeev_bikhchandani", "Indian Startup Digest", "Micro", 85000, "Startup news & funding"),
            ("@growthschool", "GrowthSchool", "Micro", 105000, "AI & marketing playbooks"),
        ],
    },
}


def _normalize_handle_key(handle: str) -> str:
    return (handle or "").strip().lstrip("@").lower()


def discover_category_creators(
    category: str,
    platform: str = "youtube",
    live_search_items: list[dict] | None = None,
    limit: int = 10,
) -> dict:
    """Return top 10 creators for a selected category, merging live search discoveries with the curated category index."""
    cat_key = (category or "tech").strip().lower()
    if cat_key not in INFLUENCER_CATEGORY_META:
        # Match partial keywords if user typed a custom category
        for k, meta in INFLUENCER_CATEGORY_META.items():
            if k in cat_key or cat_key in meta["label"].lower():
                cat_key = k
                break
        else:
            cat_key = "tech"

    meta = INFLUENCER_CATEGORY_META[cat_key]
    plat = "instagram" if (platform or "").strip().lower() == "instagram" else "youtube"
    entries = meta.get(plat, meta["youtube"])

    creators: list[dict] = []
    seen: set[str] = set()

    # 1. Merge any live-discovered handles from Scrapingdog search first
    for item in live_search_items or []:
        raw_handle = (item.get("handle") or "").strip()
        if not raw_handle:
            continue
        key = _normalize_handle_key(raw_handle)
        if not key or key in seen:
            continue
        seen.add(key)
        norm_handle = f"@{key}"
        creators.append({
            "rank_hint": len(creators) + 1,
            "handle": norm_handle,
            "display_name": item.get("display_name") or norm_handle,
            "platform": plat,
            "category": meta["label"],
            "tier": item.get("tier") or "Live Match",
            "estimated_fee": None,
            "why_shortlisted": item.get("why_shortlisted") or f"Live {meta['label']} creator match",
            "discovery_source": "live_search",
            "profile_url": item.get("profile_url"),
        })
        if len(creators) >= limit:
            break

    # 2. Fill up to `limit` (10) from curated category directory
    for handle, display_name, tier, est_fee, why in entries:
        if len(creators) >= limit:
            break
        key = _normalize_handle_key(handle)
        if key in seen:
            continue
        seen.add(key)
        default_url = (
            f"https://www.instagram.com/{key}/"
            if plat == "instagram"
            else f"https://www.youtube.com/{handle}"
        )
        creators.append({
            "rank_hint": len(creators) + 1,
            "handle": handle,
            "display_name": display_name,
            "platform": plat,
            "category": meta["label"],
            "tier": tier,
            "estimated_fee": None,
            "why_shortlisted": why,
            "discovery_source": "category_directory",
            "profile_url": default_url,
        })

    return {
        "category_key": cat_key,
        "category_label": meta["label"],
        "platform": plat,
        "default_product": meta["default_product"],
        "default_audience": meta["default_audience"],
        "total_found": len(creators),
        "creators": creators[:limit],
        "available_categories": [
            {"key": k, "label": v["label"], "default_product": v["default_product"], "default_audience": v["default_audience"]}
            for k, v in INFLUENCER_CATEGORY_META.items()
        ],
    }


_BUYER_INTENT_RE = re.compile(
    r"\b(price|link|buy|buying|bought|worth|kaha|kitne|cost|discount|code|coupon|amazon|flipkart|order|recommend|better than|vs|compare|quality|battery|review|use kar|lounge|lelu|lena chahiye)\b",
    re.IGNORECASE,
)
_SPAM_BOT_RE = re.compile(
    r"(telegram|whatsapp|dm me|sub4sub|sub 4 sub|check my channel|free money|crypto|forex|earn \$|click here|http://|https://)",
    re.IGNORECASE,
)
_GENERIC_LOW_EFFORT = {"first", "1st", "nice", "good", "op", "wow", "best", "love", "super", "osm", "cool", "fire", "hi", "hello"}


def compute_truth_engagement(
    video_stats: dict | None,
    comments: list[dict] | None,
    *,
    handle: str | None = None,
    video_url: str | None = None,
) -> dict:
    """Audit real vs bot/passive engagement from live YouTube video stats and comments."""
    vs = video_stats or {}
    views = parse_compact_metric(vs.get("views"))
    likes = parse_compact_metric(vs.get("likes"))
    comment_count = parse_compact_metric(vs.get("comment_count"))

    eng_rate_pct = None
    like_ratio_pct = None
    comment_ratio_pct = None
    if views and views > 0:
        if likes is not None:
            like_ratio_pct = round((likes / views) * 100.0, 2)
        if comment_count is not None:
            comment_ratio_pct = round((comment_count / views) * 100.0, 3)
        if likes is not None or comment_count is not None:
            eng_rate_pct = round((((likes or 0) + (comment_count or 0)) / views) * 100.0, 2)

    clean_comments = [c for c in (comments or []) if isinstance(c, dict) and (c.get("text") or "").strip()]
    total_sampled = len(clean_comments)

    seen_norm: dict[str, int] = {}
    for c in clean_comments:
        norm = re.sub(r"\s+", " ", c["text"].strip().lower())
        seen_norm[norm] = seen_norm.get(norm, 0) + 1

    buyer_intent_hits: list[dict] = []
    spam_hits: list[dict] = []
    genuine_count = 0

    for c in clean_comments:
        txt = c["text"].strip()
        norm = re.sub(r"\s+", " ", txt.lower())
        words = re.findall(r"[a-zA-Z0-9]+", txt)
        is_dup = seen_norm.get(norm, 0) > 1
        is_spam = bool(_SPAM_BOT_RE.search(txt)) or is_dup or (len(words) <= 1 and norm in _GENERIC_LOW_EFFORT) or len(words) == 0

        if is_spam:
            spam_hits.append({"author": c.get("author") or "User", "text": txt[:140]})
            continue

        has_intent = bool(_BUYER_INTENT_RE.search(txt)) or "?" in txt
        if has_intent:
            buyer_intent_hits.append({"author": c.get("author") or "User", "text": txt[:180]})

        if len(words) >= 4 or has_intent:
            genuine_count += 1

    if total_sampled == 0 and views is None:
        return {
            "handle": handle,
            "video_title": vs.get("title"),
            "video_url": video_url or vs.get("link"),
            "truth_score": None,
            "verdict": "Insufficient Data",
            "honesty_note": "Could not fetch live video metrics or comments. Provide a valid YouTube video URL or handle with public videos.",
            "metrics": {
                "views": None,
                "likes": None,
                "comment_count": None,
                "engagement_rate_pct": None,
                "like_to_view_pct": None,
                "comment_to_view_pct": None,
            },
            "comment_audit": {
                "sampled_count": 0,
                "genuine_discussion_pct": None,
                "buyer_intent_pct": None,
                "bot_spam_pct": None,
                "top_buyer_intent_comments": [],
                "flagged_spam_examples": [],
            },
        }

    genuine_pct = round((genuine_count / total_sampled) * 100.0, 1) if total_sampled > 0 else None
    buyer_intent_pct = round((len(buyer_intent_hits) / total_sampled) * 100.0, 1) if total_sampled > 0 else None
    bot_spam_pct = round((len(spam_hits) / total_sampled) * 100.0, 1) if total_sampled > 0 else None

    score = 0.0
    # 1. Engagement rate health (up to 35 pts; 4%+ total engagement or 3%+ likes is strong)
    if eng_rate_pct is not None:
        score += min(35.0, (eng_rate_pct / 4.5) * 35.0)
    elif like_ratio_pct is not None:
        score += min(30.0, (like_ratio_pct / 4.0) * 30.0)
    elif total_sampled > 0:
        score += 18.0  # baseline if only comments were returned

    # 2. Genuine human discussion (up to 40 pts)
    if genuine_pct is not None:
        score += min(40.0, (genuine_pct / 75.0) * 40.0)

    # 3. Buyer-intent comments (up to 25 pts; 15%+ buyer intent is very high)
    if buyer_intent_pct is not None:
        score += min(25.0, (buyer_intent_pct / 20.0) * 25.0)

    # 4. Bot/spam penalty
    if bot_spam_pct is not None and bot_spam_pct > 15.0:
        score -= min(30.0, (bot_spam_pct - 15.0) * 0.8)

    truth_score = max(0, min(100, int(round(score))))
    if truth_score >= 75:
        verdict = "Verified Organic Engagement"
    elif truth_score >= 55:
        verdict = "Healthy Real Engagement"
    elif truth_score >= 35:
        verdict = "Passive / Low-Depth Engagement"
    else:
        verdict = "Suspicious / Bot-Heavy Risk"

    notes = []
    if buyer_intent_pct is not None:
        notes.append(f"{buyer_intent_pct}% of sampled comments show real buyer intent or product questions.")
    if bot_spam_pct is not None and bot_spam_pct >= 25.0:
        notes.append(f"Warning: {bot_spam_pct}% of sampled comments look like low-effort/duplicate/bot spam.")
    if like_ratio_pct is not None and like_ratio_pct < 1.0 and views and views > 50_000:
        notes.append(f"Low like-to-view ratio ({like_ratio_pct}%) suggests passive or promoted views.")

    return {
        "handle": handle,
        "video_title": vs.get("title"),
        "video_url": video_url or vs.get("link"),
        "truth_score": truth_score,
        "verdict": verdict,
        "honesty_note": " ".join(notes) if notes else "Computed from live YouTube video stats and sampled public comments.",
        "metrics": {
            "views": views,
            "likes": likes,
            "comment_count": comment_count,
            "engagement_rate_pct": eng_rate_pct,
            "like_to_view_pct": like_ratio_pct,
            "comment_to_view_pct": comment_ratio_pct,
        },
        "comment_audit": {
            "sampled_count": total_sampled,
            "genuine_discussion_pct": genuine_pct,
            "buyer_intent_pct": buyer_intent_pct,
            "bot_spam_pct": bot_spam_pct,
            "top_buyer_intent_comments": buyer_intent_hits[:4],
            "flagged_spam_examples": spam_hits[:3],
        },
    }
