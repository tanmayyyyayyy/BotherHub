# BotherHub

**Find the signal. Check the evidence. Understand what might happen next.**

BotherHub is a region-aware research and market-intelligence workspace for founders, teams, and individual creators. It brings public web research, news monitoring, product and keyword research, and creator analysis into one app—with links back to the evidence behind the results.

It is designed to help answer three questions:

1. **What changed?**
2. **Why could it matter to my market or interests?**
3. **What source should I check next?**

> BotherHub is a hackathon-stage product. Provider access depends on the configured account and region. Rankings, rate estimates, and Ripple outputs are heuristics or hypotheses—not guarantees.

## What you can do

- **Personalized feed:** follow a company, product, or geographic topic. Results are ranked using the selected profile, topic, region, and available freshness signals.
- **News + Ripple Engine:** monitor recent news and inspect possible second-order effects. Ripple appears in the News experience and is clearly labelled as a hypothesis that should be checked against evidence.
- **Research:** investigate a question across the selected sources. Research is a separate workflow from News and includes Web & News, AI Search vs SERP, Signal Convergence, Company 360, SEO competitors, Business & Hiring, Patents, Finance, Trends, Products, Local & Maps, and Keyword Match modes.
- **Product and price research:** discover product listings and compare observed prices from Amazon and Google Shopping where those providers return data. Exact Amazon product lookup needs an ASIN or Amazon product URL.
- **Keyword and SEO research:** inspect regional search results, matching pages, and competitor domains. Keyword Match compares Google, Bing, and Yahoo results; available engines can fail independently.
- **Influencer evaluation for businesses:** shortlist creators, compare observed reach and topic fit, and review estimated fees against a campaign brief.
- **Creator audit for individuals:** compare public views with followers, benchmark up to three creators, estimate sponsorship rates, and find related public sponsor results. Running a personal audit requires an account sign-in.
- **Region-aware results:** BotherHub can use the visitor’s network region or a selected country to localize supported searches. A VPN may change the detected network region. The app does not show or store the raw visitor IP as a user-facing result.
- **Evidence and operations:** inspect source links, provider status, request traces, live/seeded provenance, scan history, Rewind snapshots, and alert conditions.
- **Ask Beam:** a deterministic, contextual helper for the current screen. It is not an LLM or an autonomous research agent.

## How it works

```mermaid
flowchart LR
  U[User, profile, query, region] --> W[React + TypeScript web app]
  W --> A[FastAPI /api/v1]
  A --> C[Intent and capability router]
  C --> P[Selected search and data providers]
  P --> N[Normalize, deduplicate, record provider status]
  N --> R[Rank evidence and produce deterministic analysis]
  R --> D[(SQLite: profiles, watches, scans, observations)]
  R --> W
  D --> F[Feed, alerts, Rewind, Ripple evidence]
  F --> W
```

1. The user chooses a research mode or starts an on-demand scan.
2. The API resolves the query’s intent and country/language context, then chooses the providers relevant to that request.
3. Provider requests run concurrently. A failed provider is reported, while successful providers can still contribute partial results.
4. Results are normalized and duplicate URLs are merged. BotherHub ranks evidence using deterministic, explainable heuristics.
5. For scans, observations are stored and compared with earlier observations for the same watch and source. News stories may receive a bounded Ripple hypothesis and follow-up search.

## Search and data providers

The app uses **Scrapingdog** for its search and data adapters. The API capability router selects only the sources needed for a mode; every adapter does not run on every query.

| Provider adapter | Used for |
|---|---|
| Google Search | Web research, SEO/SERP, evidence, rank checks, and search fallback |
| Google News v2 | News monitoring and news evidence |
| Google Trends + Trends autocomplete | Trend series and related topic suggestions |
| Google AI Mode | AI Search vs SERP comparison |
| Google Shopping | Product discovery and price comparison/fallback |
| Amazon Search, Product, Offers | Product discovery, exact ASIN details, offers, and returned price/availability fields |
| Google Jobs, LinkedIn Jobs | Regional hiring signals and company research |
| Google Maps | Local places, ratings, and address results |
| Google Ads Transparency, Patents, Finance, Play Store | Company research and Signal Convergence enrichment |
| LinkedIn Company, X Profile | Company and social-signal enrichment where selected |
| YouTube Search/Channel/Video/Comments, Instagram Profile | Creator discovery, public creator metrics, and engagement checks where selected |
| Bing, DuckDuckGo, Yahoo Search | Additional search adapters; Keyword Match currently selects Google, Bing, and Yahoo |

