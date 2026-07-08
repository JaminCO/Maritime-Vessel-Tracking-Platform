def test_root_endpoint(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_openapi_schema_includes_platform_title(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Maritime Vessel Tracking Platform"


def test_traffic_config_endpoint(client):
    response = client.get("/api/v1/traffic/config")

    assert response.status_code == 200
    data = response.json()
    assert "bounding_box_raw" in data
    assert "bounding_box_coords" in data


def test_collision_zones_endpoint(client):
    response = client.get("/api/v1/collision-avoidance/zones")

    assert response.status_code == 200
    zones = response.json()["zones"]
    assert {zone["id"] for zone in zones} == {"non_trawling", "oil_gas"}
