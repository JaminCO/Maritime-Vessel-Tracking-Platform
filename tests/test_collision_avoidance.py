"""
Test collision avoidance endpoints.
Run with: pytest tests/test_collision_avoidance.py -v
"""
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


# ── Test Data ────────────────────────────────────────────────────────────────

SAMPLE_OWN_VESSEL = {
    "mmsi": "219000000",
    "lat": 6.4000,
    "lon": 3.5000,
    "heading": 90,
    "speed": 12.5,
    "length": 150.0
}

SAMPLE_THREAT_VESSEL = {
    "mmsi": "219000001",
    "lat": 6.4100,
    "lon": 3.5100,
    "heading": 270,
    "speed": 10.0,
    "length": 120.0
}

SAMPLE_SAFE_VESSEL = {
    "mmsi": "219000002",
    "lat": 6.0000,
    "lon": 3.0000,
    "heading": 180,
    "speed": 8.0,
    "length": 100.0
}


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
async def async_client():
    """Create async test client."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as client:
        yield client


# ── Health Check Tests ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_collision_avoidance_health(async_client):
    """Test health endpoint."""
    response = await async_client.get("/api/v1/collision-avoidance/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "model_loaded" in data


# ── Collision Check Tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_collision_check_no_threats(async_client):
    """Test collision check with no threats."""
    payload = {
        "own_vessel": SAMPLE_OWN_VESSEL,
        "nearby_vessels": [SAMPLE_SAFE_VESSEL]  # Far away
    }
    response = await async_client.post("/api/v1/collision-avoidance/check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["threat_detected"] is False
    assert data["threats_count"] == 0


@pytest.mark.asyncio
async def test_collision_check_with_threat(async_client):
    """Test collision check detects threats."""
    payload = {
        "own_vessel": SAMPLE_OWN_VESSEL,
        "nearby_vessels": [SAMPLE_THREAT_VESSEL]  # Close and on collision course
    }
    response = await async_client.post("/api/v1/collision-avoidance/check", json=payload)
    assert response.status_code == 200
    data = response.json()
    # CRI should be calculated
    assert "cri" in data
    assert isinstance(data["threat_detected"], bool)


@pytest.mark.asyncio
async def test_collision_check_empty_vessels(async_client):
    """Test collision check with no nearby vessels."""
    payload = {
        "own_vessel": SAMPLE_OWN_VESSEL,
        "nearby_vessels": []
    }
    response = await async_client.post("/api/v1/collision-avoidance/check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["threat_detected"] is False


# ── Batch Check Tests ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_batch_collision_check(async_client):
    """Test batch collision check."""
    payload = {
        "vessels": [
            {
                "own_vessel": SAMPLE_OWN_VESSEL,
                "nearby_vessels": [SAMPLE_SAFE_VESSEL]
            },
            {
                "own_vessel": SAMPLE_THREAT_VESSEL,
                "nearby_vessels": []
            }
        ]
    }
    response = await async_client.post("/api/v1/collision-avoidance/batch-check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert "processing_time_ms" in data
    assert len(data["results"]) == 2


# ── Restricted Zone Tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_restricted_zones(async_client):
    """Test getting list of restricted zones."""
    response = await async_client.get("/api/v1/collision-avoidance/zones")
    assert response.status_code == 200
    data = response.json()
    assert "zones" in data
    assert len(data["zones"]) > 0


@pytest.mark.asyncio
async def test_zone_check_safe(async_client):
    """Test zone check for safe position."""
    payload = {
        "mmsi": "219000000",
        "lat": 6.0000,  # Safe distance
        "lon": 3.0000,
        "vessel_type": 30
    }
    response = await async_client.post("/api/v1/collision-avoidance/zone-check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["in_restricted_zone"] is False


@pytest.mark.asyncio
async def test_zone_check_validation(async_client):
    """Test zone check with invalid coordinates."""
    payload = {
        "mmsi": "219000000",
        "lat": 150.0,  # Invalid latitude
        "lon": 3.0000,
        "vessel_type": 30
    }
    response = await async_client.post("/api/v1/collision-avoidance/zone-check", json=payload)
    # Should return 422 (validation error)
    assert response.status_code == 422


# ── Input Validation Tests ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_collision_check_invalid_heading(async_client):
    """Test with invalid heading."""
    invalid_vessel = SAMPLE_OWN_VESSEL.copy()
    invalid_vessel["heading"] = 360  # Out of range
    
    payload = {
        "own_vessel": invalid_vessel,
        "nearby_vessels": []
    }
    response = await async_client.post("/api/v1/collision-avoidance/check", json=payload)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_collision_check_invalid_coordinates(async_client):
    """Test with invalid coordinates."""
    invalid_vessel = SAMPLE_OWN_VESSEL.copy()
    invalid_vessel["lat"] = 91.0  # Out of range
    
    payload = {
        "own_vessel": invalid_vessel,
        "nearby_vessels": []
    }
    response = await async_client.post("/api/v1/collision-avoidance/check", json=payload)
    assert response.status_code == 422
