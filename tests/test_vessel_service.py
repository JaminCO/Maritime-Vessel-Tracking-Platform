"""Tests for vessel service — Redis position retrieval."""
import pytest
from unittest.mock import AsyncMock

from app.services.vessel_service import get_position_from_redis
from app.schemas.schemas import PositionData


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_get_position_from_redis_returns_data():
    mock_redis = AsyncMock()
    mock_redis.hgetall = AsyncMock(return_value={
        "lat": "4.123456",
        "lon": "7.654321",
        "heading": "180",
        "speed": "12.5",
        "timestamp": "2024-01-01T12:00:00Z",
    })
    result = await get_position_from_redis(mock_redis, "123456789")
    assert result is not None
    assert result.lat == pytest.approx(4.123456)
    assert result.lon == pytest.approx(7.654321)
    assert result.heading == 180
    assert result.speed == pytest.approx(12.5)


@pytest.mark.anyio
async def test_get_position_from_redis_returns_none_when_empty():
    mock_redis = AsyncMock()
    mock_redis.hgetall = AsyncMock(return_value={})
    result = await get_position_from_redis(mock_redis, "123456789")
    assert result is None


@pytest.mark.anyio
async def test_get_position_from_redis_handles_missing_fields():
    mock_redis = AsyncMock()
    mock_redis.hgetall = AsyncMock(return_value={"lat": "5.0", "lon": "8.0"})
    result = await get_position_from_redis(mock_redis, "123456789")
    assert result is not None
    assert result.lat == 5.0
    assert result.heading is None
    assert result.speed is None
