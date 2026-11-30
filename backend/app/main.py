import hashlib
import logging
import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from .db import dumps, init_db, loads, transaction
from .scoring import rank_story
from .scrapingdog import PROVIDERS, ProviderError, request_params, search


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
    label: str = Field(min_length=1, max_length=80)
    profile_type: str = Field(default="business", pattern="^(business|individual)$")
    objective: str = Field(default="business", pattern="^(business|trend|news|product)$")
    country: str = Field(default="in", min_length=2, max_length=2)
    language: str = Field(default="en", min_length=2, max_length=5)
    interests: list[str] = Field(default_factory=list, max_length=20)
    entities: list[str] = Field(default_factory=list, max_length=20)


class ProfileUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    objective: str | None = Field(default=None, pattern="^(business|trend|news|product)$")
    country: str | None = Field(default=None, min_length=2, max_length=2)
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
    mode: str = Field(default="web", pattern="^(web|trends|products|jobs)$")
    engines: list[str] | None = Field(default=None, min_length=1, max_length=4)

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
        allowed = set(PROVIDERS)
        if value is not None and (len(set(value)) != len(value) or not set(value) <= allowed):
            raise ValueError("Choose unique supported research engines")
        return value


class FeedbackCreate(BaseModel):
    profile_id: str
    action: str = Field(pattern="^(relevant|irrelevant|save|done|snooze)$")
    note: str | None = Field(default=None, max_length=300)


@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield


app = FastAPI(title="BotherHub API", version="0.1.0", lifespan=lifespan)
logger = logging.getLogger("botherhub")
origins = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH"], allow_headers=["Content-Type"])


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
        found = re.search(r"([A-Z0-9]{10})(?:[/?]|$)", anchor.upper())
        asin = found.group(1) if found else "B0DEMO1234"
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


def normalize_result(item, watch, provenance, adapter):
    if adapter == "amazon_product":
        found = re.search(r"([A-Z0-9]{10})(?:[/?]|$)", watch["anchor"].upper())
        asin = found.group(1) if found else clean_text(item.get("asin"), 20)
        amazon_domain = {"us": "com", "gb": "co.uk"}.get(watch["country"], watch["country"])
        url = f"https://www.amazon.{amazon_domain}/dp/{asin}" if asin else ""
    else:
        url = clean_text(item.get("link") or item.get("product_link") or item.get("url"), 1000)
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
    raw_availability = clean_text(item.get("availability_status"), 100).lower() if adapter == "amazon_product" else ""
    availability = "in_stock" if raw_availability == "in stock" or raw_availability == "available" else "out_of_stock" if any(x in raw_availability for x in ("out of stock", "unavailable", "temporarily out")) else "unknown"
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


