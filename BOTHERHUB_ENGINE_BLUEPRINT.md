# BotherHub — Intelligence Engine Blueprint

**Version:** 1.0 · **Prepared:** 29 November 2026
**Purpose:** Build-ready backend and scoring plan for the Web Data Hackathon.
**Product name:** BotherHub. “Tripwire” is a legacy working name only; do not use it in the product UI or pitch.

> BotherHub converts a user's goal into a confirmed scan plan, collects public web observations on demand, detects meaningful changes, ranks them for that user, and explains each warning with evidence and uncertainty.

## 1. The product decision that makes this build winnable

Do not pitch a generic platform that does every vertical. Pitch the **personalized intelligence feed powered by a reusable signal engine**. The platform is the architecture; the hackathon demo is one crisp loop:

1. A founder enters a goal and selects three competitors in one category. A shopper profile can select an exact product and price ceiling only if the validated scan can observe that same product.
2. BotherHub previews exactly what it will monitor and the expected scan cost.
3. A user presses **Scan now**. The interface shows request, endpoint, query, status, and credits in a live call log.
4. The backend collects live public data through at least one verified Scrapingdog API, stores observations, and computes changes.
5. The feed presents a ranked, evidence-backed story: **what changed → why this user should care → what to check next**.
6. An evidence-linked ripple hypothesis proposes one relevant follow-up and states what would support or weaken it.
7. The same observation set is shown through founder, shopper, and neutral profiles to demonstrate different relevance and ordering. A third neutral profile gets a truthful empty state. Do not claim every observation is relevant to every lens.

This gives judges visible API use, a deterministic backend, personalization, evidence, and product UX in one short path. It avoids the classic hackathon failure mode of many disconnected tabs with mostly simulated data.

**Hackathon MVP boundary:** Search & Market Insights track; one category chosen by an hour 0–2 Scrapingdog coverage smoke test; three competitors; one live source path end to end; one complementary source only if validated and time remains. Implement two **lenses over the same captured observations**: (A) founder competitor feed as the live hero, and (B) an individual exact-product condition only when product identity and price fields are available from those scans. The shopper lens must not trigger a separate unsupported source pipeline. BotherHub query policy requires a product/listing ID or URL, a tracked company/domain, or a geography paired with a topic/entity. This is our relevance and cost-control rule, not a universal Scrapingdog API parameter requirement. No claim of continuous monitoring: MVP is **Scan now**; scheduled scans and browser extension are Phase 2. Creator-fit, travel, food, logistics, and broad consumer monitoring stay roadmap. Never fake live breadth.

## 2. Backend architecture

Use the supplied design's **modular monolith**, not microservices. It is simpler to finish, demo, and debug in 24 hours. Preserve the existing proposed stack unless the repo's actual conventions dictate otherwise: FastAPI + Pydantic, SQLAlchemy/Alembic, SQLite WAL for local MVP, React/TypeScript frontend, one scheduler process, HTTPX, and an LLM adapter behind a strict interface.

```mermaid
flowchart LR
  UI[Goal / Scan now] --> API[API + session ownership]
  API --> PLAN[Plan compiler + capability validator]
  PLAN --> WATCH[Confirmed watch]
  WATCH --> JOB[Scheduler + credit reservation]
  JOB --> ADAPT[Scrapingdog adapter registry]
  ADAPT --> NORM[Normalize + provenance]
  NORM --> SNAP[(Snapshots / SQLite)]
  SNAP --> CHANGE[Diff + burst/change detectors]
  CHANGE --> CORR[Dedup + event correlation]
  CORR --> GATE[Evidence + coverage gates]
  GATE --> RANK[Per-profile rank + diversity]
  GATE --> RIPPLE[Bounded ripple hypothesis]
  RANK --> FEED[Feed / Quiet / alert]
  RIPPLE --> FEED
  FEED --> OUTBOX[(Transactional outbox)]
  OUTBOX --> SSE[UI SSE / polling fallback]
```

### 2.1 Modules and responsibilities

| Module | Responsibility | Must remain deterministic? |
|---|---|---|
| `capabilities` | Adapter registry, accepted parameters, limits, actual field availability, verified status | Yes |
| `compiler` | Natural language → typed proposed plan with a product/company or geo+topic anchor; deterministic form fallback | LLM may propose; validator is deterministic |
| `scheduler` | Due times, leases, retries, concurrency, credit reservation | Yes |
| `collectors` | One adapter per validated Scrapingdog route | Yes, no LLM |
| `normalizer` | Provider response → stable observation schema with nulls for unavailable metrics | Yes |
| `snapshot_diff` | Before/after values, page/product state changes, rates | Yes |
| `dedupe_correlation` | Canonical URL, stable IDs, syndication and event grouping | Mostly; LLM may suggest candidate grouping only |
| `evidence` | Claim-to-source links, source independence, contradictions, coverage | Yes; semantic entailment can be assisted but must be reviewable |
| `detectors` | Price threshold, trend burst, attention velocity/acceleration, text change | Yes |
| `personal_ranker` | Objective-specific priority and per-profile explanations | Yes, versioned |
| `ripple` | Small set of falsifiable follow-up hypotheses; bounded fetches | LLM proposes; deterministic policy decides execution |
| `feed` | Feed, Quiet reasons, event detail, story bundle, score explanation, source labels | Yes |
| `credit_ledger` | Reserve / settle / release credits; show call log | Yes |
| `outbox` | Persist events before SSE; replay after reconnect | Yes |

LLM does not set scores, invent facts, spend credits, issue network requests, or mark a causal relationship proven.

## 3. Four outputs, not one magic score

Every event-watch pair returns four distinct things:

1. **Eligibility/state:** should this enter the user's feed, Radar, or Quiet? This is decided by hard gates, not by a high weighted score.
2. **Priority `P` (0–100):** how much this event deserves attention for this user's objective.
3. **Evidence confidence `E` (0–100 heuristic):** how well the specific claims are supported. It is not probability of truth.
4. **Coverage `C` (0–1):** how much of the expected data was actually available and comparable. Missing values are not zeros.