### Fallback behavior

- If a **Google Search** request fails, the research route attempts **Yahoo Search through Scrapingdog** and returns any available results.
- If **Google Trends** errors or returns no series, BotherHub can add Trends topic suggestions and Google News evidence. It does not invent a time series.
- Product searches use Amazon discovery and Google Shopping. For an exact ASIN/product request, Google Shopping can be tried if Amazon Product errors or returns no result.
- Multi-engine results are collected independently so one search engine’s error does not discard successful results from the others.

The older standalone SerpApi Yahoo adapter remains in the source tree, but the current research fallback and Keyword Match route use Scrapingdog’s Yahoo adapter. **A SerpApi key is not required for the current routes.**

### Provider credits and API keys

Set `SCRAPINGDOG_API_KEY` only in the backend environment. The app displays provider-documentation credit estimates for some requests; these are **not account-confirmed charges** and are not reconciled with your provider dashboard. Check Scrapingdog directly for actual credits, limits, and account access. An adapter existing in code does not guarantee that your key can access that endpoint.

## Intelligence and trust boundaries

- **Personalized ranking:** combines query relevance and available profile/watch, region, freshness, and source signals. Scores are heuristics, not probabilities.
- **Ripple:** describes a possible follow-up effect and a signal to check. It does not prove that one event caused another.
- **Signal Convergence:** summarizes the evidence dimensions and source domains returned for a query. Its tier is a heuristic priority aid, not a verified business outcome.
- **Creator sponsorship rates:** use observed or user-entered view metrics and niche benchmarks. Results are estimates, not quotes from brands.
- **Live vs seeded data:** live provider results and seeded demo observations are labelled separately. Seeded data must not be presented as live provider evidence.
- **IP and location:** country-level network context is used for localization; raw visitor IP addresses are not returned to the UI or saved as profile data.
- **AI:** BotherHub does not make an OpenAI/LLM call to generate its core research conclusions. Google AI Mode data, when selected and available, comes from the upstream provider. Ranking, synthesis, and Beam’s help are deterministic application logic.

## Run locally

### Requirements

- Python 3.12+
- Node.js 20.19+ or 22.12+ (Vite 8 requirement)
- A Scrapingdog API key for live provider-backed searches (optional for local UI and seeded demo flows)

### 1. Configure the backend

From the repository root:

```bash
cp -n backend/.env.example backend/.env
```

Add your key to `backend/.env`:

```dotenv
SCRAPINGDOG_API_KEY=your_key_here
```

Keep `.env` files and API keys out of Git and frontend code.

### 2. Start the API

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8001
```

The API creates a local SQLite database at `backend/data/botherhub.sqlite3` by default. Interactive API documentation is available at [http://localhost:8001/docs](http://localhost:8001/docs).

### 3. Start the web app

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal, usually [http://localhost:5173](http://localhost:5173). Vite proxies `/api` to `http://localhost:8001`; set `BACKEND_URL` if the API runs elsewhere.

Without a Scrapingdog key, live searches cannot run. The API’s seeded scan mode is explicitly marked as demo data and should not be confused with live results.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `SCRAPINGDOG_API_KEY` | Enables Scrapingdog-backed live research and scans | Unset |
| `DATABASE_PATH` | SQLite database file | `./data/botherhub.sqlite3` from `backend/` |
| `SCRAPINGDOG_TIMEOUT_SECONDS` | Upstream request timeout | `40` seconds |
| `MAX_CALLS_PER_SCAN` | Maximum provider calls for one scan | `12` |
| `ALLOWED_ORIGINS` | Allowed browser origins when frontend/API are hosted separately | Local Vite origins |
| `BACKEND_URL` | Vite development proxy target | `http://localhost:8001` |

The server loads `backend/.env` at startup. Existing shell environment variables take precedence.

