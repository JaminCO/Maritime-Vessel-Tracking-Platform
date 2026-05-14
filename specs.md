# Maritime Backend API Specs

## Table of Contents
1. [Collision Avoidance](#collision-avoidance)
2. [Zone Check](#zone-check)
3. [Verification (Onboarding)](#verification-onboarding)
4. [Traffic (Public Map)](#traffic-public-map)

---

## Collision Avoidance

### `POST /api/v1/collision-avoidance/check`

Main endpoint for real-time collision risk detection.

#### Request Body Schema
```json
{
  "own_vessel": {
    "mmsi": "string (9 digits)",
    "lat": "number (-90 to 90)",
    "lon": "number (-180 to 180)",
    "heading": "integer (0-359, degrees)",
    "speed": "number (>=0, knots)",
    "length": "number (>=10, meters, default: 100)"
  },
  "nearby_vessels": [
    {
      "mmsi": "string (9 digits)",
      "lat": "number (-90 to 90)",
      "lon": "number (-180 to 180)",
      "heading": "integer (0-359, degrees)",
      "speed": "number (>=0, knots)",
      "length": "number (>=10, meters, default: 100)"
    }
  ]
}
```

#### Sample Request
```json
{
  "own_vessel": {
    "mmsi": "123456789",
    "lat": 4.5,
    "lon": 6.2,
    "heading": 90,
    "speed": 12.5,
    "length": 150.0
  },
  "nearby_vessels": [
    {
      "mmsi": "987654321",
      "lat": 4.52,
      "lon": 6.18,
      "heading": 270,
      "speed": 8.0,
      "length": 120.0
    }
  ]
}
```

#### Response Schema
```json
{
  "threat_detected": "boolean",
  "threats_count": "integer",
  "cri": "number (0.0-1.0)",
  "recommendation_degrees": "number | null (-180 to 180)",
  "recommendation_direction": "string | null (starboard|port|steady)",
  "primary_threat_mmsi": "string | null",
  "primary_cri": "number | null (0.0-1.0)",
  "primary_distance_nm": "number | null (nautical miles)",
  "primary_tcpa_min": "number | null (minutes)",
  "primary_dcpa_nm": "number | null (nautical miles)",
  "alert": "string | null (human-readable alert)",
  "error": "boolean"
}
```

#### Sample Response (Threat Detected)
```json
{
  "threat_detected": true,
  "threats_count": 1,
  "cri": 0.85,
  "recommendation_degrees": 15.0,
  "recommendation_direction": "starboard",
  "primary_threat_mmsi": "987654321",
  "primary_cri": 0.85,
  "primary_distance_nm": 2.3,
  "primary_tcpa_min": 8.5,
  "primary_dcpa_nm": 0.12,
  "alert": "🚨 CRITICAL — Turn 15.0° starboard | CRI: 0.85 | Distance: 2.30nm | TCPA: 8.5min",
  "error": false
}
```

#### Sample Response (No Threat)
```json
{
  "threat_detected": false,
  "threats_count": 0,
  "cri": 0.0,
  "recommendation_degrees": null,
  "recommendation_direction": "steady",
  "primary_threat_mmsi": null,
  "primary_cri": null,
  "primary_distance_nm": null,
  "primary_tcpa_min": null,
  "primary_dcpa_nm": null,
  "alert": null,
  "error": false
}
```

#### Field Definitions
- **CRI**: Collision Risk Index (0.0 = safe, 1.0 = imminent collision)
- **TCPA**: Time to Closest Point of Approach (minutes)
- **DCPA**: Distance at Closest Point of Approach (nautical miles)
- **recommendation_degrees**: Heading change (negative = port, positive = starboard)

---

## Zone Check

### `POST /api/v1/collision-avoidance/zone-check`

Check if vessel is in Nigerian restricted maritime zones.

#### Request Body Schema
```json
{
  "mmsi": "string (9 digits)",
  "lat": "number (-90 to 90)",
  "lon": "number (-180 to 180)",
  "vessel_type": "integer | null (AIS vessel type code 0-99)"
}
```

#### Sample Request
```json
{
  "mmsi": "123456789",
  "lat": 4.5,
  "lon": 6.2,
  "vessel_type": 70
}
```

#### Response Schema
```json
{
  "in_restricted_zone": "boolean",
  "zone_name": "string | null",
  "alert_message": "string | null",
  "distance_to_zone_boundary_nm": "number | null (nautical miles)"
}
```

#### Sample Response (In Restricted Zone)
```json
{
  "in_restricted_zone": true,
  "zone_name": "Oil & Gas Infrastructure",
  "alert_message": "Restricted Area: 500m safety zone around oil infrastructure",
  "distance_to_zone_boundary_nm": 0.0
}
```

#### Sample Response (Safe)
```json
{
  "in_restricted_zone": false,
  "zone_name": null,
  "alert_message": null,
  "distance_to_zone_boundary_nm": null
}
```

#### Implemented Zones
- **Non-Trawling Zone**: 5nm coastal buffer (Nigerian waters)
- **Oil & Gas Infrastructure**: 500m safety zones around FPSO locations

---

## Verification (Onboarding)

### `POST /api/v1/verification/submit`

Submit vessel for verification with optional documents. **Automatically approves** the vessel and creates fleet assignment (no admin review needed).

#### Request
- **Content-Type**: `multipart/form-data`
- **Authentication**: Required (JWT token)

#### Request Fields
```
mmsi: "string" (required, 9 digits)
vessel_name: "string" (required, 1-100 chars)
ship_radio_license: "file" (optional, PDF/JPG/PNG, max 5MB)
gmdss_certificate: "file" (optional, PDF/JPG/PNG, max 5MB)
ship_registry_certificate: "file" (optional, PDF/JPG/PNG, max 5MB)
```

#### Sample Request (cURL)
```bash
curl -X POST http://localhost:8000/api/v1/verification/submit \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -F "mmsi=123456789" \
  -F "vessel_name=MV Example Vessel" \
  -F "ship_radio_license=@radio_license.pdf" \
  -F "gmdss_certificate=@gmdss_cert.jpg" \
  -F "ship_registry_certificate=@registry_cert.png"
```

#### Response Schema
```json
{
  "id": "string (UUID)",
  "mmsi": "string",
  "submitted_name": "string",
  "ais_name": "string | null",
  "status": "string (approved|pending|rejected)",
  "rejection_reason": "string | null",
  "created_at": "string (ISO 8601)",
  "reviewed_at": "string | null (ISO 8601)"
}
```

#### Sample Response (Auto-Approved)
```json
{
  "id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "mmsi": "123456789",
  "submitted_name": "MV Example Vessel",
  "ais_name": "MV Example Vessel",
  "status": "approved",
  "rejection_reason": null,
  "created_at": "2026-05-11T10:30:45.123Z",
  "reviewed_at": "2026-05-11T10:30:45.456Z"
}
```

#### Status Codes
- `201`: Vessel auto-approved successfully
- `409`: Vessel already verified OR user has pending/approved application for this MMSI
- `422`: Invalid MMSI format OR invalid file type OR file too large

---

### `GET /api/v1/verification/status/{application_id}`

Get verification application status for current user.

#### Request
- **URL Parameter**: `application_id` (UUID)
- **Authentication**: Required (JWT token)

#### Response Schema
Same as `/verification/submit` response

#### Status Codes
- `200`: Success
- `404`: Application not found or not owned by current user

---

## Traffic (Public Map)

### `GET /api/v1/traffic/active-count`

Get count of active vessels in system. **Public endpoint** (no authentication required).

#### Query Parameters
None

#### Response Schema
```json
{
  "count": "integer",
  "updated_at": "string (ISO 8601)"
}
```

#### Sample Response
```json
{
  "count": 127,
  "updated_at": "2026-05-11T10:35:22.456Z"
}
```

#### Status Codes
- `200`: Success

---

### `GET /api/v1/traffic/density`

Get vessel density heatmap for geographic region. **Public endpoint** (no authentication required).

#### Query Parameters
```
min_lat: number (required, -90 to 90)
min_lon: number (required, -180 to 180)
max_lat: number (required, -90 to 90)
max_lon: number (required, -180 to 180)
```

#### Sample Request
```
GET /api/v1/traffic/density?min_lat=3.0&min_lon=5.0&max_lat=6.0&max_lon=8.0
```

#### Response Schema
```json
{
  "vessel_count": "integer",
  "grid": [
    {
      "lat": "number",
      "lon": "number",
      "count": "integer"
    }
  ],
  "bounds": {
    "min_lat": "number",
    "min_lon": "number",
    "max_lat": "number",
    "max_lon": "number"
  },
  "cached": "boolean"
}
```

#### Sample Response
```json
{
  "vessel_count": 45,
  "grid": [
    {
      "lat": 4.5,
      "lon": 6.5,
      "count": 12
    },
    {
      "lat": 5.0,
      "lon": 6.0,
      "count": 8
    }
  ],
  "bounds": {
    "min_lat": 3.0,
    "min_lon": 5.0,
    "max_lat": 6.0,
    "max_lon": 8.0
  },
  "cached": true
}
```

#### Status Codes
- `200`: Success

---

### `GET /api/v1/traffic/other-vessels`

Get all vessels in geographic region. **Public endpoint** (no authentication required). Returns all vessels for unregistered visitors.

#### Query Parameters
```
min_lat: number (required, -90 to 90)
min_lon: number (required, -180 to 180)
max_lat: number (required, -90 to 90)
max_lon: number (required, -180 to 180)
```

#### Sample Request
```
GET /api/v1/traffic/other-vessels?min_lat=3.0&min_lon=5.0&max_lat=6.0&max_lon=8.0
```

#### Response Schema
```json
[
  {
    "mmsi": "string (9 digits)",
    "lat": "number",
    "lon": "number",
    "heading": "integer | null (0-359)",
    "speed": "number | null (knots)",
    "name": "string | null"
  }
]
```

#### Sample Response
```json
[
  {
    "mmsi": "123456789",
    "lat": 4.5,
    "lon": 6.2,
    "heading": 90,
    "speed": 12.5,
    "name": "MV Example Vessel"
  },
  {
    "mmsi": "987654321",
    "lat": 5.1,
    "lon": 6.8,
    "heading": 270,
    "speed": 8.0,
    "name": "MV Another Ship"
  }
]
```

#### Status Codes
- `200`: Success

---

## General Notes

### Authentication
- **Public endpoints** (no JWT required):
  - `GET /api/v1/traffic/active-count`
  - `GET /api/v1/traffic/density`
  - `GET /api/v1/traffic/other-vessels`

- **Protected endpoints** (JWT required):
  - `POST /api/v1/verification/submit`
  - `GET /api/v1/verification/status/{application_id}`
  - `POST /api/v1/collision-avoidance/check`
  - `POST /api/v1/collision-avoidance/zone-check`

### Coordinate System
- All coordinates use **WGS84 decimal degrees**
- Latitude range: -90 to 90
- Longitude range: -180 to 180

### Distance Units
- **Nautical Miles (nm)** for all collision avoidance calculations
- **Meters** for vessel dimensions (length, breadth)

### AIS Vessel Types
- 0-99: Standard AIS vessel type codes
- Ref: IMO AIS message 5 standard

### Response Times
- Collision check: ~50-200ms (depends on nearby vessel count)
- Zone check: ~5-20ms
- Traffic endpoints: <100ms (with Redis caching)</content>
<parameter name="filePath">c:\Users\Dell\Documents\maritime_backend\specs.md