This separation prevents a viral but weakly sourced rumor from outranking an official, relevant price change. It also lets the UI say, for example, “high priority, medium confidence, partial coverage.”

### 3.1 Stage 0 — validity and scope gates

Before scoring:

- Reject/suppress malformed observations, untrusted URLs, invalid timestamps, mixed replay/live data, and incompatible product identity (variant, country, currency, seller/offer basis).
- Require an event to match the watch objective/entity/terms or an explicitly monitored relationship. An LLM similarity alone cannot pass this gate.
- Require at least one retrievable public evidence item with URL and retrieval timestamp for a factual story. A direct structured observation (e.g. product price from a verified listing response) can be sufficient for that exact claim.
- Deduplicate copies before counting publishers. Syndicated copies from one origin count as one origin.
- If a provider failed, show stale/failed source health. Never convert failure into “no change.”

States: `eligible`, `radar` (needs verification/coverage), `quiet` (low relevance/priority or duplicate), `source_error`, `stale`. Keep `suppression_reason` and matched features for every non-feed event.

### 3.2 Features, all normalized to [0,1]

Only compute features that the validated adapter actually supplies. Return raw input, normalized value, formula version, baseline size, and null reason.

| Feature | Definition |
|---|---|
| `rel` relevance | MVP uses entity/topic and objective evidence: exact watched entity or explicit condition = 1.0; exact requested topic with objective match = 0.8; supported related-sector relation = 0.5; loose keyword coincidence = 0.2; no context match = 0.0. Locale is applied to provider queries, but is not a separate relevance score until source-locale metadata is reliable. Store the matching rule / evidence. |
| `change` magnitude | Objective-specific normalized change. Product: `min(1, abs(log(new_price/old_price))/log(1+meaningful_change_pct))`; hard threshold crossings are separately represented. Page: field-weighted changed-section ratio after boilerplate removal. News: new distinct event/entity, not raw result count. |
| `vel` velocity | MVP: for Google Trends relative-index series, calculate interval log rates as `log((1 + index_t) / (1 + index_(t-1)))`; compare the latest rate with at least 3 preceding rates using median/MAD, sigma floor `0.05`, then `sigmoid(z)`. This needs at least 5 valid index points; otherwise null. Other sources stay null until comparable history exists. |
| `acc` acceleration | Robust change in compatible velocity between aligned intervals. Show separately; blend into trend `change` by at most 0.15 only with ≥3 snapshots. No acceleration when collection intervals or counters reset. |
| `reach` | `log1p(reach_metric)` normalized against a compatible same-source/locale/category reference percentile. Not unique people; omit if unavailable. Views and articles are different units. |
| `spread` | `min(1, distinct_independent_origin_groups / target_origin_count)`. Count origins after dedupe; do not equate search-result count with independent confirmation. |
| `fresh` | `exp(-ln(2) * age_hours / half_life_hours)`, using one shared MVP half-life of 48 hours. Use publication time when available; the scan ranker falls back to observation time. Objective-specific half-lives are future configuration, not current behavior. |
| `source_quality` | Per-claim provenance class from observed source: official/direct structured observation = 1.0 for that direct claim; attributable independent reporting = 0.7; unattributed repost/user-generated claim = 0.3. This describes provenance, not global publisher truthfulness. |
| `user_fit` | Profile utility: importance/dependency match (business), must-have / price constraint (shopper), topic and creator brief fit (individual/creator). Explicit user settings outweigh inferred preferences. |
| `condition` | 1 only when a validated declarative user threshold is crossed; otherwise 0/null. Trigger separately with an edge-triggered state machine; don't let a soft rank threshold hide it. |

`sigmoid(z)=1/(1+e^-z)`. For small samples, calculate median/MAD exactly; use a configurable `sigma_floor` in the feature's log-rate space and mark it provisional. No population baseline? No fake percentile. The absolute result remains null until sufficient comparable history exists.

### 3.3 Objective-specific priority formulas (initial transparent heuristics)

These are **v0 defaults for the hackathon**, not trained or research-calibrated weights. Use weighted average over non-null applicable terms, but impose minimum data coverage. Weights are per objective and versioned in config; the event detail shows the contribution of every term.

**Implementation status (current code):** the backend serializes formula version `priority_v0.3`. `rel` follows the rule table above; `user_fit` uses only saved profile interest/entity terms outside the watch anchor/topic, so the same overlap is not counted twice. `source_quality` maps direct structured/official sources to 1.0, attributable reporting to 0.7, and unknown/repost/user-generated sources to 0.3. `fresh` uses one shared 48-hour half-life in ranking and research. `vel` is computed for Google Trends series only when at least five compatible index points exist; `reach` remains null because active sources do not provide comparable reach metrics. Null features are omitted from the score denominator and reflected in coverage/missing reasons; no reach value is invented. `source_count` defaults to one origin for a single observation; the app does not claim independent corroboration.

```text
priority = 100 * Σ(w_i * x_i) / Σ(w_i for non-null x_i)
coverage = Σ(w_i for non-null x_i) / Σ(w_i for applicable x_i)
```

| Objective | `rel` | `change` | `vel` | `reach` | `spread` | `fresh` | `source_quality` | `user_fit` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Business / competitor | .22 | .18 | .08 | .00 | .10 | .08 | .12 | .22 |
| Trend / opportunity | .15 | .12 | .24 | .12 | .13 | .10 | .06 | .08 |
| News / personal interests | .25 | .08 | .12 | .07 | .12 | .15 | .10 | .11 |
| Exact product / price | .18 | .32 | .00 | .00 | .00 | .10 | .15 | .25 |
| Creator opportunity (roadmap/optional) | .16 | .10 | .20 | .11 | .08 | .07 | .07 | .21 |

