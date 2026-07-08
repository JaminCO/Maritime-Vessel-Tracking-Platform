from datetime import datetime

import pytest

from app.schemas.schemas import VesselCreateRequest
from app.services import vessel_service


class FakeDb:
    def __init__(self):
        self.added = None
        self.committed = False
        self.refreshed = None

    def add(self, value):
        self.added = value

    async def commit(self):
        self.committed = True

    async def refresh(self, value):
        self.refreshed = value


@pytest.mark.asyncio
async def test_get_position_from_redis(redis_mock):
    position = await vessel_service.get_position_from_redis(redis_mock, "123456789")

    assert position.lat == 5.0
    assert position.lon == 4.0
    assert position.speed == 15.0


@pytest.mark.asyncio
async def test_get_position_from_redis_returns_none_for_missing(redis_mock):
    position = await vessel_service.get_position_from_redis(redis_mock, "000000000")

    assert position is None


@pytest.mark.asyncio
async def test_create_vessel_persists_payload():
    db = FakeDb()
    payload = VesselCreateRequest(
        mmsi="123456789",
        imo="IMO1234",
        name="Created Vessel",
        vessel_type="Cargo",
        verification_status="verified",
        verified_at=datetime(2026, 1, 1),
    )

    response = await vessel_service.create_vessel(db, payload)

    assert db.committed is True
    assert db.added.mmsi == "123456789"
    assert response.name == "Created Vessel"
