"""Distance helpers.

Haversine on OpenStreetMap coordinates keeps the project free of any billed
maps API. Road distance is approximated with a detour factor, which is
honest about being an estimate rather than pretending to be routing.
"""
from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

EARTH_RADIUS_KM = 6371.0088
ROAD_DETOUR_FACTOR = 1.30   # straight line to city road distance, India urban
AVERAGE_SPEED_KMPH = 22.0   # mixed urban traffic
STOP_SERVICE_MINUTES = 7.0


def haversine_km(lat1: Optional[float], lon1: Optional[float],
                 lat2: Optional[float], lon2: Optional[float]) -> Optional[float]:
    """Great circle distance in kilometres, or None if a coordinate is missing."""
    if None in (lat1, lon1, lat2, lon2):
        return None
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, a)))


def road_distance_km(lat1, lon1, lat2, lon2) -> Optional[float]:
    straight = haversine_km(lat1, lon1, lat2, lon2)
    return None if straight is None else straight * ROAD_DETOUR_FACTOR


def travel_minutes(distance_km: float, stops: int = 0) -> int:
    if distance_km <= 0:
        return int(stops * STOP_SERVICE_MINUTES)
    return int(round(distance_km / AVERAGE_SPEED_KMPH * 60 + stops * STOP_SERVICE_MINUTES))


def path_length_km(points: Sequence[Tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(points) - 1):
        leg = haversine_km(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])
        total += leg or 0.0
    return total


def bounding_box(lat: float, lon: float, radius_km: float
                 ) -> Tuple[float, float, float, float]:
    """A cheap pre filter so the database never scans every organisation."""
    lat_delta = radius_km / 110.574
    cos_lat = max(0.01, math.cos(math.radians(lat)))
    lon_delta = radius_km / (111.320 * cos_lat)
    return lat - lat_delta, lat + lat_delta, lon - lon_delta, lon + lon_delta
