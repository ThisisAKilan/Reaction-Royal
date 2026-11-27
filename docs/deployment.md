# Production Deployment Guide

## Render Blueprint (recommended)

The root `render.yaml` provisions a PostgreSQL database, Redis Key Value, Docker backend, and static frontend.

1. Push the repository to GitHub and connect it to Render.
2. Select **New → Blueprint**, choose the repository, and apply `render.yaml`.
3. Keep the generated secrets. Render generates secure values for the backend secrets, including `HOST_CREATION_KEY`. Share the host creation key only with trusted hosts; it is entered at room creation and must not be added to frontend build variables.
4. Wait for the database, Redis, backend, and static site deployments to complete.
5. In the API service, verify `PUBLIC_APP_URL`, `FRONTEND_URL`, and `CORS_ORIGINS` match the exact frontend URL Render assigned. If you use a custom domain, change all three and redeploy the API.
6. If the frontend/API service names or domains are changed, update `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` on the static site and redeploy it.
7. Check `https://reaction-royale-api.onrender.com/api/health`; it should report the database and Redis as connected.
8. Create a room and ensure its QR link uses the frontend's HTTPS URL. Join it from a second device or a different network and verify the lobby, WebSocket status, synchronized target, and leaderboard.

The PostgreSQL database uses Render's persistent managed storage. Select a paid database plan for production data retention; free database instances may expire. The backend web service must remain on an always-on plan during live matches because sleeping instances disconnect WebSockets. The static frontend is served over HTTPS, and its WebSocket URL is configured with `wss://`.

## Option A: Docker Compose on a VM

1. Point a DNS A/AAAA record to the VM and configure HTTPS at a reverse proxy or hosting load balancer.
2. Copy `.env.example` to `.env`.
3. Replace every `replace-with-*` value, including PostgreSQL password and all three application secrets.
4. Set `PUBLIC_APP_URL=https://royale.example.com` and `CORS_ORIGINS=https://royale.example.com`.
5. Use a 64-character-or-longer random value for `SECRET_KEY`, `HOST_TOKEN_SECRET`, `PLAYER_SESSION_SECRET`, and `HOST_CREATION_KEY`.
6. Deploy:

```bash
docker compose -f deployment/docker-compose.yml up -d --build
docker compose -f deployment/docker-compose.yml logs -f backend frontend
```

Postgres and Redis data are stored in Docker volumes `pgdata` and `redisdata`. The backend automatically runs Alembic migrations before Uvicorn starts. The public frontend and WebSocket/API traffic are served by Nginx on port 80.

## Option B: Separate managed frontend and backend

### PostgreSQL
Create a managed PostgreSQL database. Set:

```text
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST:5432/DATABASE
SYNC_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE
```

### Redis
Create managed Redis and set its TLS/non-TLS connection URL:

```text
REDIS_URL=rediss://default:PASSWORD@HOST:6379/0
```

### Backend
Deploy `deployment/Dockerfile.backend` to Render, Railway, Fly.io, or an application VM. Configure:

```text
ENVIRONMENT=production
PUBLIC_APP_URL=https://royale.example.com
FRONTEND_URL=https://royale.example.com
CORS_ORIGINS=https://royale.example.com
DATABASE_URL=...
SYNC_DATABASE_URL=...
REDIS_URL=...
SECRET_KEY=...
HOST_TOKEN_SECRET=...
PLAYER_SESSION_SECRET=...
HOST_CREATION_KEY=...
```

The backend must be reachable over HTTPS and support WebSocket upgrades.

### Frontend
Deploy `frontend/` to a static host or container. Set build variables:

```text
VITE_API_BASE_URL=https://api.royale.example.com
VITE_WS_BASE_URL=wss://api.royale.example.com
```

For a frontend and backend behind the same HTTPS origin, leave both values empty and use same-origin `/api` and `/ws` routes.

## QR verification

After deployment, create a room and call:

```bash
curl https://api.royale.example.com/api/rooms/ROOM_ID/qr --output room-qr.png
```

The returned joining URL must be:

```text
https://royale.example.com/join/ROOM_ID
```

It must never contain `localhost`, `127.0.0.1`, or an HTTP protocol.

## Multiplayer verification

1. Open the host URL on a desktop or phone.
2. Create a room and display its QR code.
3. Join from at least two devices or networks using QR links or room IDs.
4. Confirm both players appear in the lobby and that WebSocket status is connected.
5. Host selects a duration and starts the match once.
6. Verify both players receive exactly 40 buttons and the same target, then confirm the next round starts automatically.
7. Submit answers from both devices and verify server-updated scores and rankings.

## Production checklist

- `/api/health` returns `status=healthy` with database and Redis connected.
- PostgreSQL and Redis use managed persistence or Docker volumes.
- HTTPS is active for the frontend and backend.
- WebSockets use `wss://` across a non-loopback network.
- CORS allows only the deployed frontend origin.
- QR URLs use the public HTTPS frontend origin.
- Rate limiting and host/player secrets are enabled.
- Database and Redis connection strings contain no credentials in source control.
