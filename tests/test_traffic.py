import pytest

from app.services import traffic_service


@pytest.mark.asyncio
async def test_get_density_builds_grid(redis_mock):
    response = await traffic_service.get_density(redis_mock, 4.0, 3.0, 6.0, 5.0)

    assert response.vessel_count == 1
    assert response.grid[0]["count"] == 1
    assert response.cached is False


@pytest.mark.asyncio
async def test_get_other_vessels_excludes_fleet(redis_mock):
    redis_mock.hashes["vessel:987654321:position"] = {
        "lat": "5.2",
        "lon": "4.2",
        "heading": "90",
        "speed": "8",
    }
    redis_mock.hashes["vessel:987654321:static"] = {"name": "Nearby Vessel"}

    vessels = await traffic_service.get_other_vessels(
        redis_mock, 4.0, 3.0, 6.0, 5.0, fleet_mmsis=["123456789"]
    )

    assert len(vessels) == 1
    assert vessels[0].mmsi == "987654321"
    assert vessels[0].name == "Nearby Vessel"


@pytest.mark.asyncio
async def test_get_active_vessel_count(redis_mock):
    count = await traffic_service.get_active_vessel_count(redis_mock)

    assert count == 2
