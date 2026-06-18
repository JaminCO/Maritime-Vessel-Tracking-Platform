"""
collision_service.py — NIMASA Maritime Collision Avoidance Service
====================================================================
Wraps the trained PPO model for real-time collision threat detection.
Uses lazy imports to handle torch DLL issues on Windows.
"""

import numpy as np
import math
import logging
import warnings
import sys
import os

logger = logging.getLogger(__name__)

# Suppress torch warnings
os.environ['PYTHONWARNINGS'] = 'ignore'


# Note: PPO is NOT imported at module level to avoid torch DLL crashes
# It will be imported lazily when CollisionAvoidanceService is initialized


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points in nautical miles."""
    R = 3440.065
    rl1, rl2 = math.radians(lat1), math.radians(lat2)
    dlat = rl2 - rl1
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(rl1) * math.cos(rl2) * math.sin(dlon / 2) ** 2
    return R * 2 * math.asin(math.sqrt(max(0.0, a)))


def calculate_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate bearing from point 1 to point 2 (0-360°)."""
    rl1, rl2 = math.radians(lat1), math.radians(lat2)
    dlon = math.radians(lon2 - lon1)
    x = math.sin(dlon) * math.cos(rl2)
    y = math.cos(rl1) * math.sin(rl2) - math.sin(rl1) * math.cos(rl2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def calculate_cri(vessel_a: dict, vessel_b: dict) -> dict:
    """
    Calculate Collision Risk Index (CRI) between two vessels.
    
    Returns dict with:
        - cri: 0.0 (safe) to 1.0 (imminent collision)
        - tcpa: Time to Closest Point of Approach (minutes)
        - dcpa: Distance at Closest Point of Approach (nm)
        - distance: Current distance (nm)
        - bearing: Bearing to target vessel (°)
        - phase: 0 (safe) or 1 (threat)
    """
    try:
        la, loa = float(vessel_a["lat"]), float(vessel_a["lon"])
        lb, lob = float(vessel_b["lat"]), float(vessel_b["lon"])
        sa, ha = float(vessel_a["speed"]), float(vessel_a["heading"])
        sb, hb = float(vessel_b["speed"]), float(vessel_b["heading"])

        dist = haversine_nm(la, loa, lb, lob)
        brg = calculate_bearing(la, loa, lb, lob)

        # Velocity components (nm/hr)
        vxa = sa * math.sin(math.radians(ha))
        vya = sa * math.cos(math.radians(ha))
        vxb = sb * math.sin(math.radians(hb))
        vyb = sb * math.cos(math.radians(hb))
        dvx = vxb - vxa
        dvy = vyb - vya

        # Distance vector (nm)
        dx = dist * math.sin(math.radians(brg))
        dy = dist * math.cos(math.radians(brg))

        den = dvx ** 2 + dvy ** 2

        if den < 1e-6:
            tcpa_hr = 999.0
            dcpa = dist
        else:
            tcpa_hr = -(dx * dvx + dy * dvy) / den
            if tcpa_hr <= 0:
                tcpa_hr = 0.0
                dcpa = dist
            else:
                dcpa = math.sqrt((dx + dvx * tcpa_hr) ** 2 + (dy + dvy * tcpa_hr) ** 2)

        tcpa_min = tcpa_hr * 60.0

        # Vessel Collision Domain (nm)
        len_a = float(vessel_a.get("length", 100))
        len_b = float(vessel_b.get("length", 100))
        vcd = (len_a + len_b) / (2.0 * 1852.0) + 0.5

        # CRI from DCPA/VCD ratio
        ratio = dcpa / vcd if vcd > 0 else 2.0
        if ratio > 2.0:
            cri = 0.0
        elif ratio < 0.5:
            cri = 1.0
        else:
            cri = 1.0 - (ratio - 0.5) / 1.5

        # Boost if imminent
        if 0 < tcpa_min <= 10:
            cri = min(1.0, cri * 1.2)

        return {
            "cri": round(cri, 4),
            "tcpa": round(tcpa_min, 2),
            "dcpa": round(dcpa, 4),
            "distance": round(dist, 4),
            "bearing": round(brg, 2),
            "phase": 1 if cri >= 0.33 else 0,
        }

    except Exception as e:
        logger.error(f"[calculate_cri ERROR] {e}", exc_info=True)
        return {
            "cri": 0.0,
            "tcpa": 999.0,
            "dcpa": 999.0,
            "distance": 999.0,
            "bearing": 0.0,
            "phase": 0,
        }


class CollisionAvoidanceService:
    """Core service that wraps the trained PPO model."""

    def __init__(self, model_path: str = "./maritime_collision_avoidance_ppo"):
        """Initialize with PPO model (lazy import to avoid torch DLL issues)."""
        self.model = None
        self.threshold = 0.33  # CRI >= 0.33 → threat
        
        try:
            # First check if torch can be imported (catches DLL issues early)
            import torch
            logger.debug("Torch imported successfully")
        except (ImportError, OSError) as e:
            logger.debug(f"Torch unavailable: {type(e).__name__}: {e}")
            return
            
        try:
            # Check if model file exists before trying to load
            import os
            if not os.path.exists(f"{model_path}.zip") and not os.path.exists(model_path):
                logger.debug(f"Model file not found: {model_path}")
                return
            
            # Lazy import PPO only when service is initialized AND model exists
            from stable_baselines3 import PPO
            self.model = PPO.load(model_path)
            logger.info(f"✅ PPO model loaded: {model_path}")
        except (ImportError, OSError, Exception) as e:
            # Gracefully handle stable_baselines3 or model loading issues
            logger.debug(f"PPO model unavailable: {type(e).__name__}: {e}")
            self.model = None

    def process_ais_update(self, own_vessel: dict, all_nearby_vessels: list) -> dict:
        """
        Main entry point for collision avoidance analysis.

        Args:
            own_vessel: dict with lat, lon, speed, heading, length, mmsi
            all_nearby_vessels: list of dicts with same structure

        Returns:
            dict with threat info and PPO steering recommendation
        """
        # Step 1: Calculate CRI for every nearby vessel
        threats = []
        for v in all_nearby_vessels:
            r = calculate_cri(own_vessel, v)
            if r["cri"] >= self.threshold:
                threats.append({**v, **r})

        # Step 2: No threats → return safe
        if not threats:
            return {
                "threat_detected": False,
                "threats_count": 0,
                "cri": 0.0,
                "recommendation_degrees": None,
                "recommendation_direction": "steady",
                "alert": None,
                "error": not bool(self.model),
            }

        # Step 3: Sort by CRI, take most dangerous
        threats.sort(key=lambda x: x["cri"], reverse=True)
        primary = threats[0]

        urgency = (
            "🚨 CRITICAL"
            if primary["cri"] >= 0.7
            else "⚠️  WARNING"
            if primary["cri"] >= 0.5
            else "ℹ️  CAUTION"
        )

        if not self.model:
            return {
                "threat_detected": True,
                "threats_count": len(threats),
                "cri": round(primary["cri"], 3),
                "primary_threat_mmsi": primary.get("mmsi", "unknown"),
                "primary_cri": round(primary["cri"], 3),
                "primary_distance_nm": round(primary["distance"], 2),
                "primary_tcpa_min": round(primary["tcpa"], 1),
                "primary_dcpa_nm": round(primary["dcpa"], 3),
                "recommendation_degrees": None,
                "recommendation_direction": "steady",
                "alert": (
                    f"{urgency} — Model unavailable for recommendation | "
                    f"CRI: {primary['cri']:.2f} | "
                    f"Distance: {primary['distance']:.2f}nm | "
                    f"TCPA: {primary['tcpa']:.1f}min"
                ),
                "error": True,
            }

        # Step 4: Build 180-dim state vector
        state = self._build_state(own_vessel, threats)

        # Step 5: Get PPO steering recommendation
        try:
            action, _ = self.model.predict(state, deterministic=True)
            angle = round(float(action[0]) * 180.0, 1)
        except Exception as e:
            logger.error(f"PPO prediction failed: {e}")
            angle = 0.0

        direction = "starboard" if angle > 2 else "port" if angle < -2 else "steady"

        return {
            "threat_detected": True,
            "threats_count": len(threats),
            "cri": round(primary["cri"], 3),
            "primary_threat_mmsi": primary.get("mmsi", "unknown"),
            "primary_cri": round(primary["cri"], 3),
            "primary_distance_nm": round(primary["distance"], 2),
            "primary_tcpa_min": round(primary["tcpa"], 1),
            "primary_dcpa_nm": round(primary["dcpa"], 3),
            "recommendation_degrees": angle,
            "recommendation_direction": direction,
            "alert": (
                f"{urgency} — Turn {abs(angle):.1f}° {direction} | "
                f"CRI: {primary['cri']:.2f} | "
                f"Distance: {primary['distance']:.2f}nm | "
                f"TCPA: {primary['tcpa']:.1f}min"
            ),
            "error": False,
        }

    def _build_state(self, own_vessel: dict, threats: list) -> np.ndarray:
        """
        Build 180-dimensional state vector for PPO model.
        30 sectors × 6 parameters = 180 values, normalized 0-1.
        """
        state = []

        for sector in range(30):
            s_start = sector * 12
            s_end = s_start + 12

            # Find closest threat in this 12° sector
            best = None
            best_dist = float("inf")

            for v in threats:
                brg = calculate_bearing(
                    own_vessel["lat"], own_vessel["lon"], v["lat"], v["lon"]
                )
                if s_start <= brg < s_end and v["distance"] < best_dist:
                    best_dist = v["distance"]
                    best = v

            if best:
                brg_val = calculate_bearing(
                    own_vessel["lat"], own_vessel["lon"], best["lat"], best["lon"]
                )
                speed_ratio = own_vessel["speed"] / max(best["speed"], 0.1)
                state.extend(
                    [
                        min(best["distance"] / 10.0, 1.0),  # distance (nm, max 10)
                        brg_val / 360.0,  # bearing (0-360°)
                        min(speed_ratio / 2.0, 1.0),  # speed ratio (max 2×)
                        min(best["tcpa"] / 30.0, 1.0),  # TCPA (min, max 30)
                        min(best["dcpa"] / 5.0, 1.0),  # DCPA (nm, max 5)
                        float(best["phase"]),  # phase (0 or 1)
                    ]
                )
            else:
                # No vessel in sector — safe defaults
                state.extend([1.0, (s_start + 6) / 360.0, 0.5, 1.0, 1.0, 0.0])

        return np.array(state, dtype=np.float32)
