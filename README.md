# Reaction Royale

**Find the target. Beat the clock. Become the champion.**

Reaction Royale is a QR-based, real-time multiplayer visual-search competition. Each round synchronizes exactly 40 server-generated buttons across all players.

## Technology stack

- Frontend: React 19, TypeScript, Vite, Tailwind CSS, Zustand
- Backend: Python 3.12, FastAPI, WebSockets, SQLAlchemy 2, Alembic
- Data: SQLite for local development; PostgreSQL supported for production
- Real-time/cache: Redis, with an in-memory test fallback
- QR: server-generated PNG QR codes

## Features

- 40-button grids: 8×5 on desktop/tablet and 5×8 on mobile
- Cryptographically random room IDs and QR joining links
- Host lobby, match-duration selection, automatic rounds, live telemetry, and early match ending
- Server-authoritative answer validation and duplicate-submission prevention
- Server-deadline countdown, false-start detection, reaction-time scoring, and leaderboards
- Top-five player leaderboard during matches; full final leaderboard after completion
- WebSocket reconnection, player presence, and Redis Pub/Sub broadcasting
- Final podium, match statistics, and CSV export
- Responsive desktop, tablet, and mobile UI

## Local setup

Requirements: Python 3.12+, Node.js 20+, npm, and Redis 7+.

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

cd ..\frontend
npm install
```

Copy [.env.example](.env.example) to `.env` and to `backend/.env` if running the backend from that directory. The example uses local SQLite and Redis; replace secrets and database settings for production.

Start Redis:

```powershell
redis-server --port 6379
```

Start the backend:

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in a second terminal:

```powershell
cd frontend
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173`.

## PostgreSQL and Redis

PostgreSQL is supported in production. Set `DATABASE_URL` to `postgresql+asyncpg://...` and `SYNC_DATABASE_URL` to `postgresql+psycopg://...`, then run `alembic upgrade head`. Redis must be reachable at `REDIS_URL` for presence and Pub/Sub fan-out. Match deadlines and round state are persisted in PostgreSQL so a backend restart can resume the lifecycle.

## Testing

```powershell
cd frontend
npm test
npm run build

cd ..\backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m pytest -m e2e -q
```

## Development routes

- `/` — landing and room-code joining
- `/host` — create a room
- `/host/:roomId` — lobby and host controls
- `/join/:roomId` — player joining
- `/player/:roomId` — live player gameplay and personal statistics
- `/arena/:roomId` — read-only spectator view
- `/results/:roomId` — final rankings and match statistics

Additional documentation: [setup](docs/setup.md), [architecture](docs/architecture.md), [API](docs/api.md), and [deployment](docs/deployment.md).

## Deploy to Render

The repository includes a Render Blueprint in [`render.yaml`](render.yaml). Push the repository to GitHub, then in Render choose **New → Blueprint**, select the repository, and apply the Blueprint. It creates persistent PostgreSQL and Redis services, an HTTPS backend with WebSocket support, and a static frontend. Render generates the application secrets.

The initial Blueprint uses `reaction-royale-web.onrender.com` and `reaction-royale-api.onrender.com`; update `PUBLIC_APP_URL`, `FRONTEND_URL`, and `CORS_ORIGINS` on the API service if Render assigns different service URLs or a custom domain. The frontend build variables use the API and WSS service URLs from the Blueprint. Check `/api/health`, then create a room and verify that its QR code opens the public frontend URL before testing joins from a second device.
