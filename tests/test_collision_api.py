import pytest

from app.services.collision_service import haversine_nm


def test_health_endpoint(client):
    response = client.get("/api/v1/collision-avoidance/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "model_loaded" in data

def test_collision_check_head_on(client):
    payload = {
        "own_vessel": {
            "mmsi": "123456789",
            "lat": 5.0,
            "lon": 4.0,
            "heading": 0,
            "speed": 15,
            "length": 100
        },
        "nearby_vessels": [
            {
                "mmsi": "987654321",
                "lat": 5.001,
                "lon": 4.0,
                "heading": 180,
                "speed": 12,
                "length": 80
            }
        ]
    }
    
    response = client.post("/api/v1/collision-avoidance/check", json=payload)
    assert response.status_code == 200
    data = response.json()
    
    assert data["threat_detected"] is True
    assert data["cri"] == 1.0
    assert data["primary_threat_mmsi"] == "987654321"

def test_zone_check(client):
    # Outside any zone
    payload_safe = {
        "mmsi": "123",
        "lat": 10.0,
        "lon": 10.0,
        "vessel_type": 30
    }
    response = client.post("/api/v1/collision-avoidance/zone-check", json=payload_safe)
    assert response.status_code == 200
    assert response.json()["in_restricted_zone"] is False

    # Inside Non-Trawling Zone (near Lagos Entrance 6.3333, 3.3333)
    payload_danger = {
        "mmsi": "123",
        "lat": 6.3333,
        "lon": 3.3333,
        "vessel_type": 30
    }
    response2 = client.post("/api/v1/collision-avoidance/zone-check", json=payload_danger)
    assert response2.status_code == 200
    assert response2.json()["in_restricted_zone"] is True


def test_geofencing_alert_state_progression(client):
    zone_name = "Non-Trawling Zone"
    alert_message = "Restricted Area: Fishing prohibited within 5nm of shore"

    safe_payload = {
        "mmsi": "123",
        "lat": 6.3333 + 0.1,
        "lon": 3.3333,
        "vessel_type": 30,
    }
    safe_response = client.post(
        "/api/v1/collision-avoidance/zone-check", json=safe_payload
    )
    assert safe_response.status_code == 200
    safe_data = safe_response.json()
    assert safe_data["in_restricted_zone"] is False
    assert safe_data["alert_state"] == "Safe"
    assert safe_data["zone_name"] is None
    assert safe_data["alert_message"] is None
    assert safe_data["distance_to_zone_boundary_nm"] > 5.0

    warning_payload = {
        "mmsi": "123",
        "lat": 6.3333 + (5.0 / 60.0),
        "lon": 3.3333,
        "vessel_type": 30,
    }
    warning_response = client.post(
        "/api/v1/collision-avoidance/zone-check", json=warning_payload
    )
    assert warning_response.status_code == 200
    warning_data = warning_response.json()
    assert warning_data["in_restricted_zone"] is True
    assert warning_data["alert_state"] == "Warning"
    assert warning_data["zone_name"] == zone_name
    assert warning_data["alert_message"] == alert_message
    assert warning_data["distance_to_zone_boundary_nm"] == pytest.approx(5.0, abs=0.1)

    breach_payload = {
        "mmsi": "123",
        "lat": 6.3333 + 0.06,
        "lon": 3.3333,
        "vessel_type": 30,
    }
    breach_response = client.post(
        "/api/v1/collision-avoidance/zone-check", json=breach_payload
    )
    assert breach_response.status_code == 200
    breach_data = breach_response.json()
    assert breach_data["in_restricted_zone"] is True
    assert breach_data["alert_state"] == "Breach"
    assert breach_data["zone_name"] == zone_name
    assert breach_data["alert_message"] == alert_message
    assert breach_data["distance_to_zone_boundary_nm"] < 5.0
