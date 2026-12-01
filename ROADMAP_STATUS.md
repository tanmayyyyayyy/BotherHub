# BotherHub Roadmap Status

This status maps the supplied “Web Intelligence OS” vision to the current codebase. A concept in the vision is not treated as a working feature unless the app has a real data path and user-visible behavior for it.

## Implemented in this MVP

| Capability | Current behavior | Limits |
|---|---|---|
| Signal discovery | Scrapingdog Google Search, Google News, Google Trends, Google Shopping, Google Jobs, and Amazon Product by exact ASIN | Trends API returned HTTP 400 during the live smoke test; the app clearly degrades to Search evidence and does not fabricate a trend series. |
| Context | Business/personal profiles, objectives, saved interests, company/product/geo-topic watches | Persona subtypes (student, traveler, job seeker, etc.) are not individually modeled. |
| Relevance / Bother Score | Objective-weighted heuristic; now factors watched entity, topic, interests, objective fit, freshness, source type, and available coverage | Not calibrated or probabilistic. Velocity, reach and market-wide impact are omitted when unavailable. |
| Evidence and provenance | Source URLs, domains, timestamps, snippets, live/seeded labels, call traces | One attached result is not independent corroboration. Search result metadata does not prove every claim on the destination page. |
| What changed | New/discovered result, content changes between snapshots, product price/availability differences, threshold transitions | General web-page field-level before/after diff is not implemented. |
| Rewind and timeline | Up to two comparable snapshots for the same watch/source/adapter/provenance; price comparison when available | Not a long-term entity timeline; history starts when scans begin. |
| Purchase Reality | Current-vs-previous observed price and availability through product snapshot history; threshold alerts | No deal prediction, multi-retailer comparison, review movement, or all-time low claim. |
| Ripple | Bounded follow-up query, evidence IDs, hypothesis, next signal and falsifier; displayed as a small chain | Competitive response heuristic only; no multi-entity graph or validated causal prediction. |
| Watches and Quiet | User-triggered scans, deduplicated story fingerprints, quiet ranking tier, feedback capture | No scheduled polling or learned ranking from feedback. |
| Research / Judge Playground | Focused Web & News, Trend movement, Product prices, and Hiring signals modes; localized queries; context ranking; result fields normalized by provider; per-engine trace and credit estimates | Trend endpoint needs account/API follow-up after a generic HTTP 400; Shopping returned HTTP 200 when called sequentially. |
| Beam | Contextual helper explains currently loaded data, evidence, ranking and next steps | Deterministic local helper; not an LLM or autonomous action agent. |
| Trust and operations | Source call log, documented credit estimates, health endpoint, error/empty states, explicit heuristic and hypothesis labels | Provider account credit reconciliation is not connected. |

## Engine plan versus connected engines

- **Signal Engine:** Adapters exist for Search, News, Trends, Shopping, Jobs, and exact-ASIN Amazon Product. Live smoke checks succeeded for Search, News, Jobs, Amazon Product, and Shopping (after a sequential retry); Trends returned a generic HTTP 400 even with the documented minimal query. LinkedIn, Instagram, YouTube, X, TikTok, Maps, forums, and official-site crawling are not connected.
- **Context Engine:** Core profile/watch context works. Fine-grained life and role personas remain a later profile expansion.
- **Relevance Engine:** Implemented as a versioned, explainable heuristic (`priority_v0.3`). Relevance and saved-user fit are separate; Google Trends velocity requires a five-point series; reach remains explicitly unavailable when the source lacks comparable metrics. Bother Score is a product-facing label, not a probability.
- **Evidence Engine:** URLs, snippets, timestamps, provenance, and request trace are surfaced. Independent source agreement and contradiction checks are not yet computed across claims.
- **Intelligence Graph:** Ripple is currently a small hypothesis chain. Persistent entity/relationship/event graphs and information-cascade graphs are not implemented.

## Partially supported product areas

- **Trend / True Engagement / Momentum:** Trend normalization and a relative-index view are implemented, but account/API access needs follow-up after the live 400. The UI labels values as a relative 0–100 index, never absolute volume. True Engagement and creator discovery are not connected; recurring audience, demographic fit and velocity need more public data and repeat snapshots.
- **Product / Reviews:** Google Shopping listings and Amazon Product observations normalize price, seller, rating, and availability where returned. Rewind compares repeated observations. Review themes, sentiment shifts, adoption and demand remain unimplemented.
- **Company / Competitive / Hiring / Social:** Search and News return company movement; Google Jobs provides public role listings. BotherHub does not yet normalize a full company pulse, aggregate hiring velocity, social discussion, sentiment or competitor activity series.
- **Local / Travel / Geo opportunity:** Geographic watches anchor queries; no Maps, local review, travel inventory, or location-based opportunity engine is connected.
- **Opportunity / Pattern / Prediction tracking:** Ripple has a bounded follow-up query and falsifier. General opportunity ranking, repeated-pattern detection, calibrated predictions, and outcome tracking are not implemented.
- **Decision Room / Beam actions:** Evidence and suggested follow-up are shown, but autonomous actions, workflow automation, and decision approval rooms are not implemented.

## Platform and launch boundaries

- The backend is a local MVP with FastAPI and SQLite. Email/password authentication and expiring sessions exist, and the personal Creator Audit route requires a valid session. Most other profile-scoped routes still lack account-ownership checks; scheduled workers, distributed queues, and production deployment controls are also not implemented.
- Do not treat the current login as full account security across the product. Add ownership checks to all profile-scoped routes before public multi-user hosting.
- The Browser Extension is Phase 2.
- Live Scrapingdog API key access was validated for five provider calls; India result coverage, account credit reconciliation, Amazon field completeness, a real out-of-stock → in-stock transition, and Google Trends availability still need event-key validation.
- A seeded demo result is synthetic and must remain labelled as demo data. It cannot prove live source behavior.

## Recommended implementation order

1. Smoke-test real event-key coverage for the selected market/category; stabilize the live path and exact API response mapping.
2. Add high-quality evidence grouping, duplicate-origin detection, and contradiction handling to Search/News observations.
3. Add persistent event/source/entity records and cross-scan timelines before adding more source families.
4. Add one new provider family at a time (for example trends or public job pages) only after confirming available API, terms, fields, and credit budget.
5. Build momentum, engagement, opportunity and prediction logic only when enough comparable history exists; expose sample size and missing baseline.
6. Add a graph view and scenario playground over those verified records.
7. Extend ownership authorization across every profile-scoped API route, then add scheduling, quotas, and delivery channels before any public or continuous-monitoring launch.

## User-facing summary

BotherHub already demonstrates a coherent evidence-first loop across a profile, a focused query/watch, a live-source request path, a relevance heuristic, a story/evidence view, Rewind, and a bounded ripple hypothesis. The wider “Web Intelligence OS” is the product direction; it is not yet a claim that every social, trend, commerce, local, or predictive engine is live.
