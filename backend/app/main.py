import asyncio
import hashlib
import hmac
import logging
import os
import re
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from .db import dumps, init_db, loads, transaction
from .intelligence import (
    COUNTRY_META, STOPWORDS, audit_creator_brand, build_personalization_context, classify_news_category,
    compute_ai_search_intelligence, compute_customer_pain_intelligence, compute_linkedin_intelligence,
    compute_signal_convergence, compute_truth_engagement, detect_research_intent, discover_category_creators, evaluate_influencers,
    generate_ripple_brief, meaningful_terms, parse_compact_metric, resolve_network_region, root_domain,
    synthesize_research, to_unified_signal,
)
from .scoring import freshness_score, rank_story
from .scrapingdog import CAPABILITY_REGISTRY, PROVIDERS, ProviderError, extract_asin, request_params, search, search_with_meta
from .serpapi import YAHOO_ENDPOINT, search_yahoo, yahoo_params

_ORIGINAL_SEARCH = search
logger = logging.getLogger("botherhub")


def now():
    return datetime.now(timezone.utc).isoformat()


def uid(prefix):
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def stable_hash(*parts):
    return hashlib.sha256("|".join(str(x or "") for x in parts).encode()).hexdigest()


def canonical_url(value):
    try:
        p = urlparse(value)
        if p.scheme not in ("http", "https") or not p.hostname:
            return ""
        host = p.hostname.lower().removeprefix("www.")
        path = p.path.rstrip("/")
        return f"{host}{path}"
    except Exception:
        return ""


def clean_text(value, limit=3000):
    return re.sub(r"<[^>]*>", " ", str(value or "")).replace("\n", " ").strip()[:limit]


class ProfileCreate(BaseModel):
    guest: bool = False
    label: str = Field(min_length=1, max_length=80)
    profile_type: str = Field(default="business", pattern="^(business|individual)$")
    objective: str = Field(default="business", pattern="^(business|trend|news|product)$")
    country: str = Field(default="in", min_length=2, max_length=7)
    language: str = Field(default="en", min_length=2, max_length=5)
    interests: list[str] = Field(default_factory=list, max_length=20)
    entities: list[str] = Field(default_factory=list, max_length=20)


class ProfileUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    profile_type: str | None = Field(default=None, pattern="^(business|individual)$")
    objective: str | None = Field(default=None, pattern="^(business|trend|news|product)$")
    country: str | None = Field(default=None, min_length=2, max_length=7)
    language: str | None = Field(default=None, min_length=2, max_length=5)
    interests: list[str] | None = Field(default=None, max_length=20)
    entities: list[str] | None = Field(default=None, max_length=20)


class WatchCreate(BaseModel):
    profile_id: str
    label: str = Field(min_length=1, max_length=120)
    objective: str = Field(default="business", pattern="^(business|trend|news|product)$")
    anchor_type: str = Field(pattern="^(company|product|geo)$")
    anchor: str = Field(min_length=2, max_length=200)
    topic: str | None = Field(default=None, max_length=160)
    country: str = Field(default="in", min_length=2, max_length=2)
    language: str = Field(default="en", min_length=2, max_length=5)
    sources: list[str] = Field(default_factory=lambda: ["google_search", "google_news"], max_length=4)
    condition: dict | None = None

    @field_validator("sources")
    @classmethod
    def supported_sources(cls, value):
        allowed = set(PROVIDERS)
        if not value or len(set(value)) != len(value) or not set(value) <= allowed:
            raise ValueError("Sources must be unique supported adapters")
        return value

    @field_validator("topic")
    @classmethod
    def geo_needs_topic(cls, value, info):
        if info.data.get("anchor_type") == "geo" and not value:
            raise ValueError("A geographic watch needs a topic/entity")
        return value


class PlanCreate(WatchCreate):
    pass


class ScanCreate(BaseModel):
    profile_id: str
    watch_ids: list[str] | None = Field(default=None, max_length=6)
    mode: str = Field(default="live", pattern="^(live|seeded)$")


class ResearchCreate(BaseModel):
    profile_id: str
    query: str = Field(min_length=2, max_length=200)
    mode: str = Field(default="web", pattern="^(web|news|trends|products|jobs|keywords|seo|local|business|ai_search|company_intel|convergence|patents|finance)$")
    engines: list[str] | None = Field(default=None, min_length=1, max_length=6)
    target_country: str | None = Field(default=None, min_length=2, max_length=8)

    @field_validator("query")
    @classmethod
    def trim_query(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Enter at least two characters")
        return value

    @field_validator("engines")
    @classmethod
    def supported_engines(cls, value):
        allowed = set(PROVIDERS) | {"yahoo_search"}
        if value is not None and (len(set(value)) != len(value) or not set(value) <= allowed):
            raise ValueError("Choose unique supported research engines")
        return value


class FeedbackCreate(BaseModel):
    profile_id: str
    action: str = Field(pattern="^(relevant|irrelevant|save|done|snooze)$")
    note: str | None = Field(default=None, max_length=300)


GUEST_RETENTION = timedelta(days=14)


def purge_expired_guests(db):
    cutoff = (datetime.now(timezone.utc) - GUEST_RETENTION).isoformat()
    db.execute("""DELETE FROM profiles WHERE id IN (
        SELECT profile_id FROM guest_sessions WHERE last_active_at <= ?
    )""", (cutoff,))


def clean_guest_sessions():
    with transaction() as db:
        purge_expired_guests(db)


async def schedule_guest_cleanup():
    while True:
        await asyncio.sleep(3600)
        try:
            await asyncio.to_thread(clean_guest_sessions)
        except Exception:
            logger.exception("Guest session cleanup failed")


@asynccontextmanager
async def lifespan(_app):
    init_db()
    clean_guest_sessions()
    cleanup = asyncio.create_task(schedule_guest_cleanup())
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup


app = FastAPI(title="BotherHub API", version="0.1.0", lifespan=lifespan)
logger = logging.getLogger("botherhub")
origins = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])


def rowdict(row):
    return dict(row) if row else None


def profile_out(row):
    d = rowdict(row)
    d["preferences"] = loads(d.pop("preferences_json"), {})
    return d


def watch_out(row):
    d = rowdict(row)
    d["sources"] = loads(d.pop("sources_json"), [])
    d["condition"] = loads(d.pop("condition_json"), None)
    d["active"] = bool(d["active"])
    return d


def query_for(watch):
    anchor_type, anchor = watch["anchor_type"], watch["anchor"].strip()
    topic = (watch.get("topic") or "").strip()
    if anchor_type == "geo":
        if not topic:
            raise HTTPException(422, "Geographic searches need a topic")
        return f'"{topic}" {anchor}'
    if anchor_type == "product":
        return f'"{anchor}" {topic}'.strip()
    return f'"{anchor}" {topic}'.strip()


def query_for_adapter(watch, adapter):
    if adapter == "google_trends":
        if watch["anchor_type"] == "geo":
            return (watch.get("topic") or "").strip()
        return " ".join(filter(None, [watch["anchor"].strip(), (watch.get("topic") or "").strip()]))
    return query_for(watch)


def demo_results(watch, adapter):
    q = query_for(watch)
    anchor = watch["anchor"]
    if adapter == "amazon_product":
        asin = extract_asin(anchor) or "B0DEMO1234"
        return [{"title": f"SEEDED sample product {asin}", "asin": asin, "price": "₹2,499.00", "price_symbol": "₹", "availability_status": "In Stock"}]
    return [
        {"title": f"{anchor}: product update and market signals", "link": f"https://www.example.com/{stable_hash(anchor)[:8]}",
         "snippet": f"Seeded demonstration result for {q}. This is synthetic content, not live web evidence.", "source": "SEEDED fixture", "date": None}
    ]


def parse_money(value, symbol=None):
    raw = str(value or "")
    match = re.search(r"([-+]?\d[\d,]*(?:\.\d{1,2})?)", raw)
    if not match:
        return None, None
    amount = round(float(match.group(1).replace(",", "")) * 100)
    sign = symbol or (re.search(r"[₹$£€]", raw).group(0) if re.search(r"[₹$£€]", raw) else None)
    return amount, {"₹": "INR", "$": "USD", "£": "GBP", "€": "EUR"}.get(sign)


def display_money(minor, currency):
    if minor is None:
        return "unknown price"
    symbol = {"INR": "₹", "USD": "$", "GBP": "£", "EUR": "€"}.get(currency, f"{currency or ''} ")
    return f"{symbol}{minor / 100:,.2f}"


def _normalize_availability(raw: str | None) -> str:
    txt = clean_text(raw, 120).lower()
    if not txt:
        return "unknown"
    if any(x in txt for x in ("out of stock", "unavailable", "temporarily out", "sold out", "not available")):
        return "out_of_stock"
    if any(x in txt for x in ("left in stock", "low stock", "few left", "order soon", "limited stock")) or re.search(r"\bonly\s+\d+\s+left\b", txt):
        return "low_stock"
    if "in stock" in txt or txt == "available":
        return "in_stock"
    return "unknown"


def normalize_result(item, watch, provenance, adapter):
    if adapter == "amazon_product":
        asin = extract_asin(watch["anchor"]) or clean_text(item.get("asin"), 20)
        amazon_domain = {"us": "com", "gb": "co.uk"}.get(watch["country"], watch["country"])
        url = f"https://www.amazon.{amazon_domain}/dp/{asin}" if asin else ""
    else:
        url = clean_text(item.get("link") or item.get("product_link") or item.get("product_url") or item.get("url"), 1000)
    canonical = canonical_url(url)
    if not canonical:
        return None
    title = clean_text(item.get("title"), 500)
    snippet = clean_text(item.get("snippet") or item.get("description"), 2000)
    published_at = item.get("date") or item.get("published_at")
    source = clean_text(item.get("source") or urlparse(url).hostname, 120)
    raw_price = item.get("price") or item.get("extracted_price")
    price_minor, currency = parse_money(raw_price, item.get("price_symbol")) if adapter in {"amazon_product", "google_shopping"} else (None, None)
    if adapter == "google_shopping" and currency is None:
        currency = {"in": "INR", "us": "USD", "gb": "GBP"}.get(watch["country"].lower())
    availability = _normalize_availability(item.get("availability_status")) if adapter == "amazon_product" else "unknown"
    if adapter == "amazon_product":
        snippet = clean_text(" ".join([str(item.get("price") or ""), str(item.get("availability_status") or "")]), 500)
    elif adapter == "google_shopping":
        snippet = clean_text(" · ".join(filter(None, [str(item.get("source") or ""), str(item.get("price") or ""), f"Rating {item['rating']}" if item.get("rating") is not None else ""])), 500)
    elif adapter == "google_jobs":
        extensions = item.get("extensions") or []
        snippet = clean_text(" · ".join(filter(None, [str(item.get("company_name") or ""), str(item.get("location") or ""), " · ".join(map(str, extensions)) if isinstance(extensions, list) else str(extensions)])), 1000)
    elif adapter == "google_trends":
        snippet = clean_text(item.get("snippet"), 500)
    metric = item.get("metric_value")
    content_hash = stable_hash(canonical, title, snippet, price_minor, availability, metric, item.get("seller") or item.get("source"))
    return {
        "adapter": adapter, "source_url": url, "domain": urlparse(url).hostname or "", "title": title or url,
        "snippet": snippet, "source_type": "retailer" if adapter in {"amazon_product", "google_shopping"} else "job_search" if adapter == "google_jobs" else "trend_series" if adapter == "google_trends" else "official" if (watch["anchor"].lower() in (urlparse(url).hostname or "").lower()) else "news",
        "published_at": published_at, "observed_at": now(), "content_hash": content_hash,
        "price_minor": price_minor, "currency": currency, "availability": availability,
        "query": query_for(watch), "payload": {key: item.get(key) for key in ("source", "rating", "reviews", "seller", "company_name", "location", "via", "extensions", "trend_series", "metric_value", "metric_change", "metric_label") if item.get(key) is not None}, "provenance": provenance,
    }


def score_and_store(db, story, observation, watch, source_count=1):
    profiles = db.execute("""SELECT p.* FROM profiles p
        WHERE p.id=? OR NOT EXISTS (
            SELECT 1 FROM guest_sessions WHERE profile_id=?
        )""", (watch["profile_id"], watch["profile_id"])).fetchall()
    for profile_row in profiles:
        p = profile_out(profile_row)
        w = dict(watch)
        obs = dict(observation)
        obs["event_kind"] = story["event_kind"]
        score = rank_story(p, w, obs, source_count=source_count)
        score["corroboration"] = "Cross-source confirmation" if source_count >= 2 else "Single-source observation"
        db.execute("""INSERT OR REPLACE INTO rankings
            (profile_id,story_id,priority,evidence_score,coverage,tier,explanation_json,version)
            VALUES (?,?,?,?,?,?,?,?)""", (p["id"], story["id"], score["priority"], score["evidence_score"], score["coverage"], score["tier"], dumps(score), score["version"]))