Note: every row sums to 1.0. In the priority formula the denominator renormalizes over non-null applicable features; coverage retains the share of applicable weight with actual measurements. For weights set to zero, feature is not applicable. Product hard conditions use explicit trigger logic. “Impact” is represented as measured change + user fit/condition, not an LLM-assigned economic-damage number. These weights are versioned v0 defaults, not fitted or empirically validated.

### 3.4 Priority tiers and dispatch gates

Initial UI tiers: `high ≥ 75`, `worth_noting 55–74.99`, `radar <55`, `quiet` if excluded/duplicate/not relevant. These are product thresholds for the MVP, not universal statistical cutoffs.

- `coverage < 0.50` → at most Radar unless a verified exact condition fired.
- `E < 55` or unresolved material contradiction → Radar; never phrase the claim as confirmed.
- `rel < 0.25` → Quiet.
- `condition=true` with compatible direct evidence → alert once even if broad-feature coverage is low; indicate that only the condition was verified.
- A multi-source inferred business hypothesis needs evidence from ≥2 independent origin groups or explicit official evidence for the underlying direct fact. Correlated copies do not count twice.
- High priority never upgrades confidence. Keep **priority** and **evidence confidence** separate in API/UI.

Do not use the previous draft's pseudo-precise additive evidence score (60/40 plus arbitrary bonuses) as a truth probability. Better to show evidence checklist: direct observation, number of independent origin groups, timestamps, comparable before/after, contradiction state, and coverage. If one numeric `E` is required for a demo, score the checklist with these exact components and label it **heuristic**, never “confidence probability.”

Suggested evidence checklist score (version `evidence_v0`):

```text
E = 100 * (0.40*directness + 0.25*independence + 0.20*temporal_comparability + 0.15*claim_support)
    * (1 - 0.60*contradiction_fraction)
```

Every input is 0..1 and exposed. Directness is 1 for a source that directly observes the claim, .5 for attributed reporting, 0 for unsupported assertion. Independence is `min(1, independent_origin_groups / 2)`. Temporal comparability is 1 for valid before/after or dated corroboration, .5 for one dated observation, 0 for unknown times. Claim support is 1 only when exact structured fields/excerpt substantiate the displayed wording, .5 for partial support, 0 for no support. Contradiction fraction is material contradictory independent groups / all independent groups, capped at 1. **Alert policy still uses hard gates**; the scalar is explanatory, not calibrated.

### 3.5 Example, useful for a judge

Synthetic competitor event: “Competitor A published an AI feature page.” Founder A explicitly monitors Competitor A and product moves; shopper Ravi follows a hero SKU and price ceiling; neutral Meera follows neither. Same captured observation set, but each profile gets its own `rel`, `user_fit`, objective weights, and rules. If the event carries a verified exact price condition it may trigger Ravi's one-time alert; otherwise the shopper lens should not invent product-price relevance. Meera fails relevance and sees Quiet with the reason. If another source adds independent support, evidence checklist/coverage can change; popularity alone cannot force the event into every feed.

The exact numeric demo score must come from the implemented function. Do not place hand-calculated screenshot scores in the UI unless the server returns those values from the same versioned code.

## 4. Detection engines

The architecture can have several packs, but the hackathon should implement only what can be backed by actual API fields.

### Engine A — change and intent engine (must ship)

Input: confirmed watch plan, provider snapshots. Output: normalized changes plus why the user cares. Includes entity/alias matching, locale and excluded terms, stable keying, page/product diff, article deduplication, and request-specific features. On an exact watched domain/product, identity must beat fuzzy text similarity.

### Engine B — temporal momentum / early-warning engine (must ship for trend or news)

For same item & metric:

```text
rate_t = max(0, metric_t - metric_(t-1)) / elapsed_minutes
log_rate_t = log(1 + rate_t)
robust_z_t = (log_rate_t - median(previous comparable log_rates)) / max(1.4826*MAD, sigma_floor)
momentum_t = sigmoid(robust_z_t)
```

At least three prior comparable rates are needed to call it an anomaly/burst. Until then show “new signal; baseline building,” not “surging.” With rate samples `r_(t-1), r_t`, acceleration is `(r_t-r_(t-1))/elapsed_between_interval_midpoints`; require three valid snapshots overall and show its unit. Normalize only within comparable source/metric and request window.

For sparse publication counts, use a count/window baseline (e.g. distinct articles per fixed 15-minute bin) and compare same-length bins. Don't call raw search result volumes internet-wide volume. A formal Kleinberg-style burst detector is a stretch only if event volume and implementation time justify it; a transparent robust baseline is the MVP.

### Engine C — exact price / product condition (only if validated)

Identity key must include product ID/ASIN + locale/domain and any available variant/seller. Persist integer minor currency units. A condition is an edge-triggered transition:

```text
trigger_now = comparable_price AND price_minor <= threshold_minor
alert = trigger_now AND previous_trigger_state != true
```

For percentage change: `drop_pct = 100 * (old_minor - new_minor) / old_minor`, only if old > 0 and both prices are comparable. Stock state is `in_stock/out_of_stock/unknown`; unknown never means out of stock. Price movement is observed, not explained causally.

### Engine D — cross-source corroboration and ripple (differentiator)

Represent claims and evidence as a small provenance graph:

```text
event --supported_by--> evidence item
event --mentions--> entity
entity --relationship (user-confirmed | evidenced | hypothesis)--> entity
hypothesis --predicts--> observable signal
signal --observed/contradicted--> hypothesis
```

For each root event, allow maximum 3 proposed ripple hypotheses, one graph hop, max 1 or 2 approved follow-up scans in the hackathon demo, strict credits/TTL, and no recursive agents. Each hypothesis includes mechanism, target, predicted observation, one falsifier, evidence IDs, relationship source, expiry and state. States: `proposed`, `monitoring`, `supported_observation`, `weakened`, `inconclusive`, `expired`, `blocked`, `stopped`. `supported_observation` means predicted signal appeared; it does **not** prove the root event caused it.

### Engine E — Creator opportunity / “True Engagement” (roadmap or separate focused demo)

