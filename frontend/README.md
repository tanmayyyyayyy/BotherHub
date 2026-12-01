# BotherHub web app

React + TypeScript UI for the FastAPI backend. Guests can explore regional feeds, and users can sign up or sign in with email and password. Personal Creator Audits require a valid account session; most other profile-based API routes are still MVP/demo flows without full ownership authorization.

## Run

```bash
cd frontend
npm install
npm run dev
```

Vite proxies `/api` to `http://localhost:8001` by default. Set `BACKEND_URL` to change the target. Start the backend separately from `backend/`:

```bash
cd backend
uvicorn app.main:app --reload --port 8001
```

Set `SCRAPINGDOG_API_KEY` in the backend environment to enable live provider-backed searches and scans. Without it, live requests are unavailable; seeded scans remain explicitly labelled demo data. The UI includes business and personal profiles, creator evaluation and audit tools, anchored watches, on-demand scans, the Scrapingdog call log, per-story evidence, feedback, and Rewind. It does not implement scheduled monitoring or full ownership protection for every API route.
