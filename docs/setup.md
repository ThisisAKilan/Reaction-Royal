# Local Setup & Development Guide

## Prerequisites
- Python 3.12+
- Node.js 20+ (LTS) & npm
- PostgreSQL 16+ (or Docker)
- Redis 7+ (or Docker)

## 1. Environment Variables
```bash
cp .env.example .env
```
Update `DATABASE_URL`, `SYNC_DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, `HOST_TOKEN_SECRET`, `PLAYER_SESSION_SECRET`, `HOST_CREATION_KEY`, and `PUBLIC_APP_URL`. Hosts enter `HOST_CREATION_KEY` on the room-creation screen; never expose it in frontend build variables.

## 2. Database & Redis Setup
Ensure PostgreSQL and Redis are running, then apply Alembic migrations:
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
```

## 3. Run Backend & Frontend
```bash
# Terminal 1 (Backend)
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 (Frontend)
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## 4. Testing Commands
```bash
# Backend Unit & Integration Tests
cd backend
pytest -v -m "not e2e"

# Frontend Unit Tests & Production Build
cd frontend
npm test
npm run build

# End-to-End Browser Tests (requires Playwright Chromium: playwright install chromium)
cd backend
pytest -v -m e2e

# Load Test (with backend running and LOAD_TEST_ROOM_ID set)
cd backend
locust -f tests/locustfile.py --host http://127.0.0.1:8000
```