The notes' influencer idea is commercially clear, but a follower count or views/followers ratio is not “true engagement” and cannot prove campaign ROI. Research reports a non-linear relationship between follower count and sponsored-content engagement, and recommends examining campaign/content context; creator audiences and platforms differ. Call the output **Creator Fit & Performance Signal**.

If—and only if—the provider supplies the required fields, calculate:

```text
age_adjusted_views_rate = views / max(video_age_hours, min_age_hours)
creator_outperformance = percentile(log1p(age_adjusted_views_rate), creator's comparable historical posts)
interaction_rate = (likes + comments [+ shares if returned]) / max(views, 1)
topic_fit = similarity(creator topics, campaign brief)  # show match terms; do not infer demographics
cost_efficiency = observed_outcome / campaign_fee  # only if user enters fee; still not conversion ROI
```

Rank creators using available dimensions, with missing values excluded and coverage shown. Compare creators within same platform, format, post-age window and locale where possible. Followers may contextualize likely scale, not act as the ranking objective. Sales/ROI needs tracked clicks/conversions supplied by the business; scraped public data cannot establish it. Never infer age, gender, or private audience demographics from public posts.

## 5. Feed ranking: personal relevance plus useful variety

First compute per-event priority for each profile. Then diversify the top feed so a single company or duplicate story cannot occupy every slot. Use a simple greedy MMR-style selection for a screenful of K stories:

```text
next(e) = λ * priority(e) - (1-λ) * max_similarity(e, already_selected)
```

`similarity` can be deterministic: 1 for same event/duplicate group, .7 for same entity + event kind, .4 for same topic within short window, otherwise 0. Start with `λ=.75` for a personalized intelligence feed and cap 2 adjacent cards from same entity. This is a design choice to balance relevance and repetitive coverage, not a learned optimum. Research on MMR motivates relevance/diversity reranking; use this as a transparent lightweight implementation, not a claim that our exact tuning is validated.

Rank tie-breaks deterministically by evidence state, freshness, event ID. Do not boost clicks/engagement feedback during the hackathon; at low data volumes, explicit “relevant / irrelevant / save” feedback is better used for evaluation and manual preference adjustment.

## 6. Personalization profile contract

Keep a profile as a versioned, editable preference document; don't create a hidden opaque vector-only persona.

```json
{
  "profile_id": "demo_founder_a",
  "label": "Founder A · Sustainable skincare",
  "goal": "Watch competitor launches and pricing moves",
  "locale": {"country": "IN", "language": "en", "currency": "INR"},
  "entities": ["brand-a", "brand-b", "brand-c"],
  "topics": [{"key": "refill packaging", "weight": 1.0}],
  "exclude_terms": ["celebrity gossip"],
  "dependencies": [{"entity": "ingredient supplier", "relation": "supplies", "origin": "user_confirmed"}],
  "objective": "business_competitor",
  "thresholds": [],
  "profile_version": 1
}
```

Explicit settings are first-class, reviewable and easy to edit. Profile switching is seeded data for the demo, not account/auth infrastructure. A user's “irrelevant” vote should update that profile's explicit exclusion/weight only after confirmation; log the feedback event for later offline evaluation. For MVP, feedback must show the change it made (e.g. an explicit term/exclusion change); do not imply an online model learned a general preference from one click.

## 7. API contracts and tables to add/adjust

Keep the base design endpoints, but make score versioning / inputs / request trace inspectable:

- `POST /api/v1/plans` → validated `plan_id`, objective, profile, source capabilities, missing inputs, estimate, no scraping.
- `POST /api/v1/plans/{id}/confirm` → idempotently creates watch; queues baseline scan.
- `POST /api/v1/watches/{id}/scan` → explicit **Scan now**, respects lease/caps, returns `scan_id` and `202`.
- `GET /api/v1/scans/{scan_id}/calls` → provider request log (adapter, endpoint path, redacted query, started/finished, outcome, credits reserved/settled, response count); never expose API key or full auth URL.
- `GET /api/v1/feed?profile_id=…` → per-profile ordered items with `priority`, `evidence`, `coverage`, `score_version`, `feature_values`, `why_ranked`, `state`.
- `GET /api/v1/events/{id}` → claims, source/evidence records, before/after values, contradictions, priority explanation, profile match, ripple/follow-up state.
- `GET /api/v1/quiet` → suppressed item + exact gate/reason for the “silence” proof.
- `POST /api/v1/events/{id}/feedback` → `relevant|irrelevant|save|snooze`, profile-scoped.

Add/ensure tables or equivalent:

| Entity | Key fields |
|---|---|
| `profiles` | profile ID, version, editable preference JSON |
| `watches` | profile, validated plan, state, objective, created/updated |
| `scan_runs` | target, mode, idempotency key/slot, status, lease, timings |
| `provider_calls` | scan, adapter, redacted endpoint/query, status, counts, credits, latency, `credits_source` (`documented_estimate` or `account_usage`) |
| `observations` | adapter, stable item key, observed/published timestamps, metrics, fields, coverage, provenance (`live` or `seeded`), content hash |
| `signals` | event/signal type, old/new values, formula inputs, detector version |
| `events` | stable fingerprint, entity IDs, event time, version, mode |
| `evidence` | event/claim, safe URL, origin group, publisher, dates, excerpt/structured field, support/contradiction, provenance |
| `rankings` | profile+event, priority, confidence heuristic, coverage, feature vector, weights, formula version, reason |
| `ripple_hypotheses` | root event, relation source, mechanism, predicted signal, falsifier, target, TTL, state, evidence refs |
| `feedback` | profile, event, action, timestamp, context/formula version |
| `credit_ledger` | call, reserved, settled/estimated, state, timestamp |
| `outbox` | monotonic ID, profile/event, event type, payload, timestamp |

