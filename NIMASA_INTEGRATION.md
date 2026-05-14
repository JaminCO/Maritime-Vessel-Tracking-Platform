# NIMASA Collision Avoidance Integration Guide

## Overview
The NIMASA Maritime Collision Avoidance system has been integrated into your FastAPI application. It provides:

- **Real-time collision risk detection** using Collision Risk Index (CRI)
- **PPO model steering recommendations** (requires trained model file)
- **Nigerian restricted zone checks**
- **Batch vessel processing**

## New Files Created

### 1. **Services** — Core logic
- [`app/services/collision_service.py`](app/services/collision_service.py)
  - `CollisionAvoidanceService` class (wraps PPO model)
  - `calculate_cri()` — Calculate Collision Risk Index
  - `calculate_bearing()` — Bearing calculation (nautical)
  - `haversine_nm()` — Distance in nautical miles

### 2. **API Endpoints** — REST routes
- [`app/api/v1/endpoints/collision_avoidance.py`](app/api/v1/endpoints/collision_avoidance.py)
  - `GET /api/v1/collision-avoidance/health` — Model status
  - `POST /api/v1/collision-avoidance/check` — Main collision check
  - `POST /api/v1/collision-avoidance/batch-check` — Batch processing
  - `GET /api/v1/collision-avoidance/zones` — List restricted zones
  - `POST /api/v1/collision-avoidance/zone-check` — Zone violation check

### 3. **Schemas** — Request/response models
- Updated [`app/schemas/schemas.py`](app/schemas/schemas.py) with:
  - `VesselStateInput` — Vessel position/motion data
  - `CollisionCheckRequest/Response`
  - `RestrictedZoneCheckRequest/Response`
  - `BatchCollisionCheckRequest/Response`

### 4. **Tests**
- [`tests/test_collision_avoidance.py`](tests/test_collision_avoidance.py)
  - Health check test
  - Collision detection tests
  - Batch processing tests
  - Restricted zone tests
  - Input validation tests

## Dependencies Added

```
stable-baselines3>=1.8.0   # PPO model framework
gymnasium>=0.29.0          # RL environment API
torch>=2.0.0              # Neural network (optional, for model inference)
geopandas>=0.14.0         # Geospatial calculations
shapely>=2.0.0            # Geometry operations
numpy>=1.24.0
pandas>=2.0.0
```

## Setup Instructions

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Add Trained Model (Optional)
Place your trained PPO model at the app root:
```
maritime_backend/
├── maritime_collision_avoidance_ppo.zip
└── app/
```

The service will gracefully degrade if the model isn't available (torch DLL issues are common on Windows).

### 3. Run Tests
```bash
cd maritime_backend
pytest tests/test_collision_avoidance.py -v
```

### 4. Start the API
```bash
uvicorn app.main:app --reload
```

Then visit: `http://localhost:8000/docs` for interactive API docs.

## API Usage Examples

### Check Single Vessel for Collision Risk
```python
import httpx

url = "http://localhost:8000/api/v1/collision-avoidance/check"

payload = {
    "own_vessel": {
        "mmsi": "219000000",
        "lat": 6.4000,
        "lon": 3.5000,
        "heading": 90,
        "speed": 12.5,
        "length": 150.0
    },
    "nearby_vessels": [
        {
            "mmsi": "219000001",
            "lat": 6.4100,
            "lon": 3.5100,
            "heading": 270,
            "speed": 10.0,
            "length": 120.0
        }
    ]
}

response = httpx.post(url, json=payload)
print(response.json())
```

**Response (threat detected):**
```json
{
  "threat_detected": true,
  "threats_count": 1,
  "primary_threat_mmsi": "219000001",
  "primary_cri": 0.65,
  "primary_distance_nm": 0.076,
  "primary_tcpa_min": 15.3,
  "primary_dcpa_nm": 0.042,
  "recommendation_degrees": 25.5,
  "recommendation_direction": "starboard",
  "alert": "⚠️  WARNING — Turn 25.5° starboard | CRI: 0.65 | Distance: 0.08nm | TCPA: 15.3min",
  "cri": 0.65
}
```

### Batch Check Multiple Vessels
```python
url = "http://localhost:8000/api/v1/collision-avoidance/batch-check"

payload = {
    "vessels": [
        {
            "own_vessel": {...},
            "nearby_vessels": [...]
        },
        {
            "own_vessel": {...},
            "nearby_vessels": [...]
        }
    ]
}

response = httpx.post(url, json=payload)
print(response.json())
```