def create_ripple(db, story, watch):
    existing = db.execute("SELECT id FROM ripples WHERE story_id=?", (story["id"],)).fetchone()
    if existing:
        return {"id": existing["id"], "state": "existing"}
    title = story["title"].lower()
    if any(x in title for x in ("price", "discount", "offer", "pricing")):
        subject = "competitors in " + (watch.get("topic") or watch["anchor"])
        hypothesis = f"Other {subject} brands may respond with an offer or pricing change."
        geo = {"in": "India", "us": "United States", "gb": "United Kingdom"}.get(watch["country"], watch["country"].upper())
        signal, falsifier, query = "A comparable competitor offer or price change appears", "A follow-up scan finds no comparable price/offer change", f'{watch["topic"] or watch["anchor"]} competitor price offer {geo}'
    else:
        subject = watch.get("topic") or watch["anchor"]
        hypothesis = f"The observed {subject} development may prompt related competitors to publish a response or follow-up."
        geo = {"in": "India", "us": "United States", "gb": "United Kingdom"}.get(watch["country"], watch["country"].upper())
        signal, falsifier, query = "A related competitor announcement or product-page update appears", "Follow-up search returns no related response in the checked sources", f'{subject} competitor announcement {geo}'
    rid = uid("rip")
    created = datetime.now(timezone.utc)
    db.execute("""INSERT INTO ripples
        (id,story_id,hypothesis,mechanism,predicted_signal,falsifier,followup_query,state,evidence_json,created_at,expires_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""", (rid, story["id"], hypothesis, "Possible competitive response; hypothesis only", signal, falsifier, query, "proposed", dumps([story["observation_id"]]), created.isoformat(), (created + timedelta(hours=24)).isoformat()))
    return {"id": rid, "hypothesis": hypothesis, "mechanism": "Possible competitive response; hypothesis only", "predicted_signal": signal, "falsifier": falsifier, "followup_query": query, "state": "proposed", "expires_at": (created + timedelta(hours=24)).isoformat()}


@app.get("/api/v1/health")
def health():
    return {"ok": True, "service": "botherhub-api", "live_scrapingdog_configured": bool(os.getenv("SCRAPINGDOG_API_KEY", "").strip())}


@app.get("/api/v1/region")
def detect_region(request: Request, country: str | None = None, refresh: bool = False):
    """Resolve visitor country/region server-side without ever storing or returning the raw IP."""
    client_host = request.client.host if request.client else None
    return resolve_network_region(client_host, dict(request.headers), manual_country=country, refresh=refresh)


@app.get("/api/v1/capabilities")
def list_capabilities():
    return {"capabilities": CAPABILITY_REGISTRY, "providers": PROVIDERS}


@app.get("/api/v1/providers/health")
def provider_health():
    with transaction() as db:
        rows = db.execute("SELECT adapter,status_code,latency_ms,error,created_at FROM provider_calls ORDER BY created_at DESC").fetchall()
    latest = {}
    for row in rows:
        latest.setdefault(row["adapter"], dict(row))
    return {"configured": bool(os.getenv("SCRAPINGDOG_API_KEY", "").strip()),
            "providers": [{"id": key, **value, "last_call": latest.get(key)} for key, value in PROVIDERS.items()]}


