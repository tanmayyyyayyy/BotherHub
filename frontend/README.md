# BotherHub web app

React + TypeScript UI for the FastAPI backend. It uses the supplied login/onboarding references and `Styles.pdf` palette/type style. The login is a local demo entry, not authentication; session profile IDs are kept in browser local storage.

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

Set `SCRAPINGDOG_API_KEY` in the backend environment to enable live scans. Without it, the feed labels live scanning as unavailable. The UI supports founder and personal-interest profiles, anchored watches, on-demand scans, the Scrapingdog call log, per-story evidence, feedback, and Rewind. It does not claim scheduled monitoring or real user authentication.
