# Reaction Royale — System Architecture

## Overview
Reaction Royale is a QR-based, real-time multiplayer 30-button visual-search reaction competition platform.

```
[ Host Browser ] ──REST/WS──▶ [ FastAPI + Uvicorn ] ──SQLAlchemy 2.0──▶ [ PostgreSQL 16 ]
[ Player Mobile ] ──REST/WS──▶ [  (Stateless API)  ] ──redis.asyncio───▶ [ Redis 7/8 (Pub/Sub + State) ]
[ Arena Display ] ────WS─────▶ [                   ]
```

## Core Components
1. **Frontend (`frontend/`)**: React 19, Vite, TypeScript, Tailwind CSS, Zustand, Axios, Native WebSocket client.
   - Mobile-first `5x6` grid (`grid-cols-5`) and desktop `6x5` grid (`sm:grid-cols-6`) rendering 30 simultaneous buttons with fixed positions per round.
   - NTP-style clock offset synchronization (`/api/time`) + `performance.now()` monotonic reaction measurement.
2. **Game Engine (`backend/app/game/`)**:
   - `engine.py`: Cryptographic (`secrets.SystemRandom`) 30-button generator using 8 palette colours (`RED`, `BLUE`, `GREEN`, `YELLOW`, `PURPLE`, `ORANGE`, `PINK`, `CYAN`), unique `(colour, number)` pairs, non-sequential shuffling, and guaranteed single valid target selection.
   - `scoring.py`: Server-authoritative scoring (`<150ms: 100`, `150-199: 90`, `200-249: 80`, `250-299: 70`, `300-399: 50`, `400-499: 30`, `500+: 10`, `wrong: -25`, `false_start: -25`, `no_response: 0`) with cumulative zero-floor and timing plausibility validation.
   - `leaderboard.py`: Deterministic tie-breaking (`cumulative_score DESC`, `best_reaction_ms ASC`, `average_reaction_ms ASC`, `joined_at ASC`).
3. **Persistence (`backend/app/models/game.py` & `migrations/`)**:
   - PostgreSQL source of truth with unique constraints enforcing unique room IDs, unique usernames per room, unique round numbers (1–20), 30 unique grid positions per round, and single attempt per eligible player per round (`uq_player_one_attempt_per_round`).
4. **Real-Time & Scalability (`backend/app/redis/client.py` & `websocket/manager.py`)**:
   - Redis caches active room state, player sessions, round eligibility snapshots, live leaderboard JSON/ZSETs, presence sets, and distributes events across backend instances via `rr:channel:{room_id}` Pub/Sub.
5. **Security (`backend/app/security/`)**:
   - Cryptographic room IDs (`RR-XXXXXX`), HMAC-SHA256 hashed host tokens (`host_sessions`), HMAC-signed player session tokens, HTML/XSS input sanitization, sliding-window rate limiting, and server-side score/target validation.