def score_and_store(db, story, observation, watch):
    profiles = db.execute("SELECT * FROM profiles").fetchall()
    for profile_row in profiles:
        p = profile_out(profile_row)
        w = dict(watch)
        obs = dict(observation)
        obs["event_kind"] = story["event_kind"]
        score = rank_story(p, w, obs)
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
    """Search live public sources, then connect the evidence to this profile's saved context."""
    asin = re.search(r"(?:/DP/|/GP/PRODUCT/)?([A-Z0-9]{10})(?:[/?]|$)", body.query.upper())
    mode_engines = {
        "web": ["google_search", "google_news"],
        "trends": ["google_trends", "google_search"],
        "products": ["amazon_product"] if asin else ["google_shopping"],
        "jobs": ["google_jobs"],
    }
    engines = body.engines or mode_engines[body.mode]
    if "amazon_product" in engines and not asin:
        raise HTTPException(422, "Amazon Product search needs an exact ASIN or Amazon product URL")

    with transaction() as db:
        profile_row = db.execute("SELECT * FROM profiles WHERE id=?", (body.profile_id,)).fetchone()
        if not profile_row:
            raise HTTPException(404, "Profile not found")
        profile = profile_out(profile_row)
        watches = [watch_out(row) for row in db.execute(
            "SELECT * FROM watches WHERE profile_id=? AND active=1 ORDER BY created_at DESC", (body.profile_id,)
        ).fetchall()]

    country_names = {"in": "India", "us": "United States", "gb": "United Kingdom"}
    country_name = country_names.get(profile["country"], profile["country"].upper())
    localized_query = f"{body.query} {country_name}"

    def fetch_engine(adapter):
        endpoint = PROVIDERS[adapter]["endpoint"]
        request_query = body.query if adapter in {"google_trends", "google_shopping"} else localized_query
        params = {}
        try:
            params = request_params(adapter, request_query, profile["country"], profile["language"], {"anchor": body.query})
            actual_endpoint, safe_params, credits, latency, status_code, results = search(
                adapter, request_query, profile["country"], profile["language"],
                {"anchor": body.query} if adapter == "amazon_product" else None,
            )
            return {"adapter": adapter, "endpoint": actual_endpoint, "params": safe_params,
                    "status_code": status_code, "latency_ms": latency, "result_count": len(results),
                    "credits": credits, "credits_source": "documented_estimate", "error": None,
                    "results": results}
        except ProviderError as exc:
            return {"adapter": adapter, "endpoint": endpoint, "params": params,
                    "status_code": exc.status_code, "latency_ms": None, "result_count": 0,
                    "credits": None, "credits_source": "documented_estimate", "error": str(exc),
                    "results": []}

    with ThreadPoolExecutor(max_workers=len(engines)) as pool:
        engine_rows = list(pool.map(fetch_engine, engines))

    # Merge duplicate URLs while retaining which engines surfaced each page.
    merged = {}
    observed_at = now()
    for engine in engine_rows:
        for item in engine["results"]:
            url = clean_text(item.get("link") or item.get("product_link") or item.get("url"), 1000)
            if engine["adapter"] == "amazon_product" and asin:
                amazon_domain = {"us": "com", "gb": "co.uk"}.get(profile["country"], profile["country"])
                url = f"https://www.amazon.{amazon_domain}/dp/{asin.group(1)}"
            if engine["adapter"] == "google_jobs" and not url:
                job_query = " ".join(filter(None, [item.get("title"), item.get("company_name"), localized_query]))
                url = "https://www.google.com/search?" + urlencode({"ibp": "htl;jobs", "q": job_query})
            canonical = canonical_url(url)
            if not canonical:
                continue
            entry = merged.get(canonical)
            if not entry:
                entry = {"url": url, "canonical": canonical, "title": clean_text(item.get("title") or item.get("main_title"), 500),
                         "snippet": clean_text(item.get("snippet") or item.get("description") or item.get("summary"), 1600),
                         "domain": urlparse(url).hostname or "", "published_at": item.get("date") or item.get("published_at"),
                         "observed_at": observed_at, "engines": [], "price": item.get("price") or item.get("extracted_price"),
                         "availability": item.get("availability_status"), "seller": item.get("seller") or item.get("source"),
                         "rating": item.get("rating"), "reviews": item.get("reviews"),
                         "company": item.get("company_name"), "location": item.get("location"),
                         "job_extensions": item.get("extensions") if engine["adapter"] == "google_jobs" else None,
                         "trend_series": item.get("trend_series"), "metric_value": item.get("metric_value"),
                         "metric_change": item.get("metric_change"), "metric_label": item.get("metric_label"), "provenance": "live"}
                merged[canonical] = entry
            if engine["adapter"] not in entry["engines"]:
                entry["engines"].append(engine["adapter"])
            if not entry["snippet"]:
                entry["snippet"] = clean_text(item.get("snippet") or item.get("description") or item.get("summary"), 1600)

    query_terms = {term.lower() for term in re.findall(r"[\w]+", body.query) if len(term) > 2}
    interest_terms = {term.lower() for item in profile["preferences"].get("interests", [])
                      for term in re.findall(r"[\w]+", item) if len(term) > 2}
    context_terms = interest_terms | {term.lower() for watch in watches
                                      for term in re.findall(r"[\w]+", " ".join([watch["label"], watch["anchor"], watch.get("topic") or ""]))
                                      if len(term) > 2}
    for item in merged.values():
        text = f"{item['title']} {item['snippet']}".lower()
        matched = len(query_terms & set(re.findall(r"[\w]+", text)))
        query_match = matched / max(len(query_terms), 1)
        context_match = len(context_terms & set(re.findall(r"[\w]+", text))) / max(len(context_terms), 1) if context_terms else 0
        published = item.get("published_at")
        freshness = .5
        if published:
            try:
                stamp = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                freshness = max(0, min(1, 2 ** (-max(0, (datetime.now(timezone.utc) - stamp).total_seconds()) / 259200)))
            except (ValueError, TypeError):
                freshness = .35
        phrase_match = 1 if body.query.casefold() in item["title"].casefold() else 0
        # Ranking is query-first and explanatory; it is not confidence or evidence strength.
        score = 100 * (.65 * query_match + .15 * context_match + .15 * freshness + .05 * phrase_match)
        reasons = []
        if query_match: reasons.append("matches query terms")
        if context_match: reasons.append("overlaps saved interests or watches")
        if freshness >= .5: reasons.append("recent or undated source")
        item["relevance"] = round(score, 1)
        item["ranking_label"] = "heuristic"
        item["why_ranked"] = reasons or ["low text overlap; included as a source result"]
    sources = sorted(merged.values(), key=lambda item: (item["relevance"], item["published_at"] or ""), reverse=True)[:40]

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
        overlap = query_terms & {term.lower() for term in re.findall(r"[\w]+", text) if len(term) > 2}
        if overlap:
            d["match_terms"] = sorted(overlap)
            related_signals.append(d)
    related_signals.sort(key=lambda item: (len(item["match_terms"]), item["created_at"]), reverse=True)
    related_watches = []
    for watch in watches:
        text = " ".join([watch["label"], watch["anchor"], watch.get("topic") or ""])
        overlap = query_terms & {term.lower() for term in re.findall(r"[\w]+", text) if len(term) > 2}
        if overlap:
            related_watches.append({"id": watch["id"], "label": watch["label"], "topic": watch.get("topic"),
                                    "anchor": watch["anchor"], "shared_terms": sorted(overlap)})
    related_watches.sort(key=lambda item: len(item["shared_terms"]), reverse=True)

    return {"query": body.query, "localized_query": localized_query, "mode": body.mode, "searched_at": observed_at,
            "context": {"profile_label": profile["label"], "profile_type": profile["profile_type"],
                        "objective": profile["objective"], "country": profile["country"],
                        "language": profile["language"], "interests": profile["preferences"].get("interests", [])},
            "engines": [{key: row[key] for key in ("adapter", "endpoint", "params", "status_code", "latency_ms", "result_count", "credits", "credits_source", "error")} for row in engine_rows],
            "sources": sources, "related_watches": related_watches[:8], "related_signals": related_signals[:8],
            "limits": ["Search ranking is a heuristic, not a confidence score.",
                       "Related signals come from your prior BotherHub scans; they are not new web evidence.",
                       "Google Trends values are a relative 0–100 index, not absolute search volume.",
                       "Product price and availability are point-in-time provider observations; repeated scans are needed for history."]}