@app.post("/api/v1/research")
def research(body: ResearchCreate):
    """Search live public sources via capability routing, then synthesize and connect evidence."""
    asin = extract_asin(body.query)
    detected_intent = detect_research_intent(body.query, body.mode)
    mode_engines = {
        "web": ["google_search"],
        "news": ["google_news"],
        "ai_search": ["google_search", "google_ai_mode", "google_news"],
        "comparison": ["google_search"],
        "business": ["google_search", "google_news", "google_jobs"],
        "company_intel": ["linkedin_company", "linkedin_jobs", "google_ads_transparency", "google_patents"],
        "patents": ["google_patents", "google_search"],
        "finance": ["google_finance", "google_news"],
        "convergence": ["google_search", "google_ai_mode", "google_news", "google_ads_transparency", "linkedin_company", "linkedin_jobs", "google_patents", "youtube_search"],
        "keywords": ["google_search", "bing_search", "yahoo_search"],
        "trends": ["google_trends", "google_search"],
        "products": ["amazon_product"] if asin else ["amazon_search", "google_shopping"],
        "jobs": ["google_jobs", "google_search"],
        "seo": ["google_search"],
        "local": ["google_maps"],
    }
    engines = list(body.engines or mode_engines.get(detected_intent, mode_engines["web"]))
    started_at = now()
    if "amazon_product" in engines and not asin:
        raise HTTPException(422, "Amazon Product search needs an exact ASIN or Amazon product URL")

    with transaction() as db:
        purge_expired_guests(db)
        guest = db.execute("""UPDATE guest_sessions SET last_active_at=MAX(last_active_at, ?), research_started_at=?
            WHERE profile_id=? AND (research_started_at IS NULL OR research_started_at <= ?)""",
            (started_at, started_at, body.profile_id, started_at)).rowcount
        profile_row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        watches = [watch_out(row) for row in db.execute(
            "SELECT * FROM watches WHERE profile_id=? AND active=1 ORDER BY created_at DESC", (body.profile_id,)
        ).fetchall()]

    if profile_row is None:
        raise HTTPException(404, "Profile not found")
    profile = profile_out(profile_row)

    effective_profile = {**profile, "country": body.target_country.strip().lower()} if body.target_country else profile
    personalization_context = build_personalization_context(effective_profile, intent=detected_intent)
    country_param = personalization_context["country_param"]
    country_name = personalization_context["country_name"]
    keyword_mode = body.mode == "keywords"
    seo_mode = detected_intent == "seo"
    local_mode = detected_intent == "local"
    localized_query = body.query if (keyword_mode or seo_mode or local_mode or country_name == "Unknown") else f"{body.query} {country_name}"

    def fetch_engine(adapter, override_watch=None):
        # Legacy SerpApi Yahoo path is replaced by Scrapingdog Yahoo; keep import for backward compat only.
        direct_adapters = {
            "google_trends", "google_trends_autocomplete", "google_shopping", "google_maps",
            "amazon_search", "google_ai_mode", "google_ads_transparency", "google_finance",
            "google_patents", "google_play", "linkedin_company", "linkedin_jobs", "x_profile",
            "youtube_search", "bing_search", "duckduckgo_search", "yahoo_search",
        }
        endpoint = PROVIDERS[adapter]["endpoint"] if adapter in PROVIDERS else "unknown"
        request_query = body.query if adapter in direct_adapters else localized_query
        watch_arg = override_watch or ({"anchor": body.query} if adapter == "amazon_product" else None)
        params = {}
        try:
            freshness_label = "LIVE"
            params = request_params(adapter, request_query, country_param, personalization_context["short_language"], watch_arg)
            if search is not _ORIGINAL_SEARCH:
                actual_endpoint, safe_params, credits, latency, status_code, results = search(
                    adapter, request_query, country_param, personalization_context["short_language"], watch_arg,
                )
            else:
                actual_endpoint, safe_params, credits, latency, status_code, results, freshness_label = search_with_meta(
                    adapter, request_query, country_param, personalization_context["short_language"], watch_arg,
                )
            return {"adapter": adapter, "endpoint": actual_endpoint, "params": safe_params,
                    "status_code": status_code, "latency_ms": latency, "result_count": len(results),
                    "credits": credits, "credits_source": "documented_estimate",
                    "freshness": freshness_label, "error": None, "results": results}
        except ProviderError as exc:
            safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
            logger.warning("Upstream provider %s failed (status=%s): %s", adapter, exc.status_code, safe_err)
            return {"adapter": adapter, "endpoint": endpoint, "params": params,
                    "status_code": exc.status_code, "latency_ms": None, "result_count": 0,
                    "credits": None, "credits_source": None, "freshness": "UNKNOWN",
                    "error": safe_err, "results": []}

    with ThreadPoolExecutor(max_workers=max(1, len(engines))) as pool:
        engine_rows = list(pool.map(fetch_engine, engines))

    # Graceful fallback for Google Search (70.7% live rate) -> Yahoo Search (96.8% live rate).
    g_row = next((r for r in engine_rows if r["adapter"] == "google_search"), None)
    if g_row and g_row["error"] and not any(r["adapter"] == "yahoo_search" for r in engine_rows):
        engine_rows.append(fetch_engine("yahoo_search"))

    # Graceful fallback for Google Trends -> Search + News + Trends Topic Suggestions without fabricating series.
    trends_row = next((r for r in engine_rows if r["adapter"] == "google_trends"), None)
    if trends_row and (trends_row["error"] or trends_row["result_count"] == 0):
        existing = {r["adapter"] for r in engine_rows}
        for fallback_adapter in ("google_trends_autocomplete", "google_news"):
            if fallback_adapter not in existing:
                engine_rows.append(fetch_engine(fallback_adapter))

    # Amazon discovery + Google Shopping fallback for products intent.
    if detected_intent == "products" and not body.engines:
        if asin:
            amz_prod = next((r for r in engine_rows if r["adapter"] == "amazon_product"), None)
            if amz_prod and (amz_prod["error"] or amz_prod["result_count"] == 0):
                engine_rows.append(fetch_engine("google_shopping"))
        else:
            amz_search = next((r for r in engine_rows if r["adapter"] == "amazon_search"), None)
            discovered_asin = None
            for item in (amz_search or {}).get("results", []):
                discovered_asin = extract_asin(item.get("asin")) or extract_asin(item.get("url") or item.get("link"))
                if discovered_asin:
                    break
            if discovered_asin:
                engine_rows.append(fetch_engine("amazon_product", override_watch={"anchor": discovered_asin}))

    # If Amazon already returned live products, drop noisy Google Shopping errors so the UI stays clean.
    if detected_intent == "products" and any(r["adapter"] == "amazon_search" and r["result_count"] > 0 for r in engine_rows):
        engine_rows = [r for r in engine_rows if not (r["adapter"] == "google_shopping" and r["error"])]

    keyword_pattern = r"[^\W_]+"
    phrase = " ".join(re.findall(keyword_pattern, body.query.casefold()))
    keywords = set(phrase.split()) - STOPWORDS - {"a", "an", "of", "in", "is", "on", "to", "by", "at", "or"}

    def keyword_match(title, snippet):
        title_text = " ".join(re.findall(keyword_pattern, title.casefold()))
        snippet_text = " ".join(re.findall(keyword_pattern, snippet.casefold()))
        title_terms = set(title_text.split())
        matched = keywords & (title_terms | set(snippet_text.split()))
        exact = bool(phrase and any(f" {phrase} " in f" {text} " for text in (title_text, snippet_text)))
        weight = max(1, len(keywords))
        score = (0.50 * len(matched) + 0.25 * len(keywords & title_terms)) / weight + 0.20 * exact
        return score, sorted(matched), exact

    # Merge duplicate URLs while retaining which engines surfaced each page.
    merged = {}
    observed_at = now()
    for engine in engine_rows:
        for item in engine["results"]:
            url = clean_text(item.get("link") or item.get("product_link") or item.get("product_url") or item.get("url"), 1000)
            item_asin = extract_asin(item.get("asin")) or extract_asin(url)
            if engine["adapter"] in ("amazon_product", "amazon_search") and (asin or item_asin):
                eff_asin = asin or item_asin
                amazon_domain = {"us": "com", "gb": "co.uk"}.get(country_param, country_param)
                url = f"https://www.amazon.{amazon_domain}/dp/{eff_asin}"
            if engine["adapter"] == "google_jobs" and not url:
                job_query = " ".join(filter(None, [item.get("title"), item.get("company_name"), localized_query]))
                url = "https://www.google.com/search?" + urlencode({"ibp": "htl;jobs", "q": job_query})
            canonical = canonical_url(url)
            if not canonical:
                continue
            # Shopping's current product_url values are Google /search pages whose
            # product identity lives in the product_id field. Keep each listing
            # distinct even though canonical_url intentionally drops query strings.
            if engine["adapter"] == "google_shopping":
                product_id = str(item.get("product_id") or "")
                if re.fullmatch(r"[A-Za-z0-9_-]{1,100}", product_id):
                    canonical = f"{canonical}?product_id={product_id}"
            if engine["adapter"] == "google_maps":
                place_id = str(item.get("place_id") or "")
                if re.fullmatch(r"[A-Za-z0-9_-]{1,120}", place_id):
                    canonical = f"{canonical}?place_id={place_id}"
            if engine["adapter"] == "google_trends_autocomplete" and item.get("mid"):
                canonical = f"{canonical}?mid={item['mid']}"
            entry = merged.get(canonical)
            title = clean_text(item.get("title") or item.get("main_title"), 500)
            snippet = clean_text(item.get("snippet") or item.get("description") or item.get("summary"), 1600)
            match = keyword_match(title, snippet) if keyword_mode else None
            provider_label = (
                "Amazon observation"
                if engine["adapter"] in ("amazon_product", "amazon_search")
                else "Google Shopping observation"
                if engine["adapter"] == "google_shopping"
                else PROVIDERS.get(engine["adapter"], {}).get("label", engine["adapter"])
            )
            if not entry or (match is not None and match[0] > entry["keyword_match"][0]):
                entry = {"url": url, "canonical": canonical, "title": title,
                         "snippet": snippet,
                         "domain": urlparse(url).hostname or "", "published_at": item.get("date") or item.get("published_at"),
                         "observed_at": observed_at, "engines": entry["engines"] if entry else [], "price": item.get("price") or item.get("extracted_price"),
                         "availability": item.get("availability") or item.get("availability_status"),
                         "stock_state": _normalize_availability(item.get("availability") or item.get("availability_status")),
                         "availability_text": clean_text(item.get("availability_status") or item.get("availability"), 120),
                         "asin": item.get("asin") or extract_asin(url),
                         "seller": item.get("seller") or item.get("source"),
                         "asin": item_asin, "provider_label": provider_label,
                         "rating": item.get("rating"), "reviews": item.get("reviews"),
                         "address": item.get("address"), "phone": item.get("phone"), "open_state": item.get("open_state"),
                         "place_type": item.get("type"), "position": item.get("position"),
                         "company": item.get("company_name"), "location": item.get("location"),
                         "job_extensions": item.get("extensions") if engine["adapter"] == "google_jobs" else None,
                         "trend_series": item.get("trend_series"), "metric_value": item.get("metric_value"),
                         "metric_change": item.get("metric_change"), "metric_label": item.get("metric_label"),
                         "topic_type": item.get("topic_type"), "mid": item.get("mid"),
                         "freshness": engine.get("freshness", "LIVE"), "provenance": "live"}
                if match is not None:
                    entry["keyword_match"] = match
                merged[canonical] = entry
            elif engine["adapter"] == "amazon_product":
                raw_av = item.get("availability") or item.get("availability_status")
                if raw_av:
                    entry["availability"] = raw_av
                    entry["stock_state"] = _normalize_availability(raw_av)
                    entry["availability_text"] = clean_text(raw_av, 120) or entry.get("availability_text")
                if item.get("asin") or extract_asin(url):
                    entry["asin"] = entry.get("asin") or item.get("asin") or extract_asin(url)
                entry["price"] = item.get("price") or entry.get("price")
                entry["seller"] = item.get("seller") or entry.get("seller")
                entry["rating"] = item.get("rating") or entry.get("rating")
                entry["reviews"] = item.get("reviews") or entry.get("reviews")
                entry["provider_label"] = "Amazon observation"
            if engine["adapter"] not in entry["engines"]:
                entry["engines"].append(engine["adapter"])
            if not keyword_mode and not entry["snippet"]:
                entry["snippet"] = snippet

    query_terms = meaningful_terms(body.query)
    interest_terms = {term for item in profile["preferences"].get("interests", []) for term in meaningful_terms(item)}
    context_terms = interest_terms | {
        term for watch in watches for term in meaningful_terms(" ".join([watch["label"], watch["anchor"], watch.get("topic") or ""]))
    }
    ranked = []
    for item in merged.values():
        if keyword_mode:
            score, matched, exact = item.pop("keyword_match")
            if not matched and not exact:
                continue
            both_engines = {"google_search", "bing_search", "duckduckgo_search", "yahoo_search"} & set(item["engines"])
            multi_engine_boost = 0.05 * min(len(both_engines), 3) / 3
            item["relevance"] = round(100 * (score + multi_engine_boost), 1)
            item["ranking_label"] = "keyword match"
            engine_names = ", ".join(e.replace("_search", "").replace("_", " ").title() for e in sorted(both_engines))
            item["why_ranked"] = (
                (["Exact phrase match"] if exact else [])
                + ([f"Matched {len(matched)}/{len(keywords)} keywords: {', '.join(matched)}"] if matched else [])
                + ([f"Confirmed across: {engine_names}"] if len(both_engines) > 1 else [])
            )
            ranked.append(item)
            continue
        text = f"{item['title']} {item['snippet']}".lower()
        matched = len(query_terms & set(re.findall(r"[\w]+", text)))
        query_match = matched / max(len(query_terms), 1)
        context_match = len(context_terms & set(re.findall(r"[\w]+", text))) / max(len(context_terms), 1) if context_terms else 0
        published = item.get("published_at")
        freshness = freshness_score(published)
        phrase_match = 1 if body.query.casefold() in item["title"].casefold() else 0
        # Country affinity is a transparent hint from result domain/location text, not proof of audience geography.
        tld_country = {"in": "in", "us": "us", "uk": "gb", "ca": "ca", "au": "au", "sg": "sg", "ae": "ae"}
        domain = (item.get("domain") or "").lower()
        geo_text = f"{domain} {item.get('snippet', '')} {item.get('location', '')}".lower()
        geo_match = 1.0 if domain.endswith("." + tld_country.get(country_param, country_param)) else .65 if country_name.casefold() in geo_text else .35
        # Query and user context lead; country is a modest boost. Scores are heuristic relevance, not probability.
        score = 100 * (.58 * query_match + .16 * context_match + .13 * freshness + .08 * geo_match + .05 * phrase_match)
        reasons = []
        if query_match: reasons.append("matches query terms")
        if context_match: reasons.append("overlaps saved interests or watches")
        if freshness >= .5: reasons.append("recent or undated source")
        if geo_match >= .65: reasons.append("has a country or regional relevance hint")
        item["ranking_factors"] = {"query_match": round(query_match, 3), "profile_context": round(context_match, 3),
                                   "freshness": round(freshness, 3), "regional_hint": round(geo_match, 3),
                                   "exact_phrase": round(phrase_match, 3)}
        item["relevance"] = round(score, 1)
        item["ranking_label"] = "heuristic"
        item["why_ranked"] = reasons or ["low text overlap; included as a source result"]
        ranked.append(item)
    sources = sorted(ranked, key=lambda item: item.get("position") if seo_mode and item.get("position") else -item["relevance"], reverse=False if seo_mode else True)[:40]
    if seo_mode:
        sources = sorted(ranked, key=lambda item: (item.get("position") or 999, -item["relevance"]))[:40]
    else:
        sources = sorted(ranked, key=lambda item: (item["relevance"], str(item["published_at"] or "")), reverse=True)[:40]

    # Surface already-observed signals only when their saved context shares the query terms.
    with transaction() as db:
        rows = db.execute("""SELECT st.id,st.title,st.what_changed,st.why_may_matter,st.created_at,st.provenance,
            w.label AS watch_label,w.anchor,w.topic,o.source_url,o.domain,o.adapter,o.published_at
            FROM stories st JOIN watches w ON w.id=st.watch_id JOIN observations o ON o.id=st.observation_id
            WHERE w.profile_id=? ORDER BY st.created_at DESC LIMIT 100""", (body.profile_id,)).fetchall()
    related_signals = []
    for row in rows:
        d = dict(row)
        text = " ".join([d["title"], d["what_changed"], d["watch_label"], d["anchor"], d["topic"] or ""])
        overlap = query_terms & meaningful_terms(text)
        if overlap:
            d["match_terms"] = sorted(overlap)
            related_signals.append(d)
    related_signals.sort(key=lambda item: (len(item["match_terms"]), item["created_at"]), reverse=True)
    related_watches = []
    for watch in watches:
        text = " ".join([watch["label"], watch["anchor"], watch.get("topic") or ""])
        overlap = query_terms & meaningful_terms(text)
        if overlap:
            related_watches.append({"id": watch["id"], "label": watch["label"], "topic": watch.get("topic"),
                                    "anchor": watch["anchor"], "shared_terms": sorted(overlap)})
    related_watches.sort(key=lambda item: len(item["shared_terms"]), reverse=True)

    signals = [
        to_unified_signal(
            signal_id=f"sig_{stable_hash(src['canonical'], src['observed_at'])[:12]}",
            title=src["title"],
            summary=src.get("snippet") or src["title"],
            source=src.get("seller") or src.get("company") or src.get("domain") or "Web source",
            source_url=src["url"],
            provider=src["engines"][0] if src.get("engines") else "google_search",
            published_at=src.get("published_at"),
            observed_at=src["observed_at"],
            region=personalization_context["country"],
            entity_id=body.query.lower().strip(),
            entity_type="product" if detected_intent == "products" else "local_place" if detected_intent == "local" else "topic",
            signal_type=detected_intent,
            value_after=src.get("price") or src.get("metric_value") or src.get("rating"),
            freshness=src.get("freshness", "LIVE"),
        )
        for src in sources[:20]
    ]
    synthesis = synthesize_research(body.query, detected_intent, sources, engine_rows, personalization_context, related_watches, related_signals)

    raw_by_adapter = {row["adapter"]: row["results"] for row in engine_rows}
    g_raw = raw_by_adapter.get("google_search") or []
    raw_ai_overview = g_raw[0].get("_ai_overview") if g_raw and isinstance(g_raw[0], dict) else None
    raw_ai_mode = raw_by_adapter.get("google_ai_mode") or []
    if detected_intent in ("ai_search", "convergence", "seo") or raw_ai_overview or raw_ai_mode:
        serp_only = [s for s in sources if "google_search" in (s.get("engines") or [])]
        synthesis["ai_search"] = compute_ai_search_intelligence(body.query, serp_only or sources, raw_ai_overview, raw_ai_mode)

    amz_prod_raw = raw_by_adapter.get("amazon_product") or []
    amz_reviews = amz_prod_raw[0].get("customer_reviews") or [] if amz_prod_raw and isinstance(amz_prod_raw[0], dict) else []
    amz_dist = amz_prod_raw[0].get("ratings_distribution") or [] if amz_prod_raw and isinstance(amz_prod_raw[0], dict) else []
    amz_ai_rev = amz_prod_raw[0].get("ai_summarized_review") if amz_prod_raw and isinstance(amz_prod_raw[0], dict) else None
    offers_raw = raw_by_adapter.get("amazon_offers") or []
    if amz_reviews or offers_raw:
        synthesis["customer_pain"] = compute_customer_pain_intelligence(body.query, amz_reviews, offers_raw, amz_dist, amz_ai_rev)

    li_co = raw_by_adapter.get("linkedin_company") or []
    li_jobs = raw_by_adapter.get("linkedin_jobs") or []
    if li_co or li_jobs:
        synthesis["linkedin"] = compute_linkedin_intelligence(body.query, li_co, li_jobs)

    if detected_intent == "convergence":
        dim_specs = [
            ("Search & AI Overview", bool(g_raw or raw_ai_mode), f"{len(g_raw)} SERP + {'AI Mode' if raw_ai_mode else 'No AI Mode'}"),
            ("News Velocity", bool(raw_by_adapter.get("google_news")), f"{len(raw_by_adapter.get('google_news') or [])} news articles"),
            ("Google Ads Transparency", any((x.get("total_ads") or 0) > 0 for x in (raw_by_adapter.get("google_ads_transparency") or [])), f"{(raw_by_adapter.get('google_ads_transparency') or [{}])[0].get('total_ads', 0)} ads observed"),
            ("LinkedIn & Hiring", bool(li_co or li_jobs), f"{len(li_jobs)} LinkedIn roles"),
            ("Google Patents R&D", bool(raw_by_adapter.get("google_patents")), f"{len(raw_by_adapter.get('google_patents') or [])} patent filings"),
            ("Social Creator Velocity", bool(raw_by_adapter.get("youtube_search")), f"{len(raw_by_adapter.get('youtube_search') or [])} social discussions"),
        ]
        dims = [{"name": n, "active": ok, "summary": desc} for n, ok, desc in dim_specs]
        synthesis["convergence"] = compute_signal_convergence(body.query, dims, sources)

    result = {"query": body.query, "localized_query": localized_query, "mode": body.mode, "intent": detected_intent,
            "searched_at": observed_at,
            "personalization_context": personalization_context,
            "context": {"profile_label": profile["label"], "profile_type": profile["profile_type"],
                        "objective": profile["objective"], "country": profile["country"],
                        "language": personalization_context["language"], "interests": profile["preferences"].get("interests", [])},
            "engines": [{key: row[key] for key in ("adapter", "endpoint", "params", "status_code", "latency_ms", "result_count", "credits", "credits_source", "freshness", "error")} for row in engine_rows],
            "synthesis": synthesis,
            "signals": signals,
            "sources": sources, "related_watches": related_watches[:8], "related_signals": related_signals[:8],
            "limits": ["Search ranking is a heuristic, not a confidence score.",
                       "Related signals come from your prior BotherHub scans; they are not new web evidence.",
                       "Google Trends values are a relative 0–100 index, not absolute search volume.",
                       "Product price and availability are point-in-time provider observations; repeated scans are needed for history."]}
    if guest:
        with transaction() as db:
            db.execute("""UPDATE guest_sessions SET research_json=? WHERE profile_id=? AND research_started_at=?""",
                       (dumps(result), body.profile_id, started_at))
    return result


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(digest, expected)


AUTH_SESSION_RETENTION = timedelta(days=30)


def _issue_auth_session(db, user_id: str, profile_id: str) -> str:
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    expires_at = (datetime.now(timezone.utc) + AUTH_SESSION_RETENTION).isoformat()
    db.execute(
        "INSERT INTO auth_sessions (token_hash,user_id,profile_id,expires_at,created_at) VALUES (?,?,?,?,?)",
        (token_hash, user_id, profile_id, expires_at, now()),
    )
    return token


def _require_auth_session(db, profile_id: str, authorization: str | None) -> None:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(401, "Sign in to run your personal creator audit.")
    token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
    session = db.execute(
        """SELECT 1 FROM auth_sessions s JOIN users u ON u.id=s.user_id
           WHERE s.token_hash=? AND s.profile_id=? AND s.expires_at>?""",
        (token_hash, profile_id, now()),
    ).fetchone()
    if session is None:
        raise HTTPException(401, "Your sign-in has expired. Sign in again to run this audit.")


class AuthSignupRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    label: str | None = Field(default=None, max_length=120)
    country: str = Field(default="in", max_length=16)
    language: str = Field(default="en", max_length=16)


class AuthLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=1, max_length=128)


@app.post("/api/v1/auth/signup", status_code=201)
def auth_signup(body: AuthSignupRequest):
    email = body.email.strip().lower()
    if "@" not in email or "." not in email.split("@", 1)[-1]:
        raise HTTPException(422, "Enter a valid email address.")
    with transaction() as db:
        existing = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if existing is not None:
            raise HTTPException(409, "An account with this email already exists. Please sign in.")
        pid = uid("pro")
        user_id = uid("usr")
        display_label = (body.label or email.split("@", 1)[0]).strip() or "Member"
        prefs = {"interests": [], "entities": []}
        db.execute(
            """INSERT INTO profiles VALUES (?,?,?,?,?,?,?,?)""",
            (pid, display_label, "business", "business", body.country.lower(), body.language.lower(), dumps(prefs), now()),
        )
        db.execute(
            """INSERT INTO users (id, email, password_hash, profile_id, created_at) VALUES (?,?,?,?,?)""",
            (user_id, email, _hash_password(body.password), pid, now()),
        )
        profile_row = db.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone()
        token = _issue_auth_session(db, user_id, pid)
        return {"user": {"id": user_id, "email": email}, "profile": profile_out(profile_row), "token": token}


@app.post("/api/v1/auth/login")
def auth_login(body: AuthLoginRequest):
    email = body.email.strip().lower()
    with transaction() as db:
        user_row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user_row is None or not _verify_password(body.password, user_row["password_hash"]):
            raise HTTPException(401, "Invalid email or password.")
        profile_row = db.execute("SELECT * FROM profiles WHERE id=?", (user_row["profile_id"],)).fetchone()
        if profile_row is None:
            raise HTTPException(404, "Linked profile not found.")
        token = _issue_auth_session(db, user_row["id"], user_row["profile_id"])
        return {"user": {"id": user_row["id"], "email": user_row["email"]}, "profile": profile_out(profile_row), "token": token}


@app.post("/api/v1/auth/logout")
def auth_logout(authorization: str | None = Header(default=None)):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() == "bearer" and token.strip():
        token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
        with transaction() as db:
            db.execute("DELETE FROM auth_sessions WHERE token_hash=?", (token_hash,))
    return {"ok": True}


@app.get("/api/v1/profiles")
def list_profiles():
    with transaction() as db:
        return [profile_out(r) for r in db.execute("""SELECT p.* FROM profiles p WHERE NOT EXISTS (
            SELECT 1 FROM guest_sessions WHERE profile_id=p.id
        ) ORDER BY created_at""").fetchall()]


@app.post("/api/v1/profiles/{profile_id}/resume")
def resume_profile(profile_id: str):
    with transaction() as db:
        purge_expired_guests(db)
        profile = db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        session = db.execute("SELECT research_json FROM guest_sessions WHERE profile_id=?", (profile_id,)).fetchone()
        if session is not None:
            db.execute("UPDATE guest_sessions SET last_active_at=? WHERE profile_id=?", (now(), profile_id))
    if profile is None:
        raise HTTPException(404, "Profile not found")
    return {"profile": profile_out(profile), "research": loads(session["research_json"]) if session is not None else None}


@app.post("/api/v1/profiles", status_code=201)
def create_profile(body: ProfileCreate):
    pid = f"guest_{uuid.uuid4().hex}" if body.guest else uid("pro")
    prefs = {"interests": body.interests, "entities": body.entities}
    with transaction() as db:
        db.execute("""INSERT INTO profiles VALUES (?,?,?,?,?,?,?,?)""", (pid, body.label, body.profile_type, body.objective, body.country.lower(), body.language.lower(), dumps(prefs), now()))
        if body.guest:
            db.execute("INSERT INTO guest_sessions (profile_id,last_active_at) VALUES (?,?)", (pid, now()))
        return profile_out(db.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone())


@app.patch("/api/v1/profiles/{profile_id}")
def update_profile(profile_id: str, body: ProfileUpdate):
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Profile not found")
        if body.profile_type is not None and body.profile_type != row["profile_type"]:
            has_watch = db.execute("SELECT 1 FROM watches WHERE profile_id=? LIMIT 1", (profile_id,)).fetchone()
            if has_watch is not None:
                raise HTTPException(403, "Account type is locked: Individual cannot switch to Business and Business cannot switch to Individual.")
        d = profile_out(row)
        for key in ("label", "profile_type", "objective", "country", "language"):
            val = getattr(body, key)
            if val is not None:
                d[key] = val.lower() if key in ("country", "language") else val
        prefs = d["preferences"]
        if body.interests is not None:
            prefs["interests"] = body.interests
        if body.entities is not None:
            prefs["entities"] = body.entities
        db.execute("""UPDATE profiles SET label=?,profile_type=?,objective=?,country=?,language=?,preferences_json=? WHERE id=?""",
                   (d["label"], d["profile_type"], d["objective"], d["country"], d["language"], dumps(prefs), profile_id))
        if getattr(body, "country", None) is not None:
            new_country = body.country.strip().lower()
            country_names = {
                "in": "India",
                "us": "United States",
                "gb": "United Kingdom",
                "ca": "Canada",
                "au": "Australia",
                "sg": "Singapore",
                "ae": "United Arab Emirates",
            }
            new_cname = country_names.get(new_country, new_country.upper())
            db.execute(
                """UPDATE watches 
                   SET country=?, anchor=?, label=? 
                   WHERE profile_id=? AND anchor_type='geo' AND (topic='technology market trends' OR label LIKE '%technology & market%')""",
                (new_country, new_cname, f"{new_cname} technology & market", profile_id),
            )
        return profile_out(db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone())


