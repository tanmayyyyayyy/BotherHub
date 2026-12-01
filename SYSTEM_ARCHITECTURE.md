# BotherHub system architecture

## Runtime overview

```mermaid
flowchart LR
  U[Guest or profile] --> UI[React + TypeScript app]
  UI --> API[FastAPI /api/v1]
  API --> INT[Intent + region + profile context]
  INT --> ROUTER[Capability / mode router]
  ROUTER --> SD[Scrapingdog adapters]
  SD --> NORM[Normalize, deduplicate, rank]
  NORM --> SYN[Deterministic synthesis + intelligence]
  SYN --> DB[(SQLite: profiles, watches, evidence, scans)]
  SYN --> UI
  DB --> FEED[Feed, changes, alerts, ripple evidence]
  FEED --> UI
```

## Request path

1. The UI sends a query, selected mode, profile, and optionally a target country to `POST /api/v1/research`.
2. The API validates the request, loads the profile and active watches, resolves a country/language context, and chooses the adapter set for the detected intent.
3. Selected providers run concurrently. Provider errors are captured per engine so a partial result can still be returned. The server caches eligible Scrapingdog calls briefly and records redacted request metadata.
4. Results are normalized, canonical URLs are deduplicated, and evidence is ranked with query match, profile context, freshness, regional hints, and exact-phrase match. Scores are labelled heuristic.
5. Deterministic synthesis adds mode-specific analysis and references. The response includes the provider calls, evidence, synthesis, and source provenance.
6. Dedicated on-demand scans persist observations and compare them with the previous observation for the same watch/source/adapter. Google News stories can receive a bounded Ripple hypothesis and one follow-up search.

## Engines and what they do

| Engine | Provider | Used for |
|---|---|---|
| Google Search | Scrapingdog | Web research, SEO/SERP, jobs fallback, keyword match, evidence and rank checks |
| Google News v2 | Scrapingdog | News mode, business context, news feed, Ripple inputs and selected research modes |
| Google Trends + autocomplete | Scrapingdog | Trend time series and related topic suggestions; search/news fallback when series is unavailable |
| Google AI Mode | Scrapingdog | AI answer and citation comparison against traditional Google results |
| Google AI Overview | Embedded in Google Search response | Extracted from Search payload when returned; it is not a separate provider call in this implementation |
| Google Shopping | Scrapingdog | Product price comparison and fallback when Amazon data is unavailable |
| Amazon Search / Product / Offers | Scrapingdog | Product discovery, exact ASIN details, price/availability and seller offers; review data is read from Product response when supplied |
| Google Jobs | Scrapingdog | Regional job listings and hiring signals |
| LinkedIn Company / Jobs | Scrapingdog | Company profile and hiring observations in company intelligence |
| Google Ads Transparency | Scrapingdog | Public ad activity in company intelligence/convergence |
| Google Patents | Scrapingdog | Patent/search activity in research and convergence |
| Google Finance | Scrapingdog | Finance mode and optional ticker enrichment in the dedicated convergence route |
| Google Play Store | Scrapingdog | App discovery in product convergence |
| Google Maps | Scrapingdog | Local places, ratings, and address results |
| YouTube Search | Scrapingdog | Public creator/video mentions in convergence |
| Bing / DuckDuckGo / Yahoo Search | Scrapingdog | Search adapters; default Keyword Match selects Google, Bing, and Yahoo, while DuckDuckGo remains available as an adapter |

The application does not call an LLM to generate claims. Google AI Mode/Overview content is provider-supplied; BotherHub's comparison, review themes, hiring observations, relevance rank, and convergence score are deterministic heuristics. Provider credit figures are documentation estimates, not verified account charges.

## Mode routing

Routing is selective to keep each request focused. General web research uses Google Search; News uses Google News; Trends uses Trends plus Search and can fall back to topic suggestions and News; Price uses Amazon discovery and Google Shopping (exact ASIN queries use Amazon Product, with Shopping fallback); default Keyword Match runs Google, Bing, and Yahoo; SEO uses Google Search; company/business research adds only relevant news/jobs/company, ads, finance, or patents sources; local search uses Google Maps. DuckDuckGo has an adapter but is not selected by the default Keyword Match route. The dedicated `POST /api/v1/intelligence/converge` route chooses product or company dimensions and runs them concurrently. A legacy SerpApi Yahoo client remains in the source tree but is not called by the current research route.

## Intelligence logic

- **AI search comparison:** compares unique top SERP domains against citations observed in AI Mode/Overview, then reports shared and SERP-only domains. This is a query-level snapshot, not a stable visibility percentage.
- **Customer pain:** groups returned Amazon review text into themes and labels keyword/rating-based sentiment. It reports the number analyzed and is explicitly heuristic; it does not claim a population-wide complaint rate.
- **Company/hiring:** summarizes observed job listings by location and technology terms. It describes listings, not company intent.
- **News Ripple:** converts an observed news story into a falsifiable follow-up hypothesis; it is not a causal claim.
- **Signal Convergence:** counts active evidence dimensions and unique source domains. A Medium/High tier now requires at least 3 active dimensions and 3 distinct domains; otherwise the score is capped below 42 and the tier remains Low. The result remains a heuristic priority signal.
- **Personalized ranking:** combines query relevance, profile/watch context, freshness, regional hints, and phrase match; available evidence is ranked, not treated as a confidence probability.

## Operational boundaries

- `GET /api/v1/capabilities` exposes configured capability and provider metadata; `/providers/health` shows setup and recent call status without exposing credentials.
- Live results depend on provider account access, credentials, and upstream coverage. A provider being wired into code does not prove it is enabled for the account.
- Raw provider payloads and raw visitor IP addresses are not exposed to the UI. IP-based region detection is country context only.
- Email/password signup and login issue expiring account sessions, and personal Creator Audit checks its session token. Most profile-scoped endpoints still accept profile IDs without checking account ownership; add authorization to all such routes, rate limits, durable storage, and monitored background jobs before public production use.
