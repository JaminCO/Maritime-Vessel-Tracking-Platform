from unittest.mock import patch, AsyncMock
from app.schemas.schemas import VesselResponse

def test_get_vessel_position(client):
    # This hits the mocked get_redis dependency
    response = client.get("/api/v1/vessels/123456789/position")
    assert response.status_code == 200
    data = response.json()
    assert data["lat"] == 5.0
    assert data["lon"] == 4.0

@patch("app.services.vessel_service.get_vessel_by_mmsi", new_callable=AsyncMock)
def test_get_vessel(mock_get_vessel, client):
    # Mock the DB result for the vessel
    mock_get_vessel.return_value = VesselResponse(
        mmsi="123456789",
        name="Test Vessel",
        verification_status="verified"
    )
    
    response = client.get("/api/v1/vessels/123456789")
    assert response.status_code == 200
    data = response.json()
    assert data["mmsi"] == "123456789"
    assert data["name"] == "Test Vessel"
    # Redis mock gives position
    assert data["position"]["lat"] == 5.0
