"""
Gulf of Guinea Coastline Geometry
─────────────────────────────────
Provides water/land detection for the vessel traffic simulator using a
simplified coastal polygon and ray-casting point-in-polygon testing.

Ships must only spawn and travel in water. This module ensures that by
defining a polygon that approximates the West African coastline within
the Gulf of Guinea operational bounding box (lat ~3.5°–7.0°, lon ~2.0°–9.0°).

Requires NO external dependencies — pure Python geometry.
"""

import math
import random
from typing import List, Tuple

# ──────────────────────────────────────────────────────────────────────
# Simplified LAND polygon for the Gulf of Guinea / Nigerian waters.
#
# Vertices are (lat, lon) tuples tracing the land boundary CLOCKWISE:
#   top-left bbox corner → top-right → eastern coast → coastline
#   traced east-to-west → left edge back to start.
#
# Everything INSIDE this polygon is LAND.  Everything outside is WATER.
#
# The coastline vertices include a ~0.05° (~5.5 km) seaward buffer so
# ships stay realistically offshore rather than scraping the shore.
# ──────────────────────────────────────────────────────────────────────
GULF_OF_GUINEA_LAND: List[Tuple[float, float]] = [
    # ── Top edge of bounding box (deep inland — always land) ──
    (7.00, 2.00),
    (7.00, 9.00),
    # ── Eastern edge down to where the coast meets the boundary ──
    (3.85, 9.00),
    # ── Coastline from EAST → WEST  (Cameroon → Togo) ──
    # Cameroon (Douala approaches)
    (3.90, 8.80),
    (4.00, 8.60),
    (4.15, 8.40),
    (4.40, 8.20),
    # Calabar / Cross-River estuary
    (4.50, 8.00),
    (4.45, 7.80),
    # Rivers State — Bonny Island area
    (4.30, 7.50),
    (4.25, 7.20),
    (4.30, 6.90),
    # Niger Delta — Bonny → Brass
    (4.25, 6.60),
    (4.35, 6.30),
    (4.45, 6.10),
    # Niger Delta — Forcados / Escravos
    (4.60, 5.85),
    (4.85, 5.60),
    (5.05, 5.40),
    (5.25, 5.20),
    # Western Delta / Warri sea approaches
    (5.45, 4.95),
    (5.60, 4.75),
    # Ondo / Lekki coast
    (5.80, 4.45),
    (5.95, 4.20),
    (6.10, 3.95),
    # Lagos coastline
    (6.30, 3.65),
    (6.35, 3.40),
    # Benin — Porto-Novo / Cotonou
    (6.30, 3.00),
    (6.25, 2.70),
    (6.22, 2.40),
    # Togo coast (western edge of bounding box)
    (5.95, 2.00),
    # ── Polygon implicitly closes back to (7.00, 2.00) via left edge ──
]


def _point_in_polygon(
    lat: float, lon: float, polygon: List[Tuple[float, float]]
) -> bool:
    """
    Ray-casting algorithm for point-in-polygon testing.
    Returns True if (lat, lon) lies inside *polygon*.
    """
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        yi, xi = polygon[i]
        yj, xj = polygon[j]
        if ((yi > lat) != (yj > lat)) and \
           (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


# ── Public API ───────────────────────────────────────────────────────


def is_water(lat: float, lon: float) -> bool:
    """Return True if the coordinate is in the sea, False if on land."""
    return not _point_in_polygon(lat, lon, GULF_OF_GUINEA_LAND)


def random_water_point(
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
    max_attempts: int = 500,
) -> Tuple[float, float]:
    """
    Generate a random (lat, lon) guaranteed to be in water within the
    given bounding box.  Uses rejection sampling.

    Falls back to a known deep-water point if *max_attempts* is exceeded
    (should almost never happen — the Gulf of Guinea box is mostly water).
    """
    for _ in range(max_attempts):
        lat = random.uniform(min_lat, max_lat)
        lon = random.uniform(min_lon, max_lon)
        if is_water(lat, lon):
            return lat, lon

    # Fallback: deep-water point in the centre of the Gulf of Guinea
    return 4.0, 5.5


def steer_away_from_land(lat: float, lon: float, heading: int) -> int:
    """
    Compute a new heading that steers a vessel away from land.

    Probes several candidate directions and picks the first one that
    leads to open water.  Falls back to heading due south (180°), which
    is almost always seaward in the Gulf of Guinea.
    """
    probe_distance = 0.12  # ~13 km look-ahead

    # Candidate headings: reverse current, then sweep south-ish directions
    candidates = [
        (heading + 180) % 360,
        (heading + 160) % 360,
        (heading + 200) % 360,
        180,  # due south
        150,
        210,
        135,
        225,
        120,
        240,
    ]

    for candidate in candidates:
        rad = math.radians(candidate)
        test_lat = lat + probe_distance * math.cos(rad)
        test_lon = lon + probe_distance * math.sin(rad)
        if is_water(test_lat, test_lon):
            # Add a small random jitter so ships don't all follow identical tracks
            return int((candidate + random.uniform(-10, 10)) % 360)

    # Ultimate fallback — due south with slight jitter
    return random.randint(170, 190)
