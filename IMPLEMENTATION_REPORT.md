# BotherHub — Implementation Report

**Status:** Hackathon MVP implementation present; live provider validation pending.
**Product name:** BotherHub.
**Track fit:** Search & Market Insights.

## What is in the repository

### Product and UI

- BotherHub lighthouse logo and Beam lighthouse mascot as React/SVG components.
- Founder and personal-interest onboarding, local demo profile selection, and a personalized feed shell.
- Research screen that accepts a topic, company, product, or market query and connects results to the selected profile, saved watches, and prior observed signals.
- Source cards, source filters, per-engine request status, request trace, observed price/availability fields where returned, and explicit heuristic labels.
- “Ask Beam” contextual helper for explaining the currently loaded screen evidence and next steps. It is a local deterministic helper, not an LLM connection.
- On-demand “Scan now”, refresh state, story details, evidence links, Rewind, feedback, Quiet feed, and Scrapingdog call-log drawer.
- Responsive layouts and a red, navy, and signal-blue brand system based on the supplied logo/mascot and UI references.

### Backend and signal logic

- FastAPI API with profile, watch, plan preview/confirmation, scan, feed, Quiet, story, feedback, call-log, Rewind, research, and bounded ripple-investigation routes.
- Scrapingdog adapters for Google Search, Google News, and Amazon Product lookup by ASIN.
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

## Verification performed

- Frontend TypeScript/Vite production build passed with `npm run build`.
- Backend Python syntax compilation passed with `python3 -m py_compile backend/app/main.py`.
- `git diff --check` passed.
- Local UI preview checked for the branded feed and login layout.
- No automated test suite was run; no live Scrapingdog request was made in this validation.

## Known limits and honest demo claims

- A Scrapingdog API key was not configured during the UI validation. Live API coverage, credits, Indian market results, and a real Amazon restock transition still need the event key smoke test.
- Amazon Product lookup requires an ASIN/product URL; one observation is not price history. A real restock requires two observed states in order.
- The front-end login is a local demo flow, not authentication or account security. Do not expose this build publicly without adding server-side identity, ownership checks, rate limits, and deployment security.
- Scanning is initiated by the user. Continuous or scheduled monitoring and the browser extension are Phase 2.
- Ranking is a transparent heuristic; it is not trained and its numeric score is not a probability. Ripple relationships are hypotheses, not causal claims.
- The supplied design references contained sample content and metrics. Those were treated as visual examples and were not promoted as verified BotherHub results.

## Recommended event-day smoke test

1. Add the event Scrapingdog key only to the backend environment.
2. Run a geo/topic Google Search and Google News query for the selected category and inspect the call log.
3. Confirm returned URLs, timestamps, result fields, provider status, and documented credit estimates.
4. If product lookup is in the demo, test an exact ASIN and inspect price/availability fields. Validate two consecutive availability observations before claiming restock detection works live.
5. Keep the pitch centered on the working end-to-end flow and label unavailable signals clearly.
