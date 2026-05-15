# Sentinel Vision · AI Surveillance Operations Portal

End-to-end demo built around the role: a portal that ingests camera frames,
runs a computer vision pipeline, asks an LLM (or a deterministic rule-based
fallback) for a calm threat assessment, persists every event, and pushes
updates to dashboards in real time over WebSocket.

The stack maps directly to the job description's *Must Have / Nice to Have*
columns.

## What it covers

| JD requirement | Where in this project |
|---|---|
| Python, FastAPI, AsyncIO | `backend/app` — fully async FastAPI app, async SQLAlchemy, async LLM via `httpx` |
| JavaScript / TypeScript, frontend | `frontend/` — React 18 + TypeScript + Vite, modular components |
| SQL & NoSQL | `backend/app/db.py` uses async SQLAlchemy; SQLite by default, Postgres by swapping `DATABASE_URL` |
| REST, WebSockets, JSON | `backend/app/routers/incidents.py` (REST) + `routers/ws.py` (`/ws/incidents`) |
| Containerization (Docker) | `backend/Dockerfile` (multi-stage: builds frontend, bundles into a single Python image) + `docker-compose.yml` |
| Testing (PyTest, Jest/Vitest) | `backend/tests/` (pytest + pytest-asyncio); `frontend/src/App.test.tsx` (Vitest + Testing Library) |
| Unix/Linux ready | Stateless containers, env-driven config, no Windows-only paths |
| **AI / ML & CV** | `backend/app/services/vision.py` (OpenCV face + motion + scene metrics) |
| **Media processing** | Pipeline decodes, resizes, annotates frames, encodes back to PNG |
| **LLM** | `backend/app/services/llm.py` — Google **Gemini** (`generateContent` with structured JSON output) **and** a deterministic rule-based fallback so it runs offline |
| Production-grade patterns | Pub/sub broadcaster, structured Pydantic schemas, graceful LLM degradation, env config |

## Architecture

```
                 +-------------------+        WebSocket   +-------------------+
   image  --->   |  FastAPI ingest   | -----+--------->   |  React dashboard  |
   upload        |  /api/incidents   |      |             |  (live updates)   |
                 +---------+---------+      |             +-------------------+
                           |                |
              decode/resize|                | publish
              OpenCV face / motion /        |
              brightness / edges            |
                           |                |
                           v                v
                 +-------------------+   +-------------------+
                 |   LLM threat      |   |   Broadcaster     |
                 |   assess (Gemini  |   |   (async pub/sub) |
                 |   or rule fallbk) |   +-------------------+
                 +---------+---------+
                           |
                           v
                 +-------------------+
                 |  SQLAlchemy ORM   |  -> SQLite by default,
                 |  (async)          |     Postgres by config
                 +-------------------+
```

## Quick start (local dev)

### 1. Backend

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The API is at <http://127.0.0.1:8000>, interactive docs at `/docs`.
Optional: copy `.env.example` to `.env` and set `GEMINI_API_KEY` to enable
LLM-generated assessments. Without it the rule-based generator runs.
Get a key at <https://aistudio.google.com/app/apikey>.

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api`, `/health`,
and `/ws` to the backend.

## Tests

```powershell
cd backend
python -m pytest -q

cd ..\frontend
npm test
```

## Docker

The frontend is just static assets, so there's no separate frontend container.
A single multi-stage image builds the React app, then bundles it into the
Python backend image which serves both the API and the UI.

```bash
docker compose up --build
```

- App + API on <http://localhost:8000> (UI and `/api/*` from the same origin)
- A named volume (`sentinel-data`) persists the SQLite DB between runs.

To enable the LLM in the container, set `GEMINI_API_KEY` in the environment
before `docker compose up`, or uncomment it in `docker-compose.yml`.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness + LLM provider status |
| `POST` | `/api/incidents` | Multipart upload `file`, `camera_id`, `source` -> runs pipeline + LLM, persists, broadcasts |
| `GET` | `/api/incidents?limit&offset&level&camera_id` | Paged incident list (annotated image omitted) |
| `GET` | `/api/incidents/{id}` | Full incident incl. annotated frame (data URL) |
| `GET` | `/api/incidents/stats` | Counts by threat level, last 24h, cameras, avg motion |
| `WS` | `/ws/incidents` | Streams `{type: "incident", payload: Incident}` JSON messages |

## Configuration (env vars)

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./sentinel.db` | Any async SQLAlchemy URL |
| `GEMINI_API_KEY` | _(unset)_ | If set, uses Gemini `generateContent`; else rule-based fallback |
| `GEMINI_MODEL` | `gemini-2.5-flash` | e.g. `gemini-2.5-flash`, `gemini-2.5-pro` |
| `GEMINI_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta` | Override for proxies / alt regions |
| `CORS_ORIGINS` | Vite dev URLs | JSON list |
| `MAX_IMAGE_SIDE` | `1600` | Frames are downscaled to this longest side |
| `MOTION_MIN_AREA` | `2500` | Minimum contour area before reporting motion box |

## Next steps a reviewer would expect

These are intentionally left as obvious extensions to keep the demo focused:

- Replace Haar face cascade with **YOLOv8 / RT-DETR** (ONNX Runtime) — the
  pipeline interface (`vision.analyse_frame`) already returns generic
  `Detection` objects, so a model swap is local.
- Add **GStreamer / FFmpeg** RTSP intake — replace the upload endpoint with a
  background asyncio task that pulls frames every N ms.
- Promote SQLite to **Postgres** and add **Redis Streams** in place of the
  in-process broadcaster for multi-worker fan-out.
- Add **Prometheus** metrics middleware (`prometheus_fastapi_instrumentator`)
  and a Grafana dashboard.
- Kubernetes manifests + GitHub Actions CI (lint, test, build, push image).