@app.post("/api/v1/watches", status_code=201)
def create_watch(body: WatchCreate):
    with transaction() as db:
        profile = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if not profile:
            raise HTTPException(404, "Profile not found")
        if body.anchor_type == "geo" and not body.topic:
            raise HTTPException(422, "A geographic watch requires a topic or entity")
        if body.anchor_type == "product" and not body.topic and not re.search(r"[A-Za-z0-9]{5,}", body.anchor):
            raise HTTPException(422, "A product watch needs a recognizable product name, ID, or URL")
        if "amazon_product" in body.sources:
            asin = extract_asin(body.anchor)
            if body.anchor_type != "product" or not asin:
                raise HTTPException(422, "amazon_product requires anchor_type=product and an exact 10-character ASIN or Amazon product URL")
        if body.condition:
            kind = body.condition.get("type")
            if kind == "price_lte":
                if not isinstance(body.condition.get("threshold_minor"), int) or isinstance(body.condition.get("threshold_minor"), bool) or body.condition["threshold_minor"] <= 0:
                    raise HTTPException(422, "price_lte condition requires positive integer threshold_minor")
                if str(body.condition.get("currency", "")).upper() not in {"INR", "USD", "GBP", "EUR"}:
                    raise HTTPException(422, "price_lte condition requires a supported currency: INR, USD, GBP, EUR")
                if "amazon_product" not in body.sources:
                    raise HTTPException(422, "price_lte requires amazon_product in this MVP")
            elif kind == "restocked":
                if "amazon_product" not in body.sources:
                    raise HTTPException(422, "restocked condition requires amazon_product source")
            else:
                raise HTTPException(422, "Supported conditions: price_lte, restocked")
        prefs = loads(profile["preferences_json"], {})
        if body.anchor not in prefs.get("entities", []):
            prefs.setdefault("entities", []).append(body.anchor)
            prefs["entities"] = prefs["entities"][:20]
            db.execute("UPDATE profiles SET preferences_json=? WHERE id=?", (dumps(prefs), body.profile_id))
        wid = uid("wat")
        db.execute("""INSERT INTO watches
            (id,profile_id,label,objective,anchor_type,anchor,topic,country,language,sources_json,condition_json,active,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (wid, body.profile_id, body.label, body.objective, body.anchor_type, body.anchor, body.topic, body.country.lower(), body.language.lower(), dumps(body.sources), dumps(body.condition), 1, now()))
        return watch_out(db.execute("SELECT * FROM watches WHERE id=?", (wid,)).fetchone())


@app.post("/api/v1/plans", status_code=201)
def create_plan(body: PlanCreate):
    if body.anchor_type == "geo" and not body.topic:
        raise HTTPException(422, "A geographic search needs a topic/entity")
    if "amazon_product" in body.sources:
        asin = re.search(r"(?:/DP/|/GP/PRODUCT/)?([A-Z0-9]{10})(?:[/?]|$)", body.anchor.upper())
        if body.anchor_type != "product" or not asin:
            raise HTTPException(422, "amazon_product requires an exact ASIN or Amazon product URL")
    if body.condition:
        kind = body.condition.get("type")
        if kind == "price_lte" and (not isinstance(body.condition.get("threshold_minor"), int) or isinstance(body.condition.get("threshold_minor"), bool) or body.condition["threshold_minor"] <= 0 or str(body.condition.get("currency", "")).upper() not in {"INR", "USD", "GBP", "EUR"} or "amazon_product" not in body.sources):
            raise HTTPException(422, "price_lte requires positive integer threshold_minor, supported currency, and amazon_product source")
        if kind == "restocked" and "amazon_product" not in body.sources:
            raise HTTPException(422, "restocked condition requires amazon_product")
        if kind not in {"price_lte", "restocked"}:
            raise HTTPException(422, "Supported conditions: price_lte, restocked")
    pid = uid("pln")
    with transaction() as db:
        if not db.execute("SELECT 1 FROM profiles WHERE id=?", (body.profile_id,)).fetchone():
            raise HTTPException(404, "Profile not found")
        per_call = {key: value["credits"] for key, value in PROVIDERS.items()}
        estimate = sum(per_call[s] for s in body.sources)
        plan = body.model_dump()
        db.execute("INSERT INTO plans(id,profile_id,plan_json,state,created_at) VALUES (?,?,?,?,?)", (pid, body.profile_id, dumps(plan), "proposed", now()))
    return {"plan_id": pid, "state": "proposed", "plan": plan, "provider_calls_estimate": len(body.sources), "credits_estimate": estimate, "credits_label": "estimate; confirm with event account", "provider_calls_made": 0}


@app.get("/api/v1/plans/{plan_id}")
def get_plan(plan_id: str):
    with transaction() as db:
        row = db.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Plan not found")
        return {"plan_id": row["id"], "state": row["state"], "plan": loads(row["plan_json"], {}), "watch_id": row["watch_id"]}


@app.post("/api/v1/plans/{plan_id}/confirm", status_code=201)
def confirm_plan(plan_id: str):
    with transaction() as db:
        row = db.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Plan not found")
        if row["state"] == "confirmed" and row["watch_id"]:
            return {"plan_id": plan_id, "state": "confirmed", "watch_id": row["watch_id"], "idempotent": True}
        plan = loads(row["plan_json"], {})
    watch = create_watch(WatchCreate.model_validate(plan))
    with transaction() as db:
        db.execute("UPDATE plans SET state='confirmed',watch_id=? WHERE id=?", (watch["id"], plan_id))
    return {"plan_id": plan_id, "state": "confirmed", "watch": watch, "idempotent": False}


@app.get("/api/v1/watches")
def list_watches(profile_id: str | None = None):
    with transaction() as db:
        if profile_id:
            rows = db.execute("SELECT * FROM watches WHERE profile_id=? ORDER BY created_at DESC", (profile_id,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM watches ORDER BY created_at DESC").fetchall()
        return [watch_out(r) for r in rows]


@app.post("/api/v1/scans", status_code=202)
def run_scan(body: ScanCreate, background_tasks: BackgroundTasks):
    with transaction() as db:
        profile = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if not profile:
            raise HTTPException(404, "Profile not found")
        if body.watch_ids:
            marks = ",".join("?" for _ in body.watch_ids)
            rows = db.execute(f"SELECT * FROM watches WHERE profile_id=? AND active=1 AND id IN ({marks})", (body.profile_id, *body.watch_ids)).fetchall()
            if len(rows) != len(body.watch_ids):
                raise HTTPException(422, "One or more watches are inactive or do not belong to this profile")
        else:
            rows = db.execute("SELECT * FROM watches WHERE profile_id=? AND active=1", (body.profile_id,)).fetchall()
        if not rows:
            raise HTTPException(422, "Create an active anchored watch before scanning")
        max_calls = int(os.getenv("MAX_CALLS_PER_SCAN", "12"))
        if sum(len(loads(r["sources_json"], [])) for r in rows) > max_calls:
            raise HTTPException(429, "Scan exceeds MAX_CALLS_PER_SCAN")
        watch_ids = [r["id"] for r in rows]
        marks = ",".join("?" for _ in watch_ids)
        active = db.execute(f"""SELECT sw.watch_id FROM scan_watches sw
            JOIN scans s ON s.id=sw.scan_id
            WHERE s.status='running' AND s.mode=? AND sw.watch_id IN ({marks}) LIMIT 1""",
            (body.mode, *watch_ids)).fetchone()
        if active:
            raise HTTPException(409, f"Watch {active['watch_id']} already has a {body.mode} scan running")
        scan_id = uid("scn")
        scan_started = now()
        db.execute("INSERT INTO scans(id,profile_id,mode,status,started_at) VALUES (?,?,?,?,?)", (scan_id, body.profile_id, body.mode, "running", scan_started))
        db.executemany("INSERT INTO scan_watches(scan_id,watch_id) VALUES (?,?)", [(scan_id, wid) for wid in watch_ids])
        # Capture records before making requests so partial scans survive provider failures.
        watch_data = [watch_out(r) for r in rows]
    background_tasks.add_task(execute_scan, scan_id, body.profile_id, body.mode, watch_data, scan_started)
    return {"scan_id": scan_id, "profile_id": body.profile_id, "status": "running", "mode": body.mode, "started_at": scan_started, "status_url": f"/api/v1/scans/{scan_id}"}


def execute_scan(scan_id, profile_id, mode, watch_data, scan_started):
    try:
        _execute_scan_inner(scan_id, profile_id, mode, watch_data, scan_started)
    except Exception as exc:
        logger.error("Scan %s failed during processing (%s)", scan_id, type(exc).__name__)
        with transaction() as db:
            db.execute("UPDATE scans SET status='failed',finished_at=?,error=? WHERE id=? AND status='running'", (now(), "Internal scan processing error; inspect server logs.", scan_id))


def _execute_scan_inner(scan_id, profile_id, mode, watch_data, scan_started):
    call_summaries = []
    had_success, had_error = False, False
    for watch in watch_data:
        for adapter in watch["sources"]:
            query = query_for_adapter(watch, adapter)
            call_id = uid("cal")
            endpoint = PROVIDERS[adapter]["endpoint"]
            provenance = "seeded" if mode == "seeded" else "live"
            status_code = None
            latency = 0
            results = []
            error = None
            credits = float(PROVIDERS[adapter]["credits"])
            credits_source = "documented_estimate"
            safe_params = request_params(adapter, query, watch["country"], watch["language"], watch)
            if mode == "seeded":
                results = demo_results(watch, adapter)
                status_code = 200
                had_success = True
                credits = 0
                credits_source = "no_provider_call"
            else:
                try:
                    endpoint, safe_params, credits, latency, status_code, results = search(adapter, query, watch["country"], watch["language"], watch)
                    had_success = True
                except ProviderError as exc:
                    error, status_code = str(exc), exc.status_code
                    had_error = True
            with transaction() as db:
                db.execute("""INSERT INTO provider_calls
                    (id,scan_id,watch_id,adapter,endpoint,params_redacted_json,status_code,latency_ms,result_count,credits,credits_source,provenance,error,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (call_id, scan_id, watch["id"], adapter, endpoint, dumps(safe_params), status_code, latency, len(results), credits if status_code == 200 else None, credits_source, provenance, error, now()))
                call_summaries.append({"id": call_id, "adapter": adapter, "endpoint": endpoint, "status_code": status_code, "latency_ms": latency, "result_count": len(results), "credits": credits if status_code == 200 else None, "credits_source": credits_source, "provenance": provenance, "error": error})
                if status_code == 200:
                    for raw in results:
                        obs = normalize_result(raw, watch, provenance, adapter)
                        if not obs:
                            continue
                        obs_id = uid("obs")
                        db.execute("""INSERT INTO observations
                            (id,scan_id,watch_id,adapter,source_url,domain,title,snippet,source_type,published_at,observed_at,content_hash,price_minor,currency,availability,query,payload_json,provenance)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (obs_id, scan_id, watch["id"], adapter, obs["source_url"], obs["domain"], obs["title"], obs["snippet"], obs["source_type"], obs["published_at"], obs["observed_at"], obs["content_hash"], obs["price_minor"], obs["currency"], obs["availability"], obs["query"], dumps(obs["payload"]), provenance))
                        prior = db.execute("""SELECT s.*,o.id AS prior_observation_id,o.price_minor AS prior_price_minor,
                            o.currency AS prior_currency,o.availability AS prior_availability,o.payload_json AS prior_payload_json
                            FROM snapshots s JOIN observations o ON o.id=s.observation_id
                            WHERE s.watch_id=? AND s.source_url=? AND o.adapter=? AND s.provenance=? ORDER BY s.observed_at DESC LIMIT 1""", (watch["id"], obs["source_url"], adapter, provenance)).fetchone()
                        condition = watch.get("condition") or {}
                        condition_hit = False
                        state_row = db.execute("SELECT condition_state FROM watch_condition_states WHERE watch_id=? AND provenance=?", (watch["id"], provenance)).fetchone()
                        state = state_row["condition_state"] if state_row else "armed"
                        if adapter == "amazon_product" and condition.get("type") == "price_lte" and obs["price_minor"] is not None:
                            is_below = obs["currency"] == str(condition.get("currency", "")).upper() and obs["price_minor"] <= condition["threshold_minor"]
                            condition_hit = is_below and state != "fired"
                            db.execute("""INSERT INTO watch_condition_states(watch_id,provenance,condition_state)
                                VALUES (?,?,?) ON CONFLICT(watch_id,provenance) DO UPDATE SET condition_state=excluded.condition_state""",
                                (watch["id"], provenance, "fired" if is_below else "armed"))
                        elif adapter == "amazon_product" and condition.get("type") == "restocked":
                            condition_hit = bool(prior and prior["prior_availability"] in ("out_of_stock", "low_stock") and obs["availability"] == "in_stock" and state != "fired")
                            next_state = "armed" if obs["availability"] in ("out_of_stock", "low_stock") else "fired" if condition_hit else state
                            db.execute("""INSERT INTO watch_condition_states(watch_id,provenance,condition_state,last_availability)
                                VALUES (?,?,?,?) ON CONFLICT(watch_id,provenance) DO UPDATE SET
                                condition_state=excluded.condition_state,last_availability=excluded.last_availability""",
                                (watch["id"], provenance, next_state, obs["availability"]))
                        if prior and prior["content_hash"] == obs["content_hash"] and not condition_hit:
                            db.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?)", (uid("snp"), watch["id"], obs_id, obs["source_url"], obs["content_hash"], obs["observed_at"], provenance))
                            continue
                        kind = "condition_triggered" if condition_hit else "changed" if prior else "discovered"
                        if condition_hit and condition.get("type") == "price_lte":
                            what = f"Observed price {display_money(obs['price_minor'], obs['currency'])} is at or below the configured threshold."
                        elif condition_hit and condition.get("type") == "restocked":
                            what = "Availability changed from out of stock to in stock between these scans."
                        elif prior and adapter == "amazon_product":
                            changes = []
                            if prior["prior_price_minor"] != obs["price_minor"]:
                                changes.append(f"price {display_money(prior['prior_price_minor'], prior['prior_currency'])} → {display_money(obs['price_minor'], obs['currency'])}")
                            if prior["prior_availability"] != obs["availability"]:
                                changes.append(f"availability {prior['prior_availability']} → {obs['availability']}")
                            what = "Observed product change: " + (", ".join(changes) or "product fields changed")
                        elif prior and adapter == "google_shopping" and prior["prior_price_minor"] != obs["price_minor"]:
                            what = f"Observed listing price changed: {display_money(prior['prior_price_minor'], prior['prior_currency'])} → {display_money(obs['price_minor'], obs['currency'])}."
                        elif prior and adapter == "google_trends":
                            old_metric = loads(prior["prior_payload_json"], {}).get("metric_value")
                            new_metric = obs["payload"].get("metric_value")
                            what = f"Google Trends relative index changed from {old_metric:g} to {new_metric:g} (0–100 scale)." if isinstance(old_metric, (int, float)) and isinstance(new_metric, (int, float)) else f"Google Trends series changed: {obs['snippet']}"
                        else:
                            what = ("Search result content changed between scans" if prior else "New result surfaced in this scan") + f": {obs['title']}"
                        story_id = uid("sto")
                        fingerprint = stable_hash(watch["id"], canonical_url(obs["source_url"]), obs["content_hash"])
                        story = {"id": story_id, "observation_id": obs_id, "title": obs["title"], "event_kind": kind}
                        db.execute("""INSERT OR IGNORE INTO stories
                            (id,scan_id,watch_id,observation_id,fingerprint,title,event_kind,what_changed,why_may_matter,counter_evidence,state,created_at,provenance)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (story_id, scan_id, watch["id"], obs_id, fingerprint, obs["title"], kind, what, "This result matches the tracked query; assess its business relevance before acting.", "Search results are sampled and may omit relevant pages.", "new", now(), provenance))
                        db.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?)", (uid("snp"), watch["id"], obs_id, obs["source_url"], obs["content_hash"], obs["observed_at"], provenance))
                        obs_for_score = {**obs, "event_kind": kind}
                        distinct_domains = db.execute(
                            "SELECT COUNT(DISTINCT domain) FROM observations WHERE scan_id=? AND watch_id=?",
                            (scan_id, watch["id"]),
                        ).fetchone()[0] or 1
                        db_story = db.execute("SELECT * FROM stories WHERE scan_id=? AND fingerprint=?", (scan_id, fingerprint)).fetchone()
                        if db_story:
                            score_and_store(db, {**story, "id": db_story["id"], "event_kind": kind}, obs_for_score, watch, source_count=distinct_domains)
                        if adapter == "google_news" and kind in {"changed", "condition_triggered"}:
                                create_ripple(db, {**story, "id": db_story["id"], "title": obs["title"]}, watch)
    status = "complete" if had_success and not had_error else "partial" if had_success else "failed"
    error = None if had_success else "All provider calls failed; no live results were added."
    with transaction() as db:
        db.execute("UPDATE scans SET status=?,finished_at=?,error=? WHERE id=?", (status, now(), error, scan_id))
    return {"scan_id": scan_id, "profile_id": profile_id, "status": status, "mode": mode, "started_at": scan_started, "finished_at": now(), "calls": call_summaries, "error": error, "credits_used": None, "credits_note": "Per-call costs are documentation estimates unless account usage confirms the charge."}


def serialize_story(row, score_row):
    d = rowdict(row)
    score = loads(score_row["explanation_json"], {}) if score_row else {}
    return {**d, "ranking": score, "provenance": d["provenance"]}


@app.get("/api/v1/feed")
def feed(profile_id: str, tier: str | None = None, limit: int = 30):
    if limit < 1 or limit > 100:
        raise HTTPException(422, "limit must be between 1 and 100")
    with transaction() as db:
        if not db.execute("SELECT 1 FROM profiles WHERE id=?", (profile_id,)).fetchone():
            raise HTTPException(404, "Profile not found")
        sql = """SELECT s.*, r.explanation_json, r.tier, r.priority FROM stories s
                 JOIN rankings r ON r.story_id=s.id WHERE r.profile_id=?"""
        args = [profile_id]
        if tier:
            sql += " AND r.tier=?"
            args.append(tier)
        sql += " ORDER BY CASE r.tier WHEN 'high' THEN 0 WHEN 'worth_noting' THEN 1 WHEN 'radar' THEN 2 ELSE 3 END, r.priority DESC, s.created_at DESC LIMIT ?"
        args.append(limit)
        rows = db.execute(sql, args).fetchall()
        result = []
        for row in rows:
            d = rowdict(row)
            score = loads(d.pop("explanation_json"), {})
            d["tier"] = d.pop("tier")
            d["priority"] = d.pop("priority")
            obs = rowdict(db.execute("SELECT * FROM observations WHERE id=?", (d["observation_id"],)).fetchone())
            d["evidence"] = [{"url": obs["source_url"], "domain": obs["domain"], "published_at": obs["published_at"], "observed_at": obs["observed_at"], "provenance": obs["provenance"], "snippet": obs["snippet"], "price_minor": obs["price_minor"], "currency": obs["currency"], "availability": obs["availability"]}]
            d["what_changed_provenance"] = obs["provenance"]
            d["why_may_matter_provenance"] = "inferred"
            d["why_may_matter_evidence_ids"] = [obs["id"]]
            d["freshness"] = "HISTORICAL" if d["provenance"] == "seeded" else "LIVE"
            d["ranking"] = score
            d["ripple"] = rowdict(db.execute("SELECT id,hypothesis,mechanism,predicted_signal,falsifier,followup_query,state,expires_at FROM ripples WHERE story_id=? ORDER BY created_at DESC LIMIT 1", (d["id"],)).fetchone()) if obs["adapter"] == "google_news" else None
            result.append(d)
        return {"profile_id": profile_id, "items": result, "as_of": now()}


@app.get("/api/v1/quiet")
def quiet(profile_id: str, limit: int = 50):
    return feed(profile_id=profile_id, tier="quiet", limit=limit)


@app.get("/api/v1/stories/{story_id}")
def story_detail(story_id: str, profile_id: str):
    with transaction() as db:
        row = db.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()
        score = db.execute("SELECT * FROM rankings WHERE story_id=? AND profile_id=?", (story_id, profile_id)).fetchone()
        if not row or not score:
            raise HTTPException(404, "Story not found for profile")
        d = rowdict(row)
        obs = rowdict(db.execute("SELECT * FROM observations WHERE id=?", (d["observation_id"],)).fetchone())
        d["observation"] = {k: obs[k] for k in ("source_url", "domain", "title", "snippet", "published_at", "observed_at", "provenance", "query", "price_minor", "currency", "availability")}
        d["what_changed_provenance"] = obs["provenance"]
        d["why_may_matter_provenance"] = "inferred"
        d["why_may_matter_evidence_ids"] = [d["observation_id"]]
        d["ranking"] = loads(score["explanation_json"], {})
        d["ripple"] = rowdict(db.execute("SELECT * FROM ripples WHERE story_id=? ORDER BY created_at DESC LIMIT 1", (story_id,)).fetchone()) if obs["adapter"] == "google_news" else None
        return d


