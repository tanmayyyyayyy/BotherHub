# BotherHub backend

Small modular backend for the hackathon MVP: profiles, anchored watches, on-demand Scrapingdog scans, source/call logs, snapshots/Rewind, per-profile ranking, Quiet, feedback, and bounded ripple follow-up.

See [`../SYSTEM_ARCHITECTURE.md`](../SYSTEM_ARCHITECTURE.md) for the runtime diagram, current provider inventory, mode routing, and intelligence formulas. Provider presence in code is not proof of account access; use the provider health route and live calls to verify access.

## Run locally

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp -n .env.example .env
uvicorn app.main:app --reload --port 8001
```

Set `SCRAPINGDOG_API_KEY` in `.env` (never put it in frontend code). The backend loads this file at startup; an existing shell environment value takes precedence.

API docs: `http://localhost:8001/docs`. The SQLite database is created at `backend/data/botherhub.sqlite3`. Default demo profiles are `founder`, `shopper`, and `neutral`.

## First flow

1. `GET /api/v1/profiles`
2. `POST /api/v1/plans` with a tracked company/product or geo + topic. This makes no Scrapingdog calls.
3. `POST /api/v1/plans/{plan_id}/confirm` to create the watch.
4. `POST /api/v1/scans` with `{ "profile_id": "founder", "mode": "live" }`; it returns a running scan ID.
5. Poll `GET /api/v1/scans/{scan_id}` until `complete`, `partial`, or `failed`; then load `GET /api/v1/feed?profile_id=founder` and open a story's detail / rewind / ripple.
6. `mode: "seeded"` is an explicit fixture path. It is never labeled live.

Example watch:

```json
{
  "profile_id": "founder",
  "label": "Competitor launch watch",
  "objective": "business",
  "anchor_type": "company",
  "anchor": "Example D2C Brand",
  "topic": "skincare launch pricing",
  "country": "in",
  "language": "en",
  "sources": ["google_search", "google_news"]
}
```

Exact Amazon product + price condition:

```json
{
  "profile_id": "shopper",
  "label": "Price ceiling",
  "objective": "product",
  "anchor_type": "product",
  "anchor": "B0FWD623D1",
  "country": "in",
  "language": "en",
  "sources": ["amazon_product"],
  "condition": {"type": "price_lte", "threshold_minor": 2500000, "currency": "INR"}
}
```

For a restock alert, use `condition: {"type":"restocked"}`. The backend only fires it after the same listing is explicitly observed as `out_of_stock` and later `in_stock`; a first in-stock observation is not a restock.

Every watch is anchored by a company/product or geography + topic. Creating a watch makes no provider calls; research (`POST /api/v1/research`) and Scan now (`POST /api/v1/scans`) call the selected provider APIs. Per-call credits are recorded as documentation estimates because account-usage reconciliation is not implemented; the API never claims they are actual charges.

## Provider selection

Research uses a capability-specific route so each query avoids unrelated API calls:

| User intent | Scrapingdog API | Estimated credits/request |
|---|---|---:|
| General web + news | Google Search + Google News v2 | 5 + 5 |
| Trend movement | Google Trends + Google Search evidence | 5 + 5 |
| Product name comparison | Google Shopping | 10 |
| Exact Amazon ASIN | Amazon Product | 1 |
| Hiring signals | Google Jobs | 5 |

Queries use the profile's country and language. Trends is scoped by `geo`; Shopping uses a country-specific Google domain; Jobs uses country and language. Credit counts are provider-documentation estimates, not account-confirmed charges. BotherHub uses deterministic relevance ranking instead of an extra LLM call, keeping evidence traceable and the request path lower-cost.

`GET /api/v1/providers/health` reports whether Scrapingdog is configured and the latest status of each scan provider. It never returns the credential.

## Decision logic

- The scan compares each observation only with the last snapshot for the same watch, source URL, adapter, and provenance (`live` or `seeded`). A first observation is `discovered`; a difference after a prior observation is `changed`. Seeded runs cannot prime live comparisons or alert state.
- Price alerts are edge-triggered: they fire when the observed price first crosses/stays below the configured threshold, then re-arm after a scan observes a price above it. Restock alerts require explicit `out_of_stock` followed by explicit `in_stock`; unknown availability never implies a transition.
- One watch cannot have two concurrent scans in the same mode. This prevents overlapping requests from racing their snapshot history.
- Priority is an objective-weighted, available-feature heuristic. Missing inputs are omitted and weights renormalized; coverage reports how much of that objective’s signal was available. Relevance and user-fit use the watch owner/followed entities and profile interests. This is a ranking aid, not a probability of impact.
- Evidence strength is separately labelled heuristic. A search result supports that the result was observed, not every claim on its destination page. Ripple results remain hypotheses until a person reviews the evidence.

## MVP limits

- Live adapters: Google Search, Google News, Google Trends, Google Shopping, Google Jobs, and Amazon Product by exact ASIN. Confirm event-key access and India coverage with the smoke test; adapter presence alone does not prove account access.
- Amazon Product documents price and availability fields, but the hackathon key's access and a real stock transition are unverified until smoke-tested. Missing status is `unknown`; never present a seeded transition as live stock evidence. [Scrapingdog Amazon Product docs](https://www.scrapingdog.com/documentation/amazon-product-scraper/)
- Scans are on demand. Scheduled polling and browser extension are Phase 2.
- Ranking weights are v0 heuristics; feedback is stored but does not train weights.
- Ripple follows one approved search query once, with a 24-hour expiry and no recursion. A result does not prove causality.
- Email/password signup and login issue hashed, expiring session tokens. The personal creator-audit route checks that token; most other profile-scoped routes still do not verify profile ownership. Do not treat this MVP as a secure multi-user backend without adding authorization and rate limits across those routes.

## Provenance

`live` means returned by a real Scrapingdog request in this scan; `seeded` means synthetic demo data; `inferred` wording must reference the observation/story IDs it interprets. A provider request's documented credit estimate is not an account-confirmed charge. Raw provider payloads are not persisted wholesale.

### Keyword Match

In Research, select **Keyword Match** or send `mode: "keywords"` to
`POST /api/v1/research`. The default Keyword Match mode queries Google, Bing, and Yahoo
through Scrapingdog in parallel, deduplicates source URLs, and shows why each page matched.
The match score weights keyword coverage (50%), title coverage (25%), exact
phrase (20%), and discovery across search engines (5%). Cross-engine discovery is a
ranking hint about a page's visibility. The score describes text matching.

Each provider can return results independently if another is unavailable. DuckDuckGo has an adapter but is not selected by the default Keyword Match route.
Watch scans created from Keyword Match use the Google adapter. A legacy SerpApi
Yahoo client remains in the source tree but is not used by this route.
