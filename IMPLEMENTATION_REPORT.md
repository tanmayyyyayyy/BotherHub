# BotherHub — Implementation Report

**Status:** Research/provider expansion implemented; live smoke-tested with the configured Scrapingdog key, with Google Trends follow-up needed.
**Product name:** BotherHub.
**Track fit:** Search & Market Insights.

## What is in the repository

### Product and UI

- BotherHub lighthouse logo and Beam lighthouse mascot as React/SVG components.
- Founder and personal-interest onboarding, local demo profile selection, and a personalized feed shell.
- Research screen with Web & News, Trend movement, Product prices, and Hiring signals modes; results connect to the selected profile, saved watches, and prior observed signals.
- Source cards, source filters, per-engine request status, request trace, observed price/availability fields where returned, and explicit heuristic labels.
- “Ask Beam” contextual helper for explaining the currently loaded screen evidence and next steps. It is a local deterministic helper, not an LLM connection.
- On-demand “Scan now”, refresh state, story details, evidence links, Rewind, feedback, Quiet feed, and Scrapingdog call-log drawer.
- Responsive layouts and a red, navy, and signal-blue brand system based on the supplied logo/mascot and UI references.

### Backend and signal logic

- FastAPI API with profile, watch, plan preview/confirmation, scan, feed, Quiet, story, feedback, call-log, Rewind, research, and bounded ripple-investigation routes.
- Capability-routed Scrapingdog adapters for Google Search, Google News, Google Trends, Google Shopping, Google Jobs, and Amazon Product lookup by ASIN.
- Provider-specific normalization for product prices/seller/rating, job roles/location, and the Google Trends relative 0–100 series; repeat scans create price/trend change events.
- Provider health endpoint and estimate-based credit display; the server loads the ignored `backend/.env`, and credentials never enter frontend code or traces.
- Geo/topic or company/product-anchored watches; profile-specific ranking and explicit provenance labels.
- Snapshot comparison and Rewind; ranking is a heuristic, never presented as a calibrated probability.
- Price threshold alerts and a restock state transition that requires an observed out-of-stock state followed by an in-stock state. Unknown availability cannot create a restock event.
- Bounded follow-up for ripple investigation; ripple output remains a hypothesis with evidence links and a falsifier.
- Persistent SQLite storage for local MVP operation; raw provider payloads are not persisted wholesale.

### Documentation

- Product requirements, engine/system blueprint, shareable DOCX blueprint, setup instructions, and this implementation report.

## Latest roadmap-aligned improvements

- Corrected relevance ranking so owning a watch no longer automatically makes every result relevant; entity, topic, interests, objective and freshness are exposed as score factors.
- Added “Bother Score” explanation in story detail with context factors, score version, evidence coverage and a clear non-probability label.
- Added an observed-event → possible-effect → next-signal ripple chain, with hypotheses visibly separated from observations.
- Added an explicit note when an event has only one attached source and no independent corroboration.
- Added a two-observation product price comparison in Rewind when both captured prices and currencies are comparable; it does not claim an all-time low or recommend buying.
- Added live-search demo shortcuts for market/company movement, emerging topics, and product/review research. They use connected APIs and do not substitute synthetic live results.
- Added capability-specific modes and localized provider requests. Specialist modes do not call unrelated APIs; exact Amazon ASINs use Amazon Product rather than a broad shopping search.
- Added provider failure messaging so a failed signal source is explicit and available evidence remains visible.

## Verification performed

- Frontend TypeScript/Vite production build passed with `npm run build`.
- Backend Python syntax compilation passed.
- Ten backend unit/API-route tests passed, covering mode routing, country localization, price/product/job/trend normalization, credit estimates, and credential redaction.
- `git diff --check` passed.
- Desktop and mobile login screenshots rendered through the visual QA tool. Browser automation was unavailable in this Codex session, so interactive in-browser navigation of Research modes was not performed.
- Live API smoke checks returned HTTP 200 for Google Search, Google News, Google Jobs, Amazon Product, and Google Shopping (Shopping succeeded on sequential retry after a parallel 429). Google Trends returned HTTP 400 even with the documented minimal request.

## Known limits and honest demo claims

- Google Trends is integrated, but its endpoint returned a generic HTTP 400 with the current account; the mode falls back to Search evidence and never fabricates a trend chart. Follow up with Scrapingdog support/account configuration.
- Credit amounts are estimates from provider documentation, not account-confirmed usage. India-market coverage should be checked against the selected category.
- Amazon Product lookup requires an ASIN/product URL; one observation is not price history. A real restock requires two observed states in order.
- Email/password signup and login issue server-side expiring sessions; the individual Creator Audit API requires a valid session. Most other profile-scoped routes still lack ownership checks, so do not treat this MVP as a secure multi-user service. Add route-wide authorization, rate limits, and deployment security before public production use.
- Scanning is initiated by the user. Continuous or scheduled monitoring and the browser extension are Phase 2.
- Ranking is a transparent heuristic; it is not trained and its numeric score is not a probability. Ripple relationships are hypotheses, not causal claims.
- The supplied design references contained sample content and metrics. Those were treated as visual examples and were not promoted as verified BotherHub results.

## Recommended event-day smoke test

1. Add the event Scrapingdog key only to the backend environment.
2. Run a geo/topic Google Search and Google News query for the selected category and inspect the call log.
3. Confirm returned URLs, timestamps, result fields, provider status, and documented credit estimates.
4. If product lookup is in the demo, test an exact ASIN and inspect price/availability fields. Validate two consecutive availability observations before claiming restock detection works live.
5. Keep the pitch centered on the working end-to-end flow and label unavailable signals clearly.
