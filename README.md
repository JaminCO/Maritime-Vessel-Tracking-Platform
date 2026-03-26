# Maritime Vessel Tracking Platform — Backend

Full Python/FastAPI backend for real-time AIS vessel tracking, fleet management, and vessel verification.

## Stack

| Layer | Technology |
|---|---|
| Framework | FastAPI + Uvicorn |
| Database | PostgreSQL 15 + PostGIS |
| Cache | Redis 7 |
| ORM | SQLAlchemy 2 (async) |
| Migrations | Alembic |
| Auth | JWT (python-jose) + bcrypt |
| AIS Data | AISStream WebSocket |
| PDF | ReportLab |
| Container | Docker + Docker Compose |

## Project Structure

```
maritime_backend/
├── app/
│   ├── main.py                    # FastAPI app, lifespan, CORS
│   ├── api/v1/
│   │   ├── router.py
│   │   └── endpoints/
│   │       ├── auth.py            # login, register, refresh, /me
│   │       ├── vessels.py         # details, position, history, manifest
│   │       ├── fleet.py           # my-vessels, status, assign
│   │       ├── verification.py    # submit, status, admin approve/reject
│   │       ├── traffic.py         # density, other-vessels, conditions
│   │       └── websocket.py       # WSS /live?token=<jwt>
│   ├── core/
│   │   ├── config.py              # Settings from .env
│   │   ├── security.py            # JWT + bcrypt
│   │   └── dependencies.py        # Depends: db, current_user, roles
│   ├── db/
│   │   ├── session.py             # Async SQLAlchemy engine
│   │   └── redis.py               # Redis pool
│   ├── models/                    # SQLAlchemy ORM models
│   ├── schemas/schemas.py         # Pydantic request/response models
│   ├── services/                  # Business logic layer
│   │   ├── user_service.py
│   │   ├── vessel_service.py
│   │   ├── verification_service.py
│   │   ├── fleet_service.py
│   │   ├── traffic_service.py
│   │   ├── manifest_service.py    # PDF generation
│   │   └── websocket_manager.py   # WS broadcast manager
│   └── workers/
│       └── aisstream_worker.py    # AISStream background connector
├── migrations/
│   └── versions/0001_initial.py   # All tables + indexes
├── tests/test_api.py
├── .env.example
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## Quick Start

### 1. Environment

```bash
cp .env.example .env
# Fill in: SECRET_KEY, AISSTREAM_API_KEY, DATABASE_URL, SYNC_DATABASE_URL
```

### 2. Start infrastructure

```bash
docker compose up db redis -d
```

### 3. Install & migrate

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
```

### 4. Run

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
# Docs: http://localhost:8000/docs
```

### Or run everything in Docker

```bash
docker compose up --build
```

## API Quick Reference

All routes prefixed with `/api/v1`. Protected routes require `Authorization: Bearer <token>`.

| Service | Key Endpoints |
|---|---|
| Auth | POST /auth/login, /auth/register, /auth/refresh  GET /auth/me |
| Vessels | GET /vessels/:mmsi, /vessels/:mmsi/position, /history, /manifest |
| Fleet | GET /fleet/my-vessels, /fleet/my-vessels/status  POST /fleet/assign |
| Verification | POST /verification/submit  GET /verification/status/:id |
| Admin | GET /admin/verification/pending  POST /admin/verification/:id/approve or /reject |
| Traffic | GET /traffic/density, /other-vessels, /conditions, /active-count |
| WebSocket | WSS /live?token=<access_token> |

## WebSocket Events

Connect: `wss://your-host/api/v1/live?token=<access_token>`

| Event | Payload |
|---|---|
| `position_update` | `{ mmsi, lat, lon, heading, speed, timestamp }` |
| `vessel_status_change` | `{ mmsi, navigational_status }` |
| `fleet_alert` | `{ type, mmsi, message }` |

## User Roles

| Role | Access |
|---|---|
| `fleet_operator` | Submit verifications, view own fleet, read traffic |
| `admin` | All above + approve/reject verifications, assign vessels |
| `viewer` | Read-only |

## AISStream Worker

Runs automatically as a background task on app startup. Connects to AISStream, writes positions to Redis (5-min TTL), broadcasts `position_update` events to all WebSocket clients, and batch-inserts history to PostgreSQL.

Auto-reconnects with exponential backoff (5s → 120s). To run standalone:

```bash
python -m app.workers.aisstream_worker
```

## Tests

```bash
pytest tests/ -v
```

## Key Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@host/db` |
| `SYNC_DATABASE_URL` | `postgresql://user:pass@host/db` (Alembic) |
| `REDIS_URL` | `redis://localhost:6379/0` |
| `SECRET_KEY` | Long random string for JWT signing |
| `AISSTREAM_API_KEY` | Your AISStream key |
| `AIS_BOUNDING_BOX` | `min_lat,min_lon,max_lat,max_lon` (default: Nigerian waters) |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins |

## Production Notes

- Run behind NGINX with SSL; restrict `ALLOWED_ORIGINS` to your frontend domain
- Store secrets in AWS Secrets Manager — never hardcode them
- Deploy the AISStream worker as a **singleton pod** in Kubernetes
- Add PostgreSQL partitioning on `position_history` once data grows
- Use Redis Sentinel/Cluster for HA
