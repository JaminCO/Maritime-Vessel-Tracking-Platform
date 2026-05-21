"""
Maritime Vessel Tracking Platform — FastAPI Application
"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1.router import api_router
from app.db.redis import init_redis, close_redis
from app.workers.aisstream_worker import AISStreamConnector
from app.workers.simulation_worker import TrafficSimulator

logging.basicConfig(
    level=logging.DEBUG if settings.APP_ENV == "development" else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

_background_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    global _background_task

    # ── Startup ────────────────────────────────────────────────────────────────
    logger.info("Starting Maritime API (env=%s)", settings.APP_ENV)

    await init_redis()
    logger.info("Redis connection pool initialised")

    # Launch simulator or live AISStream based on settings
    if settings.SIMULATE_TRAFFIC:
        simulator = TrafficSimulator()
        _background_task = asyncio.create_task(simulator.start(), name="traffic-simulator")
        logger.info("Vessel Traffic Simulator started")
    else:
        connector = AISStreamConnector()
        _background_task = asyncio.create_task(connector.start(), name="aisstream-connector")
        logger.info("AISStream connector started")

    yield

    # ── Shutdown ───────────────────────────────────────────────────────────────
    logger.info("Shutting down…")
    if _background_task and not _background_task.done():
        _background_task.cancel()
        try:
            await _background_task
        except asyncio.CancelledError:
            pass

    await close_redis()
    logger.info("Shutdown complete")


app = FastAPI(
    title="Maritime Vessel Tracking Platform",
    description="Real-time AIS vessel tracking, fleet management, and verification API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(api_router)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "env": settings.APP_ENV}


@app.api_route("/", methods=["GET", "HEAD"], tags=["Health"])
async def root():
    return {"status": "ok"}

