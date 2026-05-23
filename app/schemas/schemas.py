from __future__ import annotations
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field, field_validator
import re


# ── Auth ──────────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="fleet_operator")

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        if v not in ("admin", "fleet_operator", "viewer"):
            raise ValueError("role must be admin, fleet_operator, or viewer")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserResponse(BaseModel):
    id: str
    email: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Vessel ────────────────────────────────────────────────────────────────────

class VesselResponse(BaseModel):
    mmsi: str
    imo: Optional[str] = None
    name: str
    vessel_type: Optional[str] = None
    length_loa: Optional[float] = None
    breadth: Optional[float] = None
    flag_state: Optional[str] = None
    callsign: Optional[str] = None
    verification_status: str
    verified_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class VesselDetailResponse(VesselResponse):
    """Vessel details enriched with live position from Redis."""
    position: Optional["PositionData"] = None


class PositionData(BaseModel):
    lat: Optional[float] = None
    lon: Optional[float] = None
    heading: Optional[int] = None
    speed: Optional[float] = None
    timestamp: Optional[str] = None


class PositionHistoryItem(BaseModel):
    latitude: float
    longitude: float
    heading: Optional[int]
    speed_over_ground: Optional[float]
    navigational_status: Optional[str]
    timestamp: datetime

    model_config = {"from_attributes": True}


# ── Fleet ─────────────────────────────────────────────────────────────────────

class FleetVesselResponse(VesselResponse):
    position: Optional[PositionData] = None
    assigned_at: Optional[datetime] = None


class FleetStatusResponse(BaseModel):
    total: int
    active: int       # reported position in last 10 min
    at_anchor: int
    underway: int
    unknown: int


class AssignVesselRequest(BaseModel):
    user_id: str
    mmsi: str


# ── Verification ──────────────────────────────────────────────────────────────


class VesselCreateRequest(BaseModel):
    mmsi: str = Field(min_length=9, max_length=9)
    imo: Optional[str] = None
    name: str
    vessel_type: str  # required field
    length_loa: Optional[float] = None
    breadth: Optional[float] = None
    flag_state: Optional[str] = None
    callsign: Optional[str] = None
    verification_status: str = Field(default="unverified")
    verified_at: Optional[datetime] = None
    model_config = {"from_attributes": True}

    mmsi: str = Field(min_length=9, max_length=9)
    vessel_name: str = Field(min_length=1, max_length=100)

    @field_validator("mmsi")
    @classmethod
    def validate_mmsi(cls, v: str) -> str:
        if not re.match(r"^\d{9}$", v):
            raise ValueError("MMSI must be exactly 9 digits")
        return v


class VerificationStatusResponse(BaseModel):
    id: str
    mmsi: str
    submitted_name: str
    ais_name: Optional[str]
    status: str
    rejection_reason: Optional[str]
    created_at: datetime
    reviewed_at: Optional[datetime]

    model_config = {"from_attributes": True}


class AdminVerificationResponse(VerificationStatusResponse):
    user_id: str
    ais_imo: Optional[str]
    ais_vessel_type: Optional[str]
    ais_flag: Optional[str]


class RejectRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


# ── Traffic ───────────────────────────────────────────────────────────────────

class BoundsQuery(BaseModel):
    min_lat: float = Field(ge=-90, le=90)
    min_lon: float = Field(ge=-180, le=180)
    max_lat: float = Field(ge=-90, le=90)
    max_lon: float = Field(ge=-180, le=180)


class DensityResponse(BaseModel):
    vessel_count: int
    grid: List[dict]   # [{lat, lon, count}] grid cells
    bounds: dict
    cached: bool


class OtherVesselResponse(BaseModel):
    mmsi: str
    lat: float
    lon: float
    heading: Optional[int]
    speed: Optional[float]
    name: Optional[str]


class TrafficConditionsResponse(BaseModel):
    active_vessel_count: int
    region: str


class ActiveCountResponse(BaseModel):
    count: int
    updated_at: str


# ── Collision Avoidance ───────────────────────────────────────────────────────

class VesselStateInput(BaseModel):
    """Vessel state for collision analysis."""
    mmsi: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    heading: int = Field(ge=0, le=359)
    speed: float = Field(ge=0)
    length: float = Field(default=100.0, ge=10)


class CollisionCheckRequest(BaseModel):
    """Check own vessel against nearby threats."""
    own_vessel: VesselStateInput
    nearby_vessels: List[VesselStateInput] = Field(default_factory=list)


class ThreatInfo(BaseModel):
    """Information about a specific collision threat."""
    mmsi: str
    cri: float
    distance_nm: float
    tcpa_min: float
    dcpa_nm: float
    bearing_degrees: float


class CollisionCheckResponse(BaseModel):
    """Collision avoidance analysis result."""
    threat_detected: bool
    threats_count: int
    cri: float
    recommendation_degrees: Optional[float] = None
    recommendation_direction: Optional[str] = None
    primary_threat_mmsi: Optional[str] = None
    primary_cri: Optional[float] = None
    primary_distance_nm: Optional[float] = None
    primary_tcpa_min: Optional[float] = None
    primary_dcpa_nm: Optional[float] = None
    alert: Optional[str] = None
    error: bool = False


class RestrictedZoneCheckRequest(BaseModel):
    """Check if vessel is in restricted zones."""
    mmsi: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    vessel_type: Optional[int] = None


class RestrictedZoneCheckResponse(BaseModel):
    """Restricted zone check result."""
    in_restricted_zone: bool
    zone_name: Optional[str] = None
    alert_message: Optional[str] = None
    distance_to_zone_boundary_nm: Optional[float] = None


class BatchCollisionCheckRequest(BaseModel):
    """Check multiple vessels for collisions."""
    vessels: List[CollisionCheckRequest]


class BatchCollisionCheckResponse(BaseModel):
    """Batch collision check results."""
    results: List[dict]
    processing_time_ms: float