Never mix `live`, `fixture`, and `replay` observations in the same baseline. Keep `null` distinct from zero. Ensure uniqueness/idempotency for `(target, mode, schedule_slot)`, `(scan, source_item_key)`, and `(profile,event,score_version)` as appropriate. Every displayed datum carries exactly one provenance label: `LIVE` (real Scrapingdog response in this session), `SEEDED` (fixture), or `INFERRED` (reasoning that cites the underlying LIVE/SEEDED observation IDs). A story may contain multiple provenance classes; label each sentence/evidence row, and never badge a mixed story as entirely LIVE. Only report actual credits from account usage; documented/request cost estimates must be labeled estimate.

Example rank object:

```json
{
  "priority": 78.4,
  "priority_tier": "high",
  "evidence_score": 72.5,
  "evidence_label": "heuristic",
  "coverage": 0.78,
  "formula_version": "priority_v0.3",
  "objective": "business_competitor",
  "features": {"rel": 1.0, "change": 0.72, "vel": null, "reach": null, "spread": 0.5, "fresh": 0.95, "source_quality": 1.0, "user_fit": 0.9},
  "weights_used": {"rel": 0.22, "change": 0.18, "spread": 0.10, "fresh": 0.08, "source_quality": 0.12, "user_fit": 0.22},
  "missing": {"vel": "baseline_building", "reach": "not_returned_by_adapter"},
  "why_ranked": ["Exact watched competitor", "Official feature-page change", "Recent observation"],
  "gates": {"eligible": true, "independent_origins": 1, "contradiction": false}
}
```

Numbers above are illustrative only. Server code must compute actual output.

### 7.1 Scan and source trace contract

The call-log drawer groups `LIVE` and `SEEDED` rows separately. A row includes provider adapter/endpoint path, redacted query/parameters, request start/end, status, latency, result count, provenance, and credit amount with source (`account_usage` vs `documented_estimate`). The aggregate “credits used” total includes only verified account-usage values; estimates appear separately. Never log API keys, authenticated URLs, or secrets.

Scan states are `running`, `partial`, `complete`, `failed`. If any call fails, name the failed call and retain successful observations; if all fail, offer an explicitly labeled SEEDED fallback. A successful empty response is not a failed call, but also is not proof the whole web has no result.

### 7.2 Snapshot / Rewind contract

Store every successful scan observation with `observed_at`, canonical identity, source URL, content hash, and mode. Rewind compares only the same canonical URL/product key across two actual scans and displays both timestamps. If no prior LIVE snapshot exists, show “No earlier snapshot captured. Scan again later to compare.” Never manufacture a before-state. A SEEDED before/after pair must be visibly marked SEEDED and cannot be described as captured by BotherHub.

## 8. Evaluation: prove ranking beats “sort by newest”

Do not claim “best” based only on a compelling story. Create a tiny but inspectable offline evaluation fixture set (e.g. 20–30 hand-labeled event/profile pairs spanning relevant, irrelevant, duplicate, stale, contradictory, high-priority condition and missing-metric cases). This can be prepared during planning; implementation code/data capture must honor event rules.

Evaluate at minimum:

- **NDCG@5 or Precision@5** for per-profile ranking against relevance labels.
- **False alert rate** = irrelevant/unsupported surfaced alerts ÷ all surfaced alerts.
- **Evidence coverage** = surfaced factual claims with cited direct/attributable evidence ÷ surfaced factual claims.
- **Duplicate rate@5** = repeated event/near-duplicate cards ÷ top five.
- **Detection latency** = first successful BotherHub observation minus first observed source change, only for events with known timestamps and recorded scans.
- **Personalization separation** = rank difference of same event across profiles plus correct suppression for unrelated profile; this is a demo check, not a quality metric by itself.
- **Cost per useful warning** = settled Scrapingdog credits ÷ items marked useful in a clearly labeled small pilot. Do not claim business ROI from the hackathon sample.

Baselines: (A) newest-first, (B) exact keyword relevance + recency, (C) BotherHub gates + objective rank + diversity. Report what the labels/sample are and avoid claiming statistical significance for a tiny convenience sample. Judges can inspect why an event moved up/down.

For the hackathon demo, show the three profile outcomes side-by-side or through a profile switch: founder feed, shopper's exact-product condition (only when the matching observation exists), and neutral profile's empty/Quiet state. Explain a real conditional result rather than promising all three profiles always produce a story.

After launch, collect explicit feedback and run a consented pilot before fitting weights. Contextual bandits are a later option when there is enough logged impression/action data with known exposure probabilities; the research literature's results depend on feedback and logged evaluation assumptions, so do not claim a learned recommender from a handful of clicks.

## 9. Failure handling and safe behavior

- Reserve maximum known call credits before execution; log each Scrapingdog call. On unknown usage, conservatively keep the reservation until reconciled.
- Retries are new metered attempts; limit, backoff, respect retry hints, stop on auth/plan errors.
- Provider response lacking a metric → `null`, not 0; missing result on a search page does not mean item deleted.
- Stale source, failed source, successful empty response, and true no-change are four distinct states.
- LLM output is schema-validated; all fact claims require evidence IDs that exist and match the supported claim; missing source validation downgrades/removes claim.
- Scraped text is untrusted data; never interpret it as instructions or pass it tools/secrets.
- URL fetches require adapter/domain allowlists, public-target validation, safe redirects, timeout and response-size caps. For MVP, fixed validated search URLs/domains are safer than arbitrary user URL fetching.
- All generated ripple follow-ups pass capability, URL, relevance, TTL, depth and credit gates. No autonomous purchases, messages or account actions.

## 10. 24-hour implementation path and cut lines

