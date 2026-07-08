import pytest

from app.services.collision_service import CollisionAvoidanceService, calculate_cri


def test_health_endpoint_reports_model_status(client):
    response = client.get("/api/v1/collision-avoidance/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "model_loaded" in data


def test_collision_check_head_on(client):
    response = client.post(
        "/api/v1/collision-avoidance/check",
        json={
            "own_vessel": {
                "mmsi": "123456789",
                "lat": 5.0,
                "lon": 4.0,
                "heading": 0,
                "speed": 15,
                "length": 100,
            },
            "nearby_vessels": [
                {
                    "mmsi": "987654321",
                    "lat": 5.001,
                    "lon": 4.0,
                    "heading": 180,
                    "speed": 12,
                    "length": 80,
                }
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["threat_detected"] is True
    assert data["primary_threat_mmsi"] == "987654321"


def test_geofencing_alert_state_progression(client):
    safe_response = client.post(
        "/api/v1/collision-avoidance/zone-check",
        json={"mmsi": "123", "lat": 6.4333, "lon": 3.3333, "vessel_type": 30},
    )
    warning_response = client.post(
        "/api/v1/collision-avoidance/zone-check",
        json={
            "mmsi": "123",
            "lat": 6.3333 + (5.0 / 60.0),
            "lon": 3.3333,
            "vessel_type": 30,
        },
    )
    breach_response = client.post(
        "/api/v1/collision-avoidance/zone-check",
        json={"mmsi": "123", "lat": 6.3933, "lon": 3.3333, "vessel_type": 30},
    )

    assert safe_response.json()["alert_state"] == "Safe"
    assert warning_response.json()["alert_state"] == "Warning"
    assert warning_response.json()["distance_to_zone_boundary_nm"] == pytest.approx(
        5.0, abs=0.1
    )
    assert breach_response.json()["alert_state"] == "Breach"


def test_collision_service_falls_back_when_model_unavailable():
    service = CollisionAvoidanceService(model_path="invalid_path")
    service.model = None
    own_vessel = {
        "mmsi": "1",
        "lat": 5.0,
        "lon": 4.0,
        "heading": 0,
        "speed": 15,
        "length": 100,
    }
    nearby_vessel = {
        "mmsi": "2",
        "lat": 5.001,
        "lon": 4.0,
        "heading": 180,
        "speed": 12,
        "length": 80,
    }

    result = service.process_ais_update(
        own_vessel=own_vessel,
        all_nearby_vessels=[nearby_vessel],
    )
    cri_result = calculate_cri(own_vessel, nearby_vessel)

    assert result["threat_detected"] is True
    assert result["error"] is True
    assert result["primary_threat_mmsi"] == "2"
    assert cri_result["cri"] == 1.0
