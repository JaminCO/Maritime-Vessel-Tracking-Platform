import pytest
from app.services.collision_service import calculate_cri, CollisionAvoidanceService

def test_calculate_cri_head_on():
    vessel_a = {"mmsi": "1", "lat": 5.0, "lon": 4.0, "heading": 0, "speed": 15, "length": 100}
    vessel_b = {"mmsi": "2", "lat": 5.001, "lon": 4.0, "heading": 180, "speed": 12, "length": 80}
    
    res = calculate_cri(vessel_a, vessel_b)
    
    assert res["cri"] == 1.0
    assert res["phase"] == 1
    assert "tcpa" in res
    assert "dcpa" in res

def test_calculate_cri_safe():
    vessel_a = {"mmsi": "1", "lat": 5.0, "lon": 4.0, "heading": 0, "speed": 15, "length": 100}
    vessel_b = {"mmsi": "2", "lat": 6.0, "lon": 4.0, "heading": 0, "speed": 15, "length": 80}
    
    res = calculate_cri(vessel_a, vessel_b)
    
    assert res["cri"] == 0.0
    assert res["phase"] == 0

def test_process_ais_update_without_model():
    service = CollisionAvoidanceService(model_path="invalid_path")
    service.model = None  # Force model to None
    
    own_vessel = {"mmsi": "1", "lat": 5.0, "lon": 4.0, "heading": 0, "speed": 15, "length": 100}
    nearby = [{"mmsi": "2", "lat": 5.001, "lon": 4.0, "heading": 180, "speed": 12, "length": 80}]
    
    res = service.process_ais_update(own_vessel, nearby)
    
    assert res["threat_detected"] is True
    assert res["cri"] == 1.0
    assert res["error"] is True  # Because model is not loaded
    assert "Model unavailable" in res["alert"]