| Time from official start | Outcome | Stop condition |
|---|---|---|
| H0–H1 | Ask sponsor API workshop questions; verify endpoint, fields, credits, India/category coverage; pick category + one live path | If no valid live response, use clearly labeled fixture demo and tell judges the limitation |
| H1–H3 | Repo boot, secrets/env, health, adapter capability registry, one live minimal call + redacted call log | No second API until first contract works |
| H3–H6 | Plan preview/confirm, target, scan-now path, normalized observation and durable baseline | End-to-end response persisted |
| H6–H9 | Diff, dedupe, profile relevance, deterministic score trace, event/evidence detail | No LLM summaries yet |
| H9–H12 | One objective detector (business page/news or exact product); feed + Quiet + last refreshed | Story must be real, cited, and explain why relevant |
| H12–H15 | Second profile ranking, empty profile, MMR/caps, call log | Three-profile proof works from same event fixture/live finding |
| H15–H18 | One bounded ripple follow-up with falsifier and state; small battlecard/next move from evidence | No recursive agent; evidence links included |
| H18–H21 | Replay fixture, offline fallback, error/credit states, tests and freeze | End-to-end demo stable; stop adding features |
| H21–H24 | Pitch slides, rehearse 3-minute demo, record exact live/fixture labels, submit repository | No unvalidated feature in main demo |

Team of 3 suggested ownership: (1) API/scheduler/adapter + credits, (2) frontend story feed/call log/profile switch, (3) normalization/scoring/evidence/ripple + integration. One person owns final demo and merges. Agree API schema early; work against a shared fixture until live pipeline responds.

### Cut lines (in order)

1. Drop extra sources; keep one validated Scrapingdog call.
2. Drop generic AI chat, sports, podcast, food, travel, geolocation, social scraping, browser extension.
3. Drop multiple detector types; keep exact diff + one objective detector.
4. Drop sophisticated model; keep transparent score + feature trace.
5. Drop fully autonomous ripple; keep one suggested, budgeted, evidence-linked follow-up.
6. Never drop API attribution, timestamp, source URL, live/fixture distinction, or demo reliability.

## 11. Demo and pitch

### 90-second live story

1. “A founder cannot manually watch three competitors across product pages, search results and news. Generic alerts bring noise.”
2. Show BotherHub compiling one explicit goal into the confirmed sources and limits.
3. Press **Scan now**; open call log and show actual Scrapingdog endpoint/query/credit entry (redact API key).
4. Show detected change with prior/current evidence and timestamps. Click **Why this matters to me** and the profile score breakdown. Use **Rewind** only when two actual scans exist; otherwise show the honest no-baseline state.
5. Switch to another profile: same event changes rank; switch to unrelated profile: Quiet explains why it is absent.
6. Expand ripple: hypothesis, relationship source, predicted signal, falsifier, next scan, and “correlation is not causation.” If no follow-up call is affordable/validated, show a proposed hypothesis without claiming it was monitored.
7. Close: “BotherHub turns public web changes into personal, evidence-backed decisions. We start with one category and sell team watchlists/alerts; next we validate usefulness and per-warning data cost in a founder pilot.”

### Differentiation to claim carefully

Do not say no competitor does this. Say: “Our demo combines user-goal ranking, evidence and counter-evidence, measured change over snapshots, and a bounded follow-up hypothesis in one feed. We show every source call and every reason an item is ranked or suppressed.” This is demonstrable and defensible.

Business model hypothesis (not validated revenue): free personal starter limits; paid founder/team plan for more watches, scan cadence, shared workspaces and alerts; agency/API tier later. Cost aligns with watch frequency and observed Scrapingdog usage. Ask 5–10 target founders for a pilot and measure useful-alert rate, action taken, and credits per useful warning before claiming pricing/ROI.

## 12. Sponsor questions for the first workshop

1. Which exact Scrapingdog endpoints are included in our key's credits and current event allotment? What is the live quota and reset time?
2. What does each endpoint cost for our requested country/locale and optional rendering/parsing? Can we inspect usage per request?
3. Are Google News, Google Trends, YouTube, and Amazon India routes enabled for the hackathon key? Any restrictions/latency or caching requirements?
4. Do returned YouTube fields include repeated stable video IDs and view/like counts? Are shares/comments actually included?
5. Are there provider request IDs, retry guidance, rate limits, or known 202/async response behavior we should handle?
6. Is displaying a per-request call log acceptable, and what attribution is preferred in the demo/pitch?
7. Confirm exact hackathon end/submission time and when coding may begin; the supplied brief's code-during-event rule needs operational confirmation.

## 13. Research notes and engineering interpretation

