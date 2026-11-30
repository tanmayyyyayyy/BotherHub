# BotherHub Roadmap Status

This status maps the supplied “Web Intelligence OS” vision to the current codebase. A concept in the vision is not treated as a working feature unless the app has a real data path and user-visible behavior for it.

## Implemented in this MVP

| Capability | Current behavior | Limits |
|---|---|---|
| Signal discovery | Scrapingdog Google Search and Google News; Amazon Product by exact ASIN | Only these three adapters are connected. |
| Context | Business/personal profiles, objectives, saved interests, company/product/geo-topic watches | Persona subtypes (student, traveler, job seeker, etc.) are not individually modeled. |
| Relevance / Bother Score | Objective-weighted heuristic; now factors watched entity, topic, interests, objective fit, freshness, source type, and available coverage | Not calibrated or probabilistic. Velocity, reach and market-wide impact are omitted when unavailable. |
| Evidence and provenance | Source URLs, domains, timestamps, snippets, live/seeded labels, call traces | One attached result is not independent corroboration. Search result metadata does not prove every claim on the destination page. |
| What changed | New/discovered result, content changes between snapshots, product price/availability differences, threshold transitions | General web-page field-level before/after diff is not implemented. |
| Rewind and timeline | Up to two comparable snapshots for the same watch/source/adapter/provenance; price comparison when available | Not a long-term entity timeline; history starts when scans begin. |
| Purchase Reality | Current-vs-previous observed price and availability through product snapshot history; threshold alerts | No deal prediction, multi-retailer comparison, review movement, or all-time low claim. |
| Ripple | Bounded follow-up query, evidence IDs, hypothesis, next signal and falsifier; displayed as a small chain | Competitive response heuristic only; no multi-entity graph or validated causal prediction. |
| Watches and Quiet | User-triggered scans, deduplicated story fingerprints, quiet ranking tier, feedback capture | No scheduled polling or learned ranking from feedback. |
| Research / Judge Playground | Search view connected to profile, watch overlap, prior BotherHub observations, per-engine status, and live query shortcuts | Shortcuts still make real provider calls and can fail when the key is absent. |
| Beam | Contextual helper explains currently loaded data, evidence, ranking and next steps | Deterministic local helper; not an LLM or autonomous action agent. |
| Trust and operations | Source call log, documented credit estimates, health endpoint, error/empty states, explicit heuristic and hypothesis labels | Provider account credit reconciliation is not connected. |

## Engine plan versus connected engines

- **Signal Engine:** Connected for Search, News and exact-ASIN Amazon Product. Trends, Shopping, LinkedIn, Instagram, YouTube, X, TikTok, Maps, forums, official-site crawling and job pages are not currently connected as dedicated adapters.
- **Context Engine:** Core profile/watch context works. Fine-grained life and role personas remain a later profile expansion.
- **Relevance Engine:** Implemented as a versioned, explainable heuristic (`priority_v0.2`). Bother Score is a product-facing label, not a probability.
- **Evidence Engine:** URLs, snippets, timestamps, provenance, and request trace are surfaced. Independent source agreement and contradiction checks are not yet computed across claims.
- **Intelligence Graph:** Ripple is currently a small hypothesis chain. Persistent entity/relationship/event graphs and information-cascade graphs are not implemented.

## Partially supported product areas

- **Trend / True Engagement / Momentum:** No comparable social/search-volume counters or historical baselines are available from connected adapters, so the app does not label anything as surging, accelerating, viral, or high engagement.
- **Product / Reviews:** Amazon can provide a product observation when the endpoint returns fields. Review themes, sentiment shifts, adoption, demand, seller comparison and competitor listings are not connected.
- **Company / Competitive / Hiring / Social:** Search and News can return pages about these subjects, but BotherHub does not yet normalize a verified company pulse, job-posting counts, social discussion, sentiment or competitor activity series.
- **Local / Travel / Geo opportunity:** Geographic watches anchor queries; no Maps, local review, travel inventory, or location-based opportunity engine is connected.
- **Opportunity / Pattern / Prediction tracking:** Ripple has a bounded follow-up query and falsifier. General opportunity ranking, repeated-pattern detection, calibrated predictions, and outcome tracking are not implemented.
- **Decision Room / Beam actions:** Evidence and suggested follow-up are shown, but autonomous actions, workflow automation, and decision approval rooms are not implemented.

## Platform and launch boundaries

- The backend is a local MVP with FastAPI and SQLite. Authentication, user ownership security for public hosting, scheduled workers, distributed queues, and production deployment controls are not implemented.
- The login is a local demo flow. Do not deploy it as secure account authentication.
- The Browser Extension is Phase 2.
- Live Scrapingdog API key access, India coverage, costs, Amazon field completeness, and a real out-of-stock → in-stock transition need event-key validation.
- A seeded demo result is synthetic and must remain labelled as demo data. It cannot prove live source behavior.

## Recommended implementation order

1. Smoke-test real event-key coverage for the selected market/category; stabilize the live path and exact API response mapping.
2. Add high-quality evidence grouping, duplicate-origin detection, and contradiction handling to Search/News observations.
3. Add persistent event/source/entity records and cross-scan timelines before adding more source families.
4. Add one new provider family at a time (for example trends or public job pages) only after confirming available API, terms, fields, and credit budget.
5. Build momentum, engagement, opportunity and prediction logic only when enough comparable history exists; expose sample size and missing baseline.
6. Add a graph view and scenario playground over those verified records.
7. Add authentication, scheduling, quotas, and delivery channels before any public or continuous-monitoring launch.

## User-facing summary

BotherHub already demonstrates a coherent evidence-first loop across a profile, a focused query/watch, a live-source request path, a relevance heuristic, a story/evidence view, Rewind, and a bounded ripple hypothesis. The wider “Web Intelligence OS” is the product direction; it is not yet a claim that every social, trend, commerce, local, or predictive engine is live.