@app.get("/api/v1/scans/{scan_id}")
def scan_status(scan_id: str):
    with transaction() as db:
        scan = db.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
        if not scan:
            raise HTTPException(404, "Scan not found")
        calls = db.execute("SELECT id,adapter,endpoint,params_redacted_json,status_code,latency_ms,result_count,credits,credits_source,provenance,error,created_at FROM provider_calls WHERE scan_id=? ORDER BY created_at", (scan_id,)).fetchall()
        output = rowdict(scan)
        output["scan_id"] = scan_id
        output["calls"] = [{**rowdict(c), "params_redacted": loads(c["params_redacted_json"], {})} for c in calls]
        return output


@app.get("/api/v1/calls")
def calls(scan_id: str):
    return scan_status(scan_id)["calls"]


@app.get("/api/v1/stories/{story_id}/rewind")
def rewind(story_id: str):
    with transaction() as db:
        row = db.execute("SELECT watch_id,observation_id FROM stories WHERE id=?", (story_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Story not found")
        obs = db.execute("SELECT source_url,adapter FROM observations WHERE id=?", (row["observation_id"],)).fetchone()
        rows = db.execute("""SELECT o.id,o.title,o.snippet,o.published_at,o.observed_at,o.provenance,o.source_url,o.price_minor,o.currency,o.availability
            FROM snapshots s JOIN observations o ON o.id=s.observation_id
            WHERE s.watch_id=? AND s.source_url=? AND o.adapter=? AND s.provenance=(SELECT provenance FROM observations WHERE id=?) ORDER BY s.observed_at DESC LIMIT 2""", (row["watch_id"], obs["source_url"], obs["adapter"], row["observation_id"])).fetchall()
        data = [rowdict(r) for r in reversed(rows)]
        if len(data) < 2:
            return {"available": False, "message": "No earlier snapshot captured. Scan again later to compare.", "snapshots": data}
        return {"available": True, "snapshots": data}


@app.post("/api/v1/stories/{story_id}/feedback", status_code=201)
def feedback(story_id: str, body: FeedbackCreate):
    with transaction() as db:
        if not db.execute("SELECT 1 FROM stories WHERE id=?", (story_id,)).fetchone():
            raise HTTPException(404, "Story not found")
        if not db.execute("SELECT 1 FROM profiles WHERE id=?", (body.profile_id,)).fetchone():
            raise HTTPException(404, "Profile not found")
        fid = uid("fb")
        db.execute("INSERT INTO feedback VALUES (?,?,?,?,?,?)", (fid, body.profile_id, story_id, body.action, body.note, now()))
        return {"id": fid, "profile_id": body.profile_id, "story_id": story_id, "action": body.action, "reweighting": "Feedback recorded; v0 weights are not automatically trained."}


@app.post("/api/v1/ripples/{ripple_id}/investigate", status_code=202)
def investigate_ripple(ripple_id: str):
    with transaction() as db:
        ripple = db.execute("SELECT * FROM ripples WHERE id=?", (ripple_id,)).fetchone()
        if not ripple:
            raise HTTPException(404, "Ripple not found")
        if datetime.fromisoformat(ripple["expires_at"]) < datetime.now(timezone.utc):
            db.execute("UPDATE ripples SET state='expired' WHERE id=?", (ripple_id,))
            raise HTTPException(410, "Ripple hypothesis expired")
        story = db.execute("SELECT watch_id,scan_id FROM stories WHERE id=?", (ripple["story_id"],)).fetchone()
        watch = watch_out(db.execute("SELECT * FROM watches WHERE id=?", (story["watch_id"],)).fetchone())
        query = ripple["followup_query"]
    try:
        endpoint, safe_params, credits, latency, status_code, results = search("google_search", query, watch["country"], watch["language"])
    except ProviderError as exc:
        raise HTTPException(exc.status_code or 503, str(exc))
    # The follow-up remains a hypothesis; search presence alone does not establish causality.
    call_id = uid("cal")
    with transaction() as db:
        db.execute("""INSERT INTO provider_calls
            (id,scan_id,watch_id,adapter,endpoint,params_redacted_json,status_code,latency_ms,result_count,credits,credits_source,provenance,error,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (call_id, story["scan_id"], watch["id"], "google_search", endpoint, dumps(safe_params), status_code, latency, len(results), credits, "documented_estimate", "live", None, now()))
        old_evidence = loads(ripple["evidence_json"], [])
        evidence = old_evidence + [{"call_id": call_id, "note": "Follow-up retrieved; inspect attached observations; causality not established."}]
        for raw in results[:10]:
            obs = normalize_result(raw, watch, "live", "google_search")
            if not obs:
                continue
            obs_id = uid("obs")
            db.execute("""INSERT INTO observations
                (id,scan_id,watch_id,adapter,source_url,domain,title,snippet,source_type,published_at,observed_at,content_hash,price_minor,currency,availability,query,payload_json,provenance)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (obs_id, story["scan_id"], watch["id"], "google_search", obs["source_url"], obs["domain"], obs["title"], obs["snippet"], obs["source_type"], obs["published_at"], obs["observed_at"], obs["content_hash"], None, None, None, obs["query"], dumps(obs["payload"]), "live"))
            evidence.append({"observation_id": obs_id, "url": obs["source_url"], "observed_at": obs["observed_at"]})
        db.execute("UPDATE ripples SET state='monitoring', evidence_json=? WHERE id=?", (dumps(evidence), ripple_id))
        return {"ripple_id": ripple_id, "state": "monitoring", "call": {"id": call_id, "endpoint": endpoint, "query": query, "status_code": status_code, "result_count": len(results), "credits_estimate": credits}, "results": [{"title": clean_text(r.get("title"), 300), "url": clean_text(r.get("link"), 1000), "snippet": clean_text(r.get("snippet"), 700)} for r in results[:5]], "interpretation": "Evidence to inspect; this does not prove the root event caused a follow-up."}


class NewsDeskRequest(BaseModel):
    profile_id: str
    query: str = Field(default="technology market news", min_length=2, max_length=200)
    country: str | None = Field(default=None, min_length=2, max_length=8)


class NewsRippleTraceRequest(BaseModel):
    profile_id: str
    followup_query: str = Field(min_length=2, max_length=200)
    country: str | None = Field(default=None, min_length=2, max_length=8)


class KeywordRankRequest(BaseModel):
    profile_id: str | None = None
    keyword: str = Field(min_length=2, max_length=200)
    domain: str = Field(min_length=3, max_length=200)
    country: str = Field(default="us", min_length=2, max_length=8)


@app.post("/api/v1/news")
def dedicated_news_desk(body: NewsDeskRequest):
    """Dedicated live News + Ripple Engine workflow, completely separate from Research."""
    with transaction() as db:
        profile_row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if profile_row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(profile_row)
        saved_ripples = [
            rowdict(r)
            for r in db.execute(
                """SELECT r.id, r.story_id, st.title AS story_title, r.hypothesis, r.mechanism,
                          r.predicted_signal, r.falsifier, r.followup_query, r.state, r.created_at, r.expires_at
                   FROM ripples r JOIN stories st ON st.id=r.story_id JOIN watches w ON w.id=st.watch_id
                   WHERE w.profile_id=? ORDER BY r.created_at DESC LIMIT 8""",
                (body.profile_id,),
            ).fetchall()
        ]

    effective_profile = {**profile, "country": body.country.strip().lower()} if body.country else profile
    context = build_personalization_context(effective_profile, intent="news")
    country_param = context["country_param"]
    country_name = context["country_name"]
    q_text = body.query.strip()
    news_query = q_text if country_name == "Unknown" or country_name.lower() in q_text.lower() else f"{q_text} {country_name}"

    try:
        if search is not _ORIGINAL_SEARCH:
            endpoint, safe_params, credits, latency, status_code, raw_items = search(
                "google_news", news_query, country_param, context["short_language"], None
            )
            freshness_label = "LIVE"
        else:
            endpoint, safe_params, credits, latency, status_code, raw_items, freshness_label = search_with_meta(
                "google_news", news_query, country_param, context["short_language"], None
            )
    except ProviderError as exc:
        safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
        logger.warning("Dedicated News provider error (status=%s): %s", exc.status_code, safe_err)
        raise HTTPException(exc.status_code or 503, safe_err)

    observed_at = now()
    interest_terms = {t for item in profile["preferences"].get("interests", []) for t in meaningful_terms(item)}
    q_terms = meaningful_terms(q_text)
    seen = set()
    stories = []
    for raw in raw_items:
        url = clean_text(raw.get("link") or raw.get("url"), 1000)
        can = canonical_url(url)
        if not can or can in seen:
            continue
        seen.add(can)
        title = clean_text(raw.get("title"), 500)
        snippet = clean_text(raw.get("snippet") or raw.get("description"), 1200)
        dom = urlparse(url).hostname or ""
        source_name = clean_text(raw.get("source") or dom, 120)
        published_at = raw.get("date") or raw.get("published_at") or raw.get("lastUpdated")
        thumb = clean_text(raw.get("thumbnail") or raw.get("image") or raw.get("icon"), 1000) or None
        category = classify_news_category(title, snippet)
        text_terms = meaningful_terms(f"{title} {snippet}")
        q_overlap = len(q_terms & text_terms) / max(len(q_terms), 1)
        i_overlap = len(interest_terms & text_terms) / max(len(interest_terms), 1) if interest_terms else 0.0
        recency = freshness_score(published_at)
        relevance = round(100 * (0.50 * q_overlap + 0.28 * recency + 0.22 * i_overlap), 1)
        ripple = generate_ripple_brief(title, snippet, dom, q_text, country_name, context["objective"])
        stories.append({
            "id": f"news_{stable_hash(can, observed_at)[:12]}",
            "title": title,
            "snippet": snippet,
            "url": url,
            "domain": dom,
            "source": source_name,
            "thumbnail": thumb,
            "category": category,
            "published_at": published_at,
            "observed_at": observed_at,
            "freshness": freshness_label,
            "relevance": relevance,
            "ripple": ripple,
        })
    stories.sort(key=lambda s: s["relevance"], reverse=True)
    stories = stories[:25]
    category_counts: dict[str, int] = {}
    for st in stories:
        category_counts[st["category"]] = category_counts.get(st["category"], 0) + 1
    distinct_domains = len({root_domain(s["domain"] or s["url"]) for s in stories if s.get("url")})
    return {
        "query": q_text,
        "localized_query": news_query,
        "searched_at": observed_at,
        "country": context["country"],
        "country_name": country_name,
        "language": context["language"],
        "distinct_domains": distinct_domains,
        "freshness": freshness_label,
        "category_counts": category_counts,
        "engine": {"adapter": "google_news", "endpoint": endpoint, "params": safe_params, "status_code": status_code, "latency_ms": latency, "result_count": len(stories), "credits": credits},
        "stories": stories,
        "saved_ripples": saved_ripples,
    }


@app.post("/api/v1/news/ripple/trace")
def trace_news_ripple(body: NewsRippleTraceRequest):
    """Run a live web check against a Ripple hypothesis follow-up query."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(row)
    country_param = (body.country or profile.get("country") or "us").strip().lower()
    if country_param == "unknown":
        country_param = "us"
    try:
        if search is not _ORIGINAL_SEARCH:
            endpoint, safe_params, credits, latency, status_code, results = search(
                "google_search", body.followup_query, country_param, profile.get("language", "en"), None
            )
            freshness = "LIVE"
        else:
            endpoint, safe_params, credits, latency, status_code, results, freshness = search_with_meta(
                "google_search", body.followup_query, country_param, profile.get("language", "en"), None
            )
    except ProviderError as exc:
        safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
        raise HTTPException(exc.status_code or 503, safe_err)
    return {
        "query": body.followup_query,
        "freshness": freshness,
        "status_code": status_code,
        "latency_ms": latency,
        "note": "Live search evidence to inspect; search presence alone does not prove causality.",
        "results": [
            {"title": clean_text(r.get("title"), 300), "url": clean_text(r.get("link"), 1000), "domain": urlparse(r.get("link") or "").hostname or "", "snippet": clean_text(r.get("snippet"), 600)}
            for r in results[:6] if r.get("link")
        ],
    }


@app.post("/api/v1/keyword-rank")
def check_keyword_rank(body: KeywordRankRequest):
    """Find a domain's exact Google ranking position within Top 20 results for a keyword & country."""
    target_dom = root_domain(body.domain.strip().lower())
    if not target_dom or "." not in target_dom:
        raise HTTPException(422, "Enter a valid website domain (e.g. scrapingdog.com or example.in)")
    country_param = body.country.strip().lower()
    if country_param == "unknown":
        country_param = "us"
    meta = COUNTRY_META.get(country_param, {"code": country_param.upper(), "name": country_param.upper(), "language": f"en-{country_param.upper()}"})
    short_lang = "en"
    all_rows = []
    seen_urls = set()
    matched = None
    calls = []

    for page_idx in (0, 1):
        try:
            if search is not _ORIGINAL_SEARCH:
                ep, sp, cr, lat, st, raw = search("google_search", body.keyword, country_param, short_lang, {"page": page_idx})
                freshness = "LIVE"
            else:
                ep, sp, cr, lat, st, raw, freshness = search_with_meta("google_search", body.keyword, country_param, short_lang, {"page": page_idx})
            calls.append({"page": page_idx + 1, "status_code": st, "latency_ms": lat, "result_count": len(raw), "freshness": freshness})
        except ProviderError as exc:
            safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
            if page_idx == 0:
                raise HTTPException(exc.status_code or 503, safe_err)
            break

        for r in raw:
            url = clean_text(r.get("link"), 1000)
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            pos = len(all_rows) + 1
            dom = root_domain(url)
            disp_raw = clean_text(r.get("displayed_link") or "", 500)
            disp_base = disp_raw.split(" › ")[0].strip() if disp_raw else ""
            disp_dom = root_domain(disp_base) if disp_base else ""
            if (dom == "google.com" or not dom) and disp_dom:
                dom = disp_dom
                if url.startswith("https://www.google.com/url") and disp_base.startswith("http"):
                    url = disp_base
            is_match = dom == target_dom or dom.endswith("." + target_dom)
            entry = {
                "position": pos,
                "domain": dom,
                "url": url,
                "title": clean_text(r.get("title"), 300),
                "snippet": clean_text(r.get("snippet"), 500),
                "is_target": is_match,
            }
            all_rows.append(entry)
            if is_match and matched is None:
                matched = entry
            if len(all_rows) >= 20:
                break
        if matched is not None or len(all_rows) >= 20 or not raw:
            break

    return {
        "keyword": body.keyword,
        "target_domain": target_dom,
        "country": meta["code"],
        "country_name": meta["name"],
        "checked_at": now(),
        "total_checked": len(all_rows),
        "found": matched is not None,
        "position": matched["position"] if matched else None,
        "matched_url": matched["url"] if matched else None,
        "matched_title": matched["title"] if matched else None,
        "matched_snippet": matched["snippet"] if matched else None,
        "calls": calls,
        "top_results": all_rows[:20],
    }


class ConvergenceRequest(BaseModel):
    profile_id: str
    entity: str = Field(min_length=2, max_length=160)
    kind: str = Field(default="auto", pattern="^(auto|company|product)$")
    domain: str | None = Field(default=None, max_length=120)
    ticker: str | None = Field(default=None, max_length=40)
    x_handle: str | None = Field(default=None, max_length=60)
    country: str | None = Field(default=None, min_length=2, max_length=8)


@app.post("/api/v1/intelligence/converge")
def intelligence_convergence(body: ConvergenceRequest):
    """Run multi-dimension Signal Convergence (AI Search, Ads, LinkedIn, Patents, Finance, Reviews/Offers, Social)."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(row)

    eff_profile = {**profile, "country": body.country.strip().lower()} if body.country else profile
    ctx = build_personalization_context(eff_profile, intent="convergence")
    country_param = ctx["country_param"]
    lang = ctx["short_language"]
    entity = body.entity.strip()
    asin = extract_asin(entity)
    is_product = body.kind == "product" or bool(asin) or any(
        w in entity.lower() for w in ("iphone", "samsung", "galaxy", "pixel", "macbook", "laptop", "watch", "buds", "headphones", "tv", "phone")
    )

    adapters = (
        ["google_search", "google_ai_mode", "google_news", "amazon_search", "google_play", "youtube_search"]
        if is_product
        else ["google_search", "google_ai_mode", "google_news", "google_ads_transparency", "linkedin_company", "linkedin_jobs", "google_patents", "x_profile", "youtube_search"]
    )
    if body.ticker:
        adapters.append("google_finance")

    def run_dim(adapter):
        watch_arg = None
        if adapter == "google_ads_transparency":
            watch_arg = {"domain": body.domain, "text": entity}
        elif adapter == "google_finance" and body.ticker:
            watch_arg = {"ticker": body.ticker}
        elif adapter == "x_profile":
            watch_arg = {"handle": body.x_handle}
        elif adapter == "amazon_product" and asin:
            watch_arg = {"anchor": asin}
        try:
            if search is not _ORIGINAL_SEARCH:
                ep, sp, cr, lat, st, res = search(adapter, entity, country_param, lang, watch_arg)
                fresh = "LIVE"
            else:
                ep, sp, cr, lat, st, res, fresh = search_with_meta(adapter, entity, country_param, lang, watch_arg)
            return {"adapter": adapter, "endpoint": ep, "status_code": st, "latency_ms": lat, "result_count": len(res), "freshness": fresh, "error": None, "results": res}
        except ProviderError as exc:
            safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
            return {"adapter": adapter, "endpoint": PROVIDERS[adapter]["endpoint"], "status_code": exc.status_code, "latency_ms": None, "result_count": 0, "freshness": "UNKNOWN", "error": safe_err, "results": []}

    with ThreadPoolExecutor(max_workers=len(adapters)) as pool:
        rows = list(pool.map(run_dim, adapters))

    # For product queries, enrich with Amazon Product (embedded reviews) + Amazon Offers!
    discovered_asin = asin
    if is_product and not discovered_asin:
        amz_s = next((r for r in rows if r["adapter"] == "amazon_search"), None)
        for item in (amz_s or {}).get("results", []):
            discovered_asin = extract_asin(item.get("asin")) or extract_asin(item.get("link"))
            if discovered_asin:
                break
    if is_product and discovered_asin:
        for extra_adapter in ("amazon_product", "amazon_offers"):
            try:
                if search is not _ORIGINAL_SEARCH:
                    ep, sp, cr, lat, st, res = search(extra_adapter, entity, country_param, lang, {"anchor": discovered_asin})
                    fresh = "LIVE"
                else:
                    ep, sp, cr, lat, st, res, fresh = search_with_meta(extra_adapter, entity, country_param, lang, {"anchor": discovered_asin})
                rows.append({"adapter": extra_adapter, "endpoint": ep, "status_code": st, "latency_ms": lat, "result_count": len(res), "freshness": fresh, "error": None, "results": res})
            except ProviderError as exc:
                safe_err = re.sub(r"api_key=[^&\s]+", "api_key=REDACTED", str(exc))
                rows.append({"adapter": extra_adapter, "endpoint": PROVIDERS[extra_adapter]["endpoint"], "status_code": exc.status_code, "latency_ms": None, "result_count": 0, "freshness": "UNKNOWN", "error": safe_err, "results": []})

    by_adapter = {r["adapter"]: r["results"] for r in rows}
    g_raw = by_adapter.get("google_search") or []
    raw_ai_ov = g_raw[0].get("_ai_overview") if g_raw and isinstance(g_raw[0], dict) else None
    serp_sources = [{"domain": root_domain(x.get("link")), "title": x.get("title"), "position": x.get("position"), "url": x.get("link")} for x in g_raw if x.get("link")]
    ai_search = compute_ai_search_intelligence(entity, serp_sources, raw_ai_ov, by_adapter.get("google_ai_mode") or [])

    amz_prod = by_adapter.get("amazon_product") or []
    reviews = amz_prod[0].get("customer_reviews") or [] if amz_prod and isinstance(amz_prod[0], dict) else []
    dist = amz_prod[0].get("ratings_distribution") or [] if amz_prod and isinstance(amz_prod[0], dict) else []
    ai_rev = amz_prod[0].get("ai_summarized_review") if amz_prod and isinstance(amz_prod[0], dict) else None
    offers = by_adapter.get("amazon_offers") or []
    customer_pain = compute_customer_pain_intelligence(entity, reviews, offers, dist, ai_rev) if (is_product or reviews or offers) else None

    li_co = by_adapter.get("linkedin_company") or []
    li_jobs = by_adapter.get("linkedin_jobs") or []
    linkedin_intel = compute_linkedin_intelligence(entity, li_co, li_jobs) if (li_co or li_jobs) else None

    ads_res = by_adapter.get("google_ads_transparency") or []
    ads_total = ads_res[0].get("total_ads", 0) if ads_res and isinstance(ads_res[0], dict) else 0
    patents = by_adapter.get("google_patents") or []
    finance = (by_adapter.get("google_finance") or [None])[0]
    x_prof = (by_adapter.get("x_profile") or [None])[0]
    yt_res = by_adapter.get("youtube_search") or []
    news_res = by_adapter.get("google_news") or []
    play_res = by_adapter.get("google_play") or []

    all_sources = []
    for r in rows:
        for item in r["results"][:6]:
            if isinstance(item, dict) and item.get("link"):
                all_sources.append({"title": item.get("title"), "url": item.get("link"), "adapter": r["adapter"], "snippet": item.get("snippet")})

    dims = [
        {"name": "Search & AI Overview", "active": bool(g_raw or ai_search.get("has_ai_mode")), "summary": f"{len(g_raw)} SERPs · {len(ai_search.get('ai_cited_domains') or [])} AI citations"},
        {"name": "News Coverage", "active": len(news_res) > 0, "summary": f"{len(news_res)} recent Google News stories"},
        {"name": "Ads Transparency", "active": ads_total > 0, "summary": f"{ads_total} Google ad creatives detected" if "google_ads_transparency" in adapters else "Not applicable for product"},
        {"name": "LinkedIn Hiring & Co.", "active": bool(li_co or li_jobs), "summary": f"{len(li_jobs)} open roles" if (li_co or li_jobs) else "Not run for product"},
        {"name": "Google Patents", "active": len(patents) > 0, "summary": f"{len(patents)} patent filings observed" if "google_patents" in adapters else "Not run for product"},
        {"name": "Social Early Warning", "active": bool(yt_res or x_prof), "summary": f"{len(yt_res)} creator discussions" + (f" · {x_prof.get('username')}" if x_prof else "")},
    ]
    if is_product:
        dims.append({"name": "Customer Reviews & Offers", "active": bool(reviews or offers or play_res), "summary": f"{len(reviews)} reviews · {len(offers)} seller offers · {len(play_res)} apps"})
    if finance:
        dims.append({"name": "Google Finance", "active": True, "summary": finance.get("snippet") or finance.get("title")})

    convergence = compute_signal_convergence(entity, dims, all_sources)

    return {
        "entity": entity,
        "kind": "product" if is_product else "company",
        "country": ctx["country"],
        "country_name": ctx["country_name"],
        "checked_at": now(),
        "convergence": convergence,
        "ai_search": ai_search,
        "ads": {"total_results": ads_total, "creatives": ads_res[:8]},
        "linkedin": linkedin_intel,
        "patents": patents[:8],
        "finance": finance,
        "customer_pain": customer_pain,
        "social": {"x_profile": x_prof, "creator_mentions_count": len(yt_res), "top_mentions": yt_res[:5], "play_apps": play_res[:4]},
        "engines": [{k: r[k] for k in ("adapter", "endpoint", "status_code", "latency_ms", "result_count", "freshness", "error")} for r in rows],
        "evidence": all_sources[:18],
    }


# ---------------------------------------------------------------------------
# Influencer Evaluator Route
# ---------------------------------------------------------------------------

class InfluencerCandidate(BaseModel):
    handle: str = Field(min_length=1, max_length=120)
    display_name: str | None = None
    platform: str = Field(default="youtube", pattern="^(youtube|instagram|x|tiktok)$")
    supplied_followers: int | None = None
    supplied_avg_views: int | None = None
    supplied_audience_match_pct: float | None = None
    fee: float | None = Field(default=None, ge=0)
    engagement_note: str | None = None
    evidence_links: list[str] = Field(default_factory=list)
    profile_url: str | None = None


class InfluencerEvalRequest(BaseModel):
    profile_id: str
    product: str = Field(min_length=2, max_length=200)
    price: str | None = None
    target_audience: str = Field(min_length=4, max_length=400)
    goal: str = Field(default="sales", pattern="^(sales|leads|awareness|hybrid)$")
    budget: float | None = Field(default=None, ge=0)
    platform: str = Field(default="youtube", max_length=40)
    candidates: list[InfluencerCandidate] = Field(min_length=1, max_length=10)


class InfluencerDiscoverRequest(BaseModel):
    profile_id: str
    category: str = Field(default="tech", min_length=2, max_length=80)
    platform: str = Field(default="youtube", pattern="^(youtube|instagram)$")
    limit: int = Field(default=10, ge=1, le=10)


def _fetch_creator_live_stats(
    handle: str,
    platform: str,
    ctx: dict,
    *,
    display_name: str | None = None,
    fee: float | None = None,
    supplied_followers: int | None = None,
    supplied_avg_views: int | None = None,
    supplied_audience_match_pct: float | None = None,
    engagement_note: str | None = None,
    evidence_links: list[str] | None = None,
    profile_url: str | None = None,
) -> dict:
    """Shared live creator fetcher across YouTube search/channel and Instagram profile adapters."""
    handle_clean = str(handle).strip().lstrip("@")
    result: dict = {
        "handle": handle,
        "display_name": display_name or handle_clean,
        "platform": platform,
        "fee": fee,
        "supplied_followers": supplied_followers,
        "supplied_avg_views": supplied_avg_views,
        "supplied_audience_match_pct": supplied_audience_match_pct,
        "engagement_note": engagement_note,
        "evidence_links": evidence_links or [],
        "profile_url": profile_url,
    }

    if platform == "youtube":
        try:
            _, _, _, _, _st, search_res = search(
                "youtube_search", handle_clean,
                ctx["country_param"], ctx["short_language"],
            )
            views: list[int] = []
            profile_pic: str | None = None
            subs_from_search: int | None = None
            sample_videos: list[dict] = []

            for item in (search_res or []):
                if item.get("channel_match"):
                    raw_subs = item.get("subscribers_raw") or item.get("subscribers")
                    if raw_subs:
                        subs_from_search = parse_compact_metric(str(raw_subs))
                    profile_pic = item.get("thumbnail")
                else:
                    raw_v = item.get("views")
                    if raw_v:
                        v = parse_compact_metric(str(raw_v))
                        if v:
                            views.append(v)
                    if item.get("link"):
                        sample_videos.append({
                            "title": item.get("title"),
                            "link": item.get("link"),
                            "views": item.get("views"),
                            "published_date": item.get("published_date"),
                        })

            result["recent_video_views"] = views[:15]
            if subs_from_search:
                result["live_followers"] = subs_from_search
            result["avatar"] = profile_pic
            result["sample_videos"] = sample_videos[:5]
        except ProviderError as exc:
            logger.warning("youtube_search failed for %s: %s", handle_clean, exc)

        try:
            _, _, _, _, _st2, ch_res = search(
                "youtube_channel", handle_clean,
                ctx["country_param"], ctx["short_language"],
            )
            if ch_res:
                r0 = ch_res[0]
                exact_subs = r0.get("subscribers_exact")
                if exact_subs and 0 < int(exact_subs) <= 500_000_000:
                    result["live_followers"] = int(exact_subs)
                elif not result.get("live_followers") and r0.get("subscribers_text"):
                    parsed_subs = parse_compact_metric(r0.get("subscribers_text"))
                    if parsed_subs and parsed_subs <= 500_000_000:
                        result["live_followers"] = parsed_subs
                result["bio_or_description"] = r0.get("description")
                result["channel_id"] = r0.get("channel_id")
                if not display_name and r0.get("channel_name"):
                    result["display_name"] = r0["channel_name"]
                result["recent_titles"] = [v.get("title") for v in result.get("sample_videos") or [] if v.get("title")]
        except ProviderError as exc:
            logger.warning("youtube_channel failed for %s: %s", handle_clean, exc)

    elif platform == "instagram":
        try:
            _, _, _, _, _st, ig_res = search(
                "instagram_profile", handle_clean,
                ctx["country_param"], ctx["short_language"],
            )
            if ig_res:
                r0 = ig_res[0]
                result["live_followers"] = r0.get("followers_count")
                avg_reel = r0.get("avg_reel_views")
                if avg_reel:
                    result["live_avg_views"] = avg_reel
                result["bio_or_description"] = r0.get("bio")
                result["recent_captions"] = r0.get("recent_captions") or []
                result["avatar"] = r0.get("avatar")
                result["is_verified"] = r0.get("is_verified")
                ig_parts = []
                if r0.get("avg_likes") is not None:
                    ig_parts.append(f"Avg likes: {int(r0['avg_likes']):,}")
                if r0.get("avg_comments") is not None:
                    ig_parts.append(f"Avg comments: {int(r0['avg_comments']):,}")
                if ig_parts and not result.get("engagement_note"):
                    result["engagement_note"] = " · ".join(ig_parts)
        except ProviderError as exc:
            logger.warning("instagram_profile failed for %s: %s", handle_clean, exc)

    return result


@app.post("/api/v1/influencers/discover")
def discover_influencers_route(body: InfluencerDiscoverRequest):
    """Discover the top 10 creators/influencers in a selected category for evaluation."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(row)
    ctx = build_personalization_context(profile, intent="influencer_discover")

    live_items: list[dict] = []
    if body.platform == "youtube":
        try:
            _, _, _, _, _st, yt_res = search(
                "youtube_search",
                f"best {body.category} creators reviews",
                ctx["country_param"],
                ctx["short_language"],
            )
            for item in yt_res or []:
                ch = item.get("channel") if isinstance(item.get("channel"), dict) else {}
                ch_link = ch.get("link") or ""
                handle = ""
                if "/@" in ch_link:
                    handle = "@" + ch_link.split("/@", 1)[1].split("/", 1)[0].split("?", 1)[0]
                elif ch.get("name"):
                    handle = "@" + "".join(c for c in str(ch["name"]) if c.isalnum() or c == "_")
                if handle and len(handle) > 2:
                    live_items.append({
                        "handle": handle,
                        "display_name": ch.get("name") or handle,
                        "profile_url": ch_link or None,
                        "why_shortlisted": item.get("title") or f"Live YouTube {body.category} creator",
                    })
        except ProviderError as exc:
            logger.warning("youtube_search discovery failed for %s: %s", body.category, exc)

    return discover_category_creators(
        category=body.category,
        platform=body.platform,
        live_search_items=live_items,
        limit=body.limit,
    )


@app.post("/api/v1/influencers/evaluate")
def evaluate_influencers_route(body: InfluencerEvalRequest):
    """Fetch live YouTube/Instagram creator stats and evaluate influencers on real performance."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(row)
    ctx = build_personalization_context(profile, intent="influencer_eval")

    max_workers = min(len(body.candidates) * 2, 12)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        enriched = list(pool.map(
            lambda cand: _fetch_creator_live_stats(
                cand.handle,
                cand.platform,
                ctx,
                display_name=cand.display_name,
                fee=cand.fee,
                supplied_followers=cand.supplied_followers,
                supplied_avg_views=cand.supplied_avg_views,
                supplied_audience_match_pct=cand.supplied_audience_match_pct,
                engagement_note=cand.engagement_note,
                evidence_links=cand.evidence_links,
                profile_url=cand.profile_url,
            ),
            body.candidates,
        ))

    business = {
        "product": body.product,
        "price": body.price,
        "target_audience": body.target_audience,
        "goal": body.goal,
        "budget": body.budget or 0.0,
        "platform": body.platform,
    }
    return evaluate_influencers(business, enriched)


class CreatorAuditRequest(BaseModel):
    profile_id: str
    handle: str = Field(min_length=1, max_length=120)
    platform: str = Field(default="youtube", pattern="^(youtube|instagram)$")
    niche: str = Field(default="tech", min_length=2, max_length=120)
    peer_handles: list[str] = Field(default_factory=list, max_length=3)
    supplied_followers: int | None = None
    supplied_avg_views: int | None = None
    retention_pct: float | None = Field(default=None, ge=0, le=100)
    core_audience_pct: float | None = Field(default=None, ge=0, le=100)


@app.post("/api/v1/creators/audit")
def audit_creator_route(body: CreatorAuditRequest, authorization: str | None = Header(default=None)):
    """Audit an individual creator's own channel performance, fair sponsorship rate card, peer benchmarks & sponsor leads."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        _require_auth_session(db, body.profile_id, authorization)
        profile = profile_out(row)
    ctx = build_personalization_context(profile, intent="influencer_eval")

    clean_peers = [p.strip() for p in body.peer_handles if p and p.strip()][:3]

    def fetch_sponsors() -> list[dict]:
        leads: list[dict] = []
        try:
            q = f"{body.niche} brands sponsoring {body.platform} creators {ctx['country_name']}"
            _, _, _, _, _, web_res = search("google_search", q, ctx["country_param"], ctx["short_language"])
            for item in (web_res or [])[:5]:
                if item.get("title") and item.get("link"):
                    leads.append({
                        "title": item.get("title"),
                        "link": item.get("link"),
                        "domain": root_domain(item.get("link") or ""),
                        "snippet": item.get("snippet"),
                    })
        except ProviderError as exc:
            logger.warning("sponsor discovery failed for %s: %s", body.niche, exc)
        return leads

    with ThreadPoolExecutor(max_workers=6) as pool:
        self_fut = pool.submit(
            _fetch_creator_live_stats,
            body.handle,
            body.platform,
            ctx,
            supplied_followers=body.supplied_followers,
            supplied_avg_views=body.supplied_avg_views,
        )
        peer_futs = [pool.submit(_fetch_creator_live_stats, ph, body.platform, ctx) for ph in clean_peers]
        sponsor_fut = pool.submit(fetch_sponsors)

        creator_data = self_fut.result()
        peers_data = [f.result() for f in peer_futs]
        sponsor_leads = sponsor_fut.result()

    return audit_creator_brand(
        niche=body.niche,
        country=ctx["country"],
        creator=creator_data,
        peers=peers_data,
        sponsor_leads=sponsor_leads,
        retention_pct=body.retention_pct,
        core_audience_pct=body.core_audience_pct,
    )


class TruthEngagementRequest(BaseModel):
    profile_id: str
    handle: str | None = Field(default=None, max_length=120)
    video_url: str | None = Field(default=None, max_length=300)


@app.post("/api/v1/creators/truth-engagement")
def truth_engagement_route(body: TruthEngagementRequest):
    """Audit real vs bot/passive engagement using YouTube Video (97.6%) and YouTube Comments (98.9%) APIs."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(row)
    ctx = build_personalization_context(profile, intent="truth_engagement")

    target_url = (body.video_url or "").strip()
    if not target_url and body.handle:
        handle_clean = body.handle.strip()
        try:
            _, _, _, _, _st, yt_res = search(
                "youtube_search", handle_clean,
                ctx["country_param"], ctx["short_language"],
            )
            for item in yt_res or []:
                if isinstance(item, dict) and item.get("link") and ("watch?v=" in str(item["link"]) or "youtu.be/" in str(item["link"]) or "/shorts/" in str(item["link"])):
                    target_url = str(item["link"])
                    break
        except ProviderError as exc:
            logger.warning("youtube_search for truth-engagement failed for %s: %s", handle_clean, exc)

    if not target_url:
        return compute_truth_engagement(None, [], handle=body.handle, video_url=None)

    def fetch_vid():
        try:
            _, _, _, _, _s, res = search("youtube_video", target_url, ctx["country_param"], ctx["short_language"])
            return res[0] if res else {}
        except ProviderError as exc:
            logger.warning("youtube_video failed for %s: %s", target_url, exc)
            return {}

    def fetch_comments():
        try:
            _, _, _, _, _s, res = search("youtube_comments", target_url, ctx["country_param"], ctx["short_language"])
            return res or []
        except ProviderError as exc:
            logger.warning("youtube_comments failed for %s: %s", target_url, exc)
            return []

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_vid = pool.submit(fetch_vid)
        f_com = pool.submit(fetch_comments)
        vid_stats = f_vid.result()
        comments = f_com.result()

    return compute_truth_engagement(vid_stats, comments, handle=body.handle, video_url=target_url)


class StockCheckRequest(BaseModel):
    profile_id: str
    query_or_url: str = Field(min_length=2, max_length=300)


@app.post("/api/v1/products/stock-check")
def product_stock_check(body: StockCheckRequest):
    """Check live Amazon stock status (in_stock, low_stock, out_of_stock) for a product ASIN, URL, or query."""
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(row)
    ctx = build_personalization_context(profile, intent="products")

    asin = extract_asin(body.query_or_url)
    title = None
    url = None
    if not asin:
        try:
            _, _, _, _, _st, sr = search("amazon_search", body.query_or_url.strip(), ctx["country_param"], ctx["short_language"])
            for item in sr or []:
                asin = extract_asin(item.get("asin")) or extract_asin(item.get("url") or item.get("link"))
                if asin:
                    title = item.get("title")
                    url = item.get("url") or item.get("link")
                    break
        except ProviderError as exc:
            logger.warning("stock-check amazon_search failed: %s", exc)

    if not asin:
        return {
            "asin": None,
            "title": body.query_or_url.strip(),
            "url": None,
            "price": None,
            "availability": "unknown",
            "availability_text": "Could not find an Amazon ASIN for this product.",
            "seller": None,
        }

    try:
        _, _, _, _, _st, prod = search("amazon_product", asin, ctx["country_param"], ctx["short_language"], {"anchor": asin})
        p0 = (prod or [{}])[0]
        raw_av = p0.get("availability_status") or p0.get("availability")
        return {
            "asin": asin,
            "title": p0.get("title") or title or asin,
            "url": p0.get("link") or url or f"https://www.amazon.{ {'in': 'in', 'gb': 'co.uk'}.get(ctx['country_param'], 'com') }/dp/{asin}",
            "price": p0.get("price"),
            "availability": _normalize_availability(raw_av),
            "availability_text": clean_text(raw_av, 120) or "Availability not reported",
            "seller": p0.get("seller") or "Amazon",
        }
    except ProviderError as exc:
        logger.warning("stock-check amazon_product failed for %s: %s", asin, exc)
        return {
            "asin": asin,
            "title": title or asin,
            "url": url,
            "price": None,
            "availability": "unknown",
            "availability_text": "Live stock check temporarily unavailable.",
            "seller": "Amazon",
        }


FRONTEND_DIST_DIR = Path(
    os.getenv("FRONTEND_DIST_DIR", str(Path(__file__).resolve().parents[2] / "frontend" / "dist"))
)
if FRONTEND_DIST_DIR.is_dir():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(FRONTEND_DIST_DIR.resolve()):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST_DIR / "index.html")
