# BotherHub

BotherHub is a personalized public-web intelligence feed. Users set a business or personal lens, save geo/product/company-anchored contexts, run scans on demand, and review ranked observations with source evidence and cautious interpretations.

## Run locally

Start the API in one terminal:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp -n .env.example .env
# Add SCRAPINGDOG_API_KEY to .env to enable live provider requests.
uvicorn app.main:app --reload --port 8001
```

Start the web app in another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal. API docs are at `http://localhost:8001/docs`. Research and scans run on demand. The Research page routes to Web & News, Trend movement, Product prices, or Hiring signals. Without a Scrapingdog key, live results are unavailable and the UI says so.

## Product docs

- [Implementation report](IMPLEMENTATION_REPORT.md): shipped features, verification, and known limits.
- [Roadmap status](ROADMAP_STATUS.md): which parts of the Web Intelligence OS vision are live, partial, or still need data integrations.
- [Engine blueprint](BOTHERHUB_ENGINE_BLUEPRINT.md): scoring, detection, evidence, and architecture plan.
- [Product requirements](PRODUCT.md): audience, positioning, visual and evidence principles.
- [Product blueprint (DOCX)](BotherHub%20Product%20Blueprint.docx): shareable product document.

## MVP boundaries

The connected adapters are Google Search, Google News, Google Trends, Google Shopping, Google Jobs, and Amazon Product lookup by ASIN. The live smoke test verified Search, News, Jobs, Amazon Product, and Shopping; Google Trends returned HTTP 400 with the configured account and needs provider follow-up. Amazon price/availability needs repeat observations for history and transition claims. Search and story ranking are heuristics, not calibrated probabilities. Authentication, scheduled polling, and the browser extension are not implemented in this MVP.