### Check Restricted Zone
```python
url = "http://localhost:8000/api/v1/collision-avoidance/zone-check"

payload = {
    "mmsi": "219000000",
    "lat": 6.4000,
    "lon": 3.5000,
    "vessel_type": 70  # Tanker
}

response = httpx.post(url, json=payload)
print(response.json())
```

**Response (zone violation):**
```json
{
  "in_restricted_zone": true,
  "zone_name": "Oil & Gas Infrastructure",
  "alert_message": "Restricted Area: 500m safety zone around oil infrastructure",
  "distance_to_zone_boundary_nm": 0.0
}
```

## Collision Risk Index (CRI) Explained

CRI ranges from **0.0 (safe)** to **1.0 (imminent collision)**:

| CRI Range | Status | Alert |
|-----------|--------|-------|
| 0.0–0.33  | Safe   | None |
| 0.33–0.5  | Caution | ℹ️ Caution |
| 0.5–0.7   | Warning | ⚠️ Warning |
| 0.7–1.0   | Critical | 🚨 Critical |

**CRI Calculation:**
```
CRI = 1 - (DCPA - 0.5) / 1.5

where:
  DCPA = Distance at Closest Point of Approach
  VCD = Vessel Collision Domain = (Length_A + Length_B) / (2 × 1852) + 0.5 nm
```

## Nigerian Restricted Zones

Two zones are pre-configured:

1. **Non-Trawling Zone** (5nm coastal buffer)
   - Fishing vessels prohibited within 5nm of shore
   - Coastal reference points: Lagos, Escravos, Bonny, etc.

2. **Oil & Gas Infrastructure** (500m safety zone)
   - Tankers and cargo vessels must maintain 500m distance
   - Assets: Bonga, Agbami, Akpo, Erha, Egina FPSOs

## Model Loading Notes

### ✅ If You Have The Trained Model
Place `maritime_collision_avoidance_ppo.zip` in the app root and the service will load it on startup.

### ⚠️ PyTorch DLL Issues (Windows)
If you see:
```
OSError: [WinError 1114] A dynamic link library (DLL) initialization routine failed
```

The service gracefully degrades:
- CRI calculations work ✅
- Zone checks work ✅
- PPO steering recommendations are disabled ❌

To fix on Windows, you may need:
```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
```

## Integration Points

### Traffic Service Integration
The collision service can be called from `traffic_service.py` to enhance traffic reports:

```python
from app.services.collision_service import CollisionAvoidanceService

service = CollisionAvoidanceService()
result = service.process_ais_update(own_vessel, nearby_vessels)

# Add to traffic response
traffic_data["collision_alert"] = result["alert"]
```

### WebSocket Real-Time Updates
Connect collision alerts to your WebSocket manager:

```python
await websocket_manager.broadcast_to_user(
    user_id,
    {
        "type": "collision_alert",
        "threat_detected": result["threat_detected"],
        "recommendation": result["recommendation_direction"],
        "alert": result["alert"]
    }
)
```

## Testing

Run the test suite:
```bash
pytest tests/test_collision_avoidance.py -v
```

Individual test examples:
```bash
# Test health endpoint
pytest tests/test_collision_avoidance.py::test_collision_avoidance_health -v

# Test collision detection
pytest tests/test_collision_avoidance.py::test_collision_check_with_threat -v

# Test zone checks
pytest tests/test_collision_avoidance.py::test_zone_check_safe -v
```

## Troubleshooting

### Model doesn't load
- Check `maritime_collision_avoidance_ppo.zip` exists
- Check file permissions
- Check PyTorch/CUDA compatibility

### CRI values seem wrong
- Verify vessel coordinates are valid lat/lon
- Check speed values are reasonable (0–30 knots)
- Ensure length values are positive

### Batch checks are slow
- Consider splitting into smaller batches
- Optimize nearby_vessels list (fewer is faster)
- Cache zone boundaries if checking same areas repeatedly

## Future Enhancements

1. **Model versioning** — Support multiple PPO model versions
2. **Caching** — Cache CRI calculations for static vessel pairs
3. **Prediction horizon** — Look ahead 5–30 minutes
4. **Risk heatmaps** — Generate geospatial collision risk heatmaps
5. **ML monitoring** — Track model accuracy over time
6. **Custom zones** — Allow users to define custom restricted zones

## References

- **Collision Risk Index**: IMO COLREG standards adapted for autonomous decision-making
- **State Vector**: 30 sectors × 6 parameters = 180-dimensional feature space
- **PPO Model**: Proximal Policy Optimization (stable-baselines3)
- **AIS Data**: Maritime vessel tracking from AISStream

---

**Status**: ✅ Fully integrated and ready to use
**Last Updated**: May 5, 2026