@app.get("/api/v1/profiles")
def list_profiles():
    with transaction() as db:
        return [profile_out(r) for r in db.execute("SELECT * FROM profiles ORDER BY created_at").fetchall()]


@app.post("/api/v1/profiles", status_code=201)
def create_profile(body: ProfileCreate):
    pid = uid("pro")
    prefs = {"interests": body.interests, "entities": body.entities}
    with transaction() as db:
        db.execute("""INSERT INTO profiles VALUES (?,?,?,?,?,?,?,?)""", (pid, body.label, body.profile_type, body.objective, body.country.lower(), body.language.lower(), dumps(prefs), now()))
        return profile_out(db.execute("SELECT * FROM profiles WHERE id=?", (pid,)).fetchone())


@app.patch("/api/v1/profiles/{profile_id}")
def update_profile(profile_id: str, body: ProfileUpdate):
    with transaction() as db:
        row = db.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Profile not found")
        d = profile_out(row)
        for key in ("label", "objective", "country", "language"):
            val = getattr(body, key)
            if val is not None:
                d[key] = val.lower() if key in ("country", "language") else val
        prefs = d["preferences"]
        if body.interests is not None:
            prefs["interests"] = body.interests
        if body.entities is not None:
            prefs["entities"] = body.entities
        db.execute("""UPDATE profiles SET label=?,objective=?,country=?,language=?,preferences_json=? WHERE id=?""",
                   (d["label"], d["objective"], d["country"], d["language"], dumps(prefs), profile_id))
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
            asin = re.search(r"(?:/DP/|/GP/PRODUCT/)?([A-Z0-9]{10})(?:[/?]|$)", body.anchor.upper())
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
                            condition_hit = bool(prior and prior["prior_availability"] == "out_of_stock" and obs["availability"] == "in_stock" and state != "fired")
                            next_state = "armed" if obs["availability"] == "out_of_stock" else "fired" if condition_hit else state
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
                        db_story = db.execute("SELECT * FROM stories WHERE scan_id=? AND fingerprint=?", (scan_id, fingerprint)).fetchone()
                        if db_story:
                            score_and_store(db, {**story, "id": db_story["id"], "event_kind": kind}, obs_for_score, watch)
                            if kind in {"changed", "condition_triggered"}:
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
            d["ranking"] = score
            d["ripple"] = rowdict(db.execute("SELECT id,hypothesis,mechanism,predicted_signal,falsifier,followup_query,state,expires_at FROM ripples WHERE story_id=? ORDER BY created_at DESC LIMIT 1", (d["id"],)).fetchone())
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
        d["ripple"] = rowdict(db.execute("SELECT * FROM ripples WHERE story_id=? ORDER BY created_at DESC LIMIT 1", (story_id,)).fetchone())
        return d


@app.get("/api/v1/scans/{scan_id}")
def scan_status(scan_id: str):
    with transaction() as db:
        scan = db.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
        if not scan:
            raise HTTPException(404, "Scan not found")
        calls = db.execute("SELECT id,adapter,endpoint,params_redacted_json,status_code,latency_ms,result_count,credits,credits_source,provenance,error,created_at FROM provider_calls WHERE scan_id=? ORDER BY created_at", (scan_id,)).fetchall()
        output = rowdict(scan)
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
