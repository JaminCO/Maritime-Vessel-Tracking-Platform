"""Tests for traffic density service."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.traffic_service import get_density, get_active_vessel_count, _in_bounds


def test_in_bounds_true():
    assert _in_bounds(5.0, 8.0, 4.0, 7.0, 10.0, 15.0) is True


def test_in_bounds_false_lat():
    assert _in_bounds(3.0, 8.0, 4.0, 7.0, 10.0, 15.0) is False


def test_in_bounds_false_lon():
    assert _in_bounds(5.0, 6.0, 4.0, 7.0, 10.0, 15.0) is False


@pytest.mark.asyncio
async def test_get_density_cache_miss():
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=None)  # cache miss
    mock_redis.smembers = AsyncMock(return_value={"123456789", "987654321"})
    mock_redis.hgetall = AsyncMock(side_effect=[
        {"lat": "5.5", "lon": "8.5", "speed": "3.2"},
        {"lat": "6.0", "lon": "9.0", "speed": "0.0"},
    ])
    mock_redis.setex = AsyncMock()

    result = await get_density(mock_redis, 4.0, 7.0, 10.0, 15.0)

    assert result.vessel_count == 2
    assert result.cached is False
    assert isinstance(result.grid, list)


@pytest.mark.asyncio
async def test_get_density_cache_hit():
    import json
    cached_data = {
        "vessel_count": 5,
        "grid": [{"lat": 5.0, "lon": 8.0, "count": 5}],
        "bounds": {"min_lat": 4.0, "min_lon": 7.0, "max_lat": 10.0, "max_lon": 15.0},
        "cached": False,
    }
    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=json.dumps(cached_data))

    result = await get_density(mock_redis, 4.0, 7.0, 10.0, 15.0)

    assert result.vessel_count == 5
    assert result.cached is True


@pytest.mark.asyncio
async def test_get_active_vessel_count():
    mock_redis = AsyncMock()
    mock_redis.scard = AsyncMock(return_value=42)
    count = await get_active_vessel_count(mock_redis)
    assert count == 42
