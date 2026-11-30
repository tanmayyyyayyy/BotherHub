# Deploying BotherHub

BotherHub runs as a **single-origin full-stack app**: FastAPI serves both `/api/v1/*` and the built React (`frontend/dist`) bundle on one port.

## 1. Environment Variables (`backend/.env`)
Copy `backend/.env.example` to `backend/.env` and set:
- `SCRAPINGDOG_API_KEY` — required for live web, news, Amazon, YouTube, Instagram, Maps, and Jobs data.
- `DATABASE_PATH` — defaults to `./data/botherhub.sqlite3` (in Docker: `/app/backend/data/botherhub.sqlite3`).
- `ALLOWED_ORIGINS` — comma-separated origins if frontend is hosted separately (not needed for single-origin Docker/Render).

## 2. Option A — Docker / Docker Compose (Any VPS, Railway, Fly.io)
```bash
docker compose up --build -d
```
App runs on `http://localhost:8000` with persistent SQLite storage in the `botherhub_data` volume and health check at `/api/v1/health`.

## 3. Option B — Render (1-Click Blueprint)
1. Push this repo to GitHub.
2. In Render, choose **New → Blueprint** and select this repository. The blueprint uses Render's Free web service plan and does not attach paid persistent storage.
3. Enter your `SCRAPINGDOG_API_KEY` in the Render environment prompt and deploy.
4. Free instances sleep after inactivity and their local files are ephemeral. This app's SQLite demo data will be lost after a restart, spin-down, or redeploy. Keep this deployment for demos; persistent production data requires a paid disk or an external database.

## 4. Option C — Bare-Metal / Linux Server (No Docker)
```bash
cd frontend && npm ci && npm run build
cd ../backend && pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