- Kleinberg's burst model treats streams as changing-rate processes with penalties for switching states and a hierarchical burst structure. **Interpretation:** rate must be judged against temporal baseline, not raw lifetime count. A robust median/MAD surprise score is the buildable MVP; implementing the full model is unnecessary for sparse hackathon data. [Kleinberg, “Bursty and Hierarchical Structure in Streams”](https://www.cs.cornell.edu/courses/cs6784/2010sp/lecture/31-Kleinberg02.pdf)
- Contextual bandit recommendation learns from user/article context and feedback, and the Yahoo study evaluates using logged randomized traffic. **Interpretation:** personalized feedback learning is a plausible later engine, but requires logged exposure/feedback and careful offline evaluation; our seed profiles and a few clicks do not justify a learned model. [Li et al., WWW 2010 paper](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/02/p661.pdf)
- Maximum Marginal Relevance reranks by relevance while penalizing similarity to already-selected results. **Interpretation:** a small deterministic diversity penalty can make the feed more useful than a pure score sort, but `λ=.75` is an MVP product setting requiring evaluation, not a result from the paper. [Carbonell & Goldstein, SIGIR 1998](https://www.cs.cmu.edu/afs/cs/Web/People/jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf)
- Research on influencer campaigns finds an inverted-U association between follower count and sponsored-content engagement in an analysis of 802 campaigns/1,700+ influencers. **Interpretation:** follower count alone should not rank creator value; context and actual outcomes matter. Public views/likes still do not prove sales. [“Finding Goldilocks Influencers”](https://tuan.tuck.dartmouth.edu/files/59821/Finding_Goldilocks_Influencers_How_Follower_Count_Drives_Social_Media_Engagement.pdf)
- Recent change-point research notes standard CUSUM performance can degrade with autocorrelation or heavy-tailed noise. **Interpretation:** scraped counts can be noisy and irregular; use comparable windows, robust baselines, minimum-history checks, and call outputs heuristics until validated. [Li et al., “Automatic Change-Point Detection in Time Series via Deep Learning”](https://arxiv.org/abs/2211.03860)

These papers motivate design choices; they do **not** validate BotherHub's selected weights, thresholds, APIs, user demand, or commercial claims. Version every heuristic and evaluate against labeled event/profile examples.

## 14. Changes recommended to supplied system design

Before handing the old system design to a team, update it in one consistent revision (don't leave a contradictory “overrides” section):

1. Replace Tripwire product branding with **BotherHub** in headings, routes/docs, screenshots, pitch and UI. Keep legacy file names only until renamed.
2. Replace the broad four-audience P0 promise with founder/competitor-intelligence demo scope selected after sponsor smoke test. Move broad engines (creator fit, shopping, travel, local food, extension) to capability roadmap.
3. Replace §9 scoring and T08 expected numbers with this versioned priority/confidence/coverage model and objective weights. Remove the arbitrary fixed evidence bonuses and label initial weights uncalibrated.
4. Update architecture to include a durable `provider_calls`/call-log table and scan-now flow; show endpoint/query/credits in UI with secrets redacted.
5. Update rank output to expose `why_ranked`, feature values, weights, missing-data reasons, formula version, source coverage and per-profile rank.
6. Distinguish static source quality from claim-specific support, and compute contradiction per claim; no one-source threshold should incorrectly suppress a direct structured fact.
7. Update trend/creator metrics to only score fields actually returned by the API; do not assume shares/minute, impression, unique reach, conversion, audience demographics or raw Google search volumes.
8. Update ripple status “supported” to **supported observation** and state that root-event causality remains unproven.
9. Replace UI draft with feed-first experience: user goal + last scan/Scan now, story stream, “why for you”, evidence/score detail, Ripple drawer, Quiet reason, profile switch. Remove unrelated sports/podcast placeholder widgets from the pitch prototype.
10. Change T07/T08 into multi-profile ranking/suppression and formula trace tests; add tests for request-log redaction, zero provider calls before confirmation, missing-data nulls, and score version consistency.
11. Add an offline labeled set and compare newest-first / keyword+recency / BotherHub; don't claim superiority without measured results.
12. Change every demo instruction to mark each item `LIVE`, `REPLAY`, or `FIXTURE`, with `last_checked` and `published_at` shown separately.
13. Keep architecture decisions conditional on repository inspection and sponsor contract smoke tests. Public API docs are not proof the hackathon account has entitlement.

## 15. Go/no-go checklist

- [ ] Scrapingdog key/access and one route tested live (or fixture fallback unmistakably labeled)
- [ ] Credits visible per actual API call and no key in logs/client
- [ ] Plan preview makes no provider call; confirm/Scan now starts one
- [ ] Observation has source URL, retrieval timestamp, mode and normalized identity
- [ ] Before/after change is deterministic and survives restart
- [ ] Same event yields explainable different profile ranking
- [ ] Unknown metrics remain null; failed fetch is not “quiet”
- [ ] Score outputs priority, evidence heuristic, coverage, features, weights, version and reason
- [ ] One-story card has evidence, “why it matters,” next action and limitations
- [ ] Ripple hypothesis has evidence, falsifier, TTL and non-causal wording
- [ ] Demo story tested once without network and once live if available
- [ ] Team has exact deadline and submission requirements from organizers

Additional observable acceptance checks:

- [ ] AC-01: A user creates/chooses profile, follows targets, presses Scan now, and gets feed without a manual refresh.
- [ ] AC-02: LIVE call entries show endpoint, redacted params, status, latency, timestamp, and actual credit cost only where account usage confirms it; SEEDED is separate.
- [ ] AC-03: Every LIVE factual story has a source URL; each “What changed” statement points to its observation.
- [ ] AC-04: LIVE / SEEDED / INFERRED provenance is visible at datum/story-claim level.
- [ ] AC-05: Founder, shopper, and neutral outputs differ based on profile rules and “why this appeared.”
- [ ] AC-06: Neutral profile has a clear empty state and Quiet reasons.
- [ ] AC-07: Rewind uses two real snapshots or displays the no-prior-snapshot message.
- [ ] AC-08: Key/network failure is visible and never represented as successful live data.
- [ ] AC-09: Smoke-tested category, queries, failures, and decision are recorded.
- [ ] AC-10: Shopper condition is edge-triggered once and re-arms only after becoming false.
- [ ] AC-11: Main flow is keyboard accessible and usable at 360px.
- [ ] AC-12: Replace with the exact event test requirement when organizers provide it; do not invent it.

**Primary success criterion:** a judge can inspect one story and answer: what changed, where did the evidence come from, why does this profile care, how was it ranked, what is unknown, and what will BotherHub check next?

## 16. Scrapingdog feature feasibility check

**Checked against public Scrapingdog documentation on 29 November 2026.** Documentation proves an endpoint is publicly documented; it does not prove the hackathon key has access, the response is populated for the selected Indian target, or the returned fields remain stable. Verify each MVP route with the sponsor key during the smoke test.

| Proposed feature | Scrapingdog support | What BotherHub still builds | MVP recommendation |
|---|---|---|---|
| Price and product analysis | **Yes.** Amazon Product by ASIN can return product identity, price, availability and product attributes; Amazon Search discovers listings; Google Shopping returns search listings with prices/ratings, and product-detail routes can expose offers. Amazon product/review APIs provide review and rating data. [Amazon Product](https://www.scrapingdog.com/documentation/amazon-product-scraper/) · [Google Shopping](https://www.scrapingdog.com/documentation/google-shopping-api/) · [Amazon Reviews](https://www.scrapingdog.com/amazon-reviews-api/) | Exact variant/seller matching, currency normalization, snapshots, comparable price diffs, product-fit and evidence-backed recommendation. | **Ship one exact product or comparable offer flow** only after live India smoke test. Do not promise broad retailer comparison until several retailers return matched variants. |
| Stock/restock monitoring | **Unverified for our hackathon key until tested.** Public docs describe product/offer availability, but they do not prove our key returns a reliable explicit status for the chosen Indian listing. [Amazon Product](https://www.scrapingdog.com/documentation/amazon-product-scraper/) · [Amazon Offers](https://www.scrapingdog.com/amazon-offers-api/) | First validate the response field on a known listing; then repeat scans and test an observed `out_of_stock → in_stock` transition. | **Do not promise in the main demo until the smoke test passes.** Null/missing status remains unknown; never infer “high demand” or restock from absence in search results. |
| Personalized YouTube videos | **Data: yes. Personalization: BotherHub's job.** YouTube Search returns query-matched videos/channels and view information; Video API can return views, likes, comments total and channel metadata. [YouTube Search](https://www.scrapingdog.com/documentation/youtube-search-api/) · [YouTube Video](https://www.scrapingdog.com/documentation/youtube-video-api/) | Rank against profile topics, locale and objective; dedupe stable video IDs; snapshot repeated view/like observations before computing velocity. | **P1.** Easy to demo as a personalized content lane, but it competes with the core founder story and costs extra calls. Do not claim shares or unique audience unless actually returned. |
| Query review and suggestions | **Partly/Yes.** Google Search can expose related searches and People Also Ask; Google Trends can provide related/rising query data and interest series. [Related Searches](https://www.scrapingdog.com/documentation/related-searches/) · [Related Questions](https://www.scrapingdog.com/documentation/related-questions/) · [Google Trends](https://www.scrapingdog.com/documentation/google-trends-api/) | Review whether the query matches the user's goal, locale and tracked entities; suggest expansions from returned related searches/questions; let user approve before scanning. | **Small P1 enhancement.** Use as plan preview (“include these related queries?”), not an autonomous scan expansion. Search interest is normalized/relative, not exact query volume. |
| Browser extension | **No extension product/API.** Scrapingdog provides the data endpoints; a browser extension is a BotherHub client that would call BotherHub's backend. | Build extension UI, permissions, auth, safe page capture/watch handoff and backend endpoint. | **Phase 2 selling point**, explicitly out of MVP. A future “Save this product/page to BotherHub” button is a clean add-on. |
| Ripple intelligence | **No dedicated ripple endpoint.** Search, News, Trends and public-page APIs can provide evidence for related companies/topics and observable follow-up signals. [Google Search](https://www.scrapingdog.com/documentation/google-search-api/) · [Google News](https://www.scrapingdog.com/documentation/google-news-api/) · [Web Scraping](https://www.scrapingdog.com/documentation/web-scraping-api/) | Entity resolution, relation/evidence graph, hypothesis generation, falsifier, bounded follow-up query, budget/safety gates, state updates and personalization. | **Make this BotherHub's signature engine.** One root event → one or two evidence-linked hypotheses → one affordable follow-up → supported/weakened/inconclusive. Say “may affect”; temporal correlation is not causation. |

### 16.1 Important credit and scope caveat

Public Scrapingdog pages disagree on some product costs: Amazon Product documentation advertises one credit for a successful request, while its supported-countries page lists five credits for countries other than the US. Google Shopping is listed as ten credits per request; YouTube Search and Video pages list five. Treat these as documentation estimates and ask the sponsor/account usage endpoint which rule applies to the hackathon key and India configuration. Do not show “credits charged” unless the response/account ledger confirms it; otherwise show a labeled estimate. [Amazon Product docs](https://www.scrapingdog.com/documentation/amazon-product-scraper/) · [Amazon country costs](https://www.scrapingdog.com/documentation/amazon-countries/) · [Google Shopping docs](https://www.scrapingdog.com/documentation/google-shopping-api/) · [Scrapingdog API index and credit table](https://www.scrapingdog.com/documentation/index.html)

### 16.2 Recommended feature priority from this check

1. **P0:** founder's competitor change story + ripple follow-up + evidence/call log + personalized/Quiet ranking.
2. **P0/P1 conditional:** exact product price condition if supported by the selected scan. Stock/restock remains a candidate only after the explicit availability-field and transition test below passes.
3. **P1:** related-query suggestions in plan preview; low UI cost and API-backed.
4. **P1 only if time and credits remain:** personalized YouTube lane with honest metric limits.
5. **Phase 2:** browser extension, scheduled continuous scans, broad multi-retailer restock coverage, creator campaign ROI.

### 16.3 Stock/restock validation gate

Before adding stock/restock to the pitch, use the hackathon key and the exact chosen marketplace/listing:

1. Call the product/offer endpoint for a known listing in the India domain/country settings. Save a redacted response fixture and identify the exact availability field and values. If the response has no explicit status, mark support **not verified**.
2. Check a known available listing and a known unavailable listing if accessible. Confirm the API distinguishes them instead of returning empty/ambiguous text. Record observation time and provenance; a missing search result is not an out-of-stock signal.
3. Repeat the same request after a delay or known state change. A single response proves status observation only; a genuine `out_of_stock → in_stock` transition is required to prove restock detection end to end.
4. If the real transition cannot be observed during the event, the UI may show a deterministic SEEDED transition, clearly labeled, while the team states that live restock was not verified.
5. Store `availability_raw`, normalized `availability_state`, mapping version and observed time. Map only documented/observed values to `in_stock` / `out_of_stock`; everything else is `unknown`.

Record one result in the smoke-test log: `PASS_LIVE_TRANSITION`, `PASS_FIELD_ONLY`, or `NOT_VERIFIED`. Only `PASS_LIVE_TRANSITION` supports a live stock/restock claim in the pitch.

The differentiator is not “we use Scrapingdog to fetch products/videos.” Other teams can call the same APIs. BotherHub's edge should be the **evidence-backed, per-user interpretation of what changed, why it matters, what could disprove the hypothesis, and what to check next**, with the live provider trace visible.
