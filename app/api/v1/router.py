from fastapi import APIRouter
from app.api.v1.endpoints import auth, vessels, fleet, verification, traffic, websocket, collision_avoidance, collision_avoidance_test

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(vessels.router)
api_router.include_router(fleet.router)
api_router.include_router(verification.router)
api_router.include_router(traffic.router)
api_router.include_router(websocket.router)
api_router.include_router(collision_avoidance.router)
api_router.include_router(collision_avoidance_test.router)