## API overview

All API routes use the `/api/v1` prefix.

| Route | Purpose |
|---|---|
| `GET /health` | API status and whether Scrapingdog is configured |
| `GET /region` | Country/region context from network headers or an explicit country override |
| `GET /capabilities` | Available provider adapters and capability routing metadata |
| `GET /providers/health` | Provider configuration and recent call status; does not return API keys |
| `POST /auth/signup`, `/auth/login`, `/auth/logout` | Create an account, sign in, and revoke the current Creator Audit session |
| `POST /research` | Run a capability-routed research query |
| `POST /news` | Load the News desk and Ripple context |
| `POST /keyword-rank` | Run a regional keyword/SERP check |
| `POST /intelligence/converge` | Gather and summarize selected company/product signal dimensions |
| `POST /influencers/discover` and `/influencers/evaluate` | Discover and compare creators for a business campaign |
| `POST /creators/audit` | Audit an individual creator’s channel and estimated sponsorship rates; requires an account session token |
| `POST /scans`, `GET /scans/{id}`, `GET /feed` | Run an on-demand scan, check its status, and load ranked observations |
| `GET /stories/{id}`, `/stories/{id}/rewind`, `/quiet` | Inspect evidence, prior snapshots, and lower-priority stories |

Full request schemas and additional routes are available from `/docs` while the API is running.

## Authentication and security scope

Email/password signup and login are available. Passwords are hashed, and personal Creator Audit requests require a server-issued, expiring account session token. Signing out revokes that token.

This is still a hackathon MVP: **most profile, watch, feed, and research endpoints are not yet protected by account ownership authorization**. Do not treat it as a production multi-user security boundary. Before public production use, add ownership checks to all profile-scoped routes, rate limiting, password reset/email verification, and managed database/session operations.

## Deploy

The Docker image builds the React frontend and serves it with FastAPI on one origin. To run locally with Docker:

```bash
cp -n backend/.env.example backend/.env
# Add SCRAPINGDOG_API_KEY to backend/.env
docker compose up --build
```

Open [http://localhost:8000](http://localhost:8000). Docker Compose persists SQLite in the `botherhub_data` volume.

For Render, push the repository to GitHub, create a new Blueprint from `render.yaml`, and enter `SCRAPINGDOG_API_KEY` in the service environment. The Blueprint uses a **free web service without a persistent disk**; the instance may sleep, and SQLite data can be lost on restart or redeploy. Use persistent storage or a managed database for data that must survive deployments. See [DEPLOY.md](DEPLOY.md) for the deployment details.

## Project structure

```text
backend/
  app/main.py          FastAPI routes, provider orchestration, scans, and auth
  app/scrapingdog.py   Scrapingdog adapters, normalization, estimates, and cache
  app/intelligence.py  Research synthesis, creator scoring, and deterministic logic
  app/scoring.py       Story relevance and priority scoring
  app/db.py            SQLite schema and transaction helpers
  tests/               Backend tests
frontend/
  src/App.tsx          Main app navigation, profiles, feed, and research UI
  src/NewsRipplePage.tsx News desk and Ripple interface
  src/CreatorAudit.tsx Individual creator audit and rate card
  src/InfluencerEvaluator.tsx Business campaign creator evaluation
  src/KeywordRankChecker.tsx Keyword/SERP check
SYSTEM_ARCHITECTURE.md System diagram, engine inventory, and ranking logic
DEPLOY.md              Docker and Render deployment notes
```

## Verification

Run the frontend production build and backend test suite from the repository root:

```bash
cd frontend && npm run build
cd ../backend && python3 -m unittest discover -s tests
```

Live provider smoke checks are separate from unit tests and require a working API key and provider access. Check the provider status endpoint and inspect each request trace before presenting live results.

## Further reading

- [System architecture and engine inventory](SYSTEM_ARCHITECTURE.md)
- [Product requirements](PRODUCT.md)
- [Engine blueprint](BOTHERHUB_ENGINE_BLUEPRINT.md)
- [Implementation report and known limits](IMPLEMENTATION_REPORT.md)
- [Roadmap status](ROADMAP_STATUS.md)
- [Deployment guide](DEPLOY.md)
