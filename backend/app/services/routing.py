"""Volunteer pickup routes.

A volunteer collecting from five shops should not drive the order the
listings happened to arrive in. Annam builds a route with nearest
neighbour and then improves it with 2-opt, which removes the crossings
that nearest neighbour always leaves behind.

Both are exact, deterministic and fast enough for the tens of stops a
city round involves, with no routing service and no API key.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from app.services.geo import ROAD_DETOUR_FACTOR, haversine_km, travel_minutes


@dataclass
class RouteStop:
    ref_id: int
    label: str
    latitude: float
    longitude: float
    weight_kg: float = 0.0
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None
    kind: str = "pickup"

    def as_dict(self, order: int, leg_km: float, cumulative_minutes: int) -> dict:
        return {
            "order": order,
            "ref_id": self.ref_id,
            "label": self.label,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "weight_kg": round(self.weight_kg, 2),
            "kind": self.kind,
            "leg_km": round(leg_km, 2),
            "eta_minutes": cumulative_minutes,
            "window_start": self.window_start.isoformat() if self.window_start else None,
            "window_end": self.window_end.isoformat() if self.window_end else None,
        }


@dataclass
class RoutePlan:
    stops: List[dict] = field(default_factory=list)
    total_distance_km: float = 0.0
    naive_distance_km: float = 0.0
    estimated_minutes: int = 0
    total_weight_kg: float = 0.0
    algorithm: str = "nearest_neighbour_2opt"
    improvement_pct: float = 0.0
    warnings: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "stops": self.stops,
            "total_distance_km": round(self.total_distance_km, 2),
            "naive_distance_km": round(self.naive_distance_km, 2),
            "estimated_minutes": self.estimated_minutes,
            "total_weight_kg": round(self.total_weight_kg, 2),
            "algorithm": self.algorithm,
            "improvement_pct": round(self.improvement_pct, 1),
            "warnings": self.warnings,
        }


def _matrix(points: Sequence[Tuple[float, float]]) -> List[List[float]]:
    size = len(points)
    grid = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1, size):
            distance = haversine_km(points[i][0], points[i][1],
                                    points[j][0], points[j][1]) or 0.0
            grid[i][j] = grid[j][i] = distance
    return grid


def _tour_length(order: Sequence[int], grid: List[List[float]],
                 return_to_start: bool) -> float:
    total = sum(grid[order[i]][order[i + 1]] for i in range(len(order) - 1))
    if return_to_start and len(order) > 1:
        total += grid[order[-1]][order[0]]
    return total


def _nearest_neighbour(grid: List[List[float]], start: int = 0) -> List[int]:
    unvisited = set(range(len(grid))) - {start}
    order = [start]
    current = start
    while unvisited:
        nxt = min(unvisited, key=lambda j: grid[current][j])
        order.append(nxt)
        unvisited.remove(nxt)
        current = nxt
    return order


def _two_opt(order: List[int], grid: List[List[float]], return_to_start: bool,
             max_passes: int = 40) -> List[int]:
    """Reverse any segment that shortens the tour. The depot stays first."""
    best = order[:]
    best_length = _tour_length(best, grid, return_to_start)
    for _ in range(max_passes):
        improved = False
        for i in range(1, len(best) - 1):
            for j in range(i + 1, len(best)):
                if j - i == 1:
                    continue
                candidate = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                length = _tour_length(candidate, grid, return_to_start)
                if length + 1e-9 < best_length:
                    best, best_length, improved = candidate, length, True
        if not improved:
            break
    return best


def plan_route(start_lat: float, start_lon: float, stops: Sequence[RouteStop],
               start_label: str = "Start", return_to_start: bool = True,
               depart_at: Optional[datetime] = None,
               vehicle_capacity_kg: Optional[float] = None) -> RoutePlan:
    """Order the stops into the shortest round trip we can find quickly."""
    plan = RoutePlan()
    usable = [s for s in stops if s.latitude is not None and s.longitude is not None]
    skipped = len(stops) - len(usable)
    if skipped:
        plan.warnings.append(f"{skipped} stop(s) skipped: no map location.")
    if not usable:
        return plan

    depot = RouteStop(ref_id=0, label=start_label, latitude=start_lat,
                      longitude=start_lon, kind="depot")
    nodes = [depot] + list(usable)
    grid = _matrix([(n.latitude, n.longitude) for n in nodes])

    naive_order = list(range(len(nodes)))
    plan.naive_distance_km = _tour_length(naive_order, grid, return_to_start) * ROAD_DETOUR_FACTOR

    order = _two_opt(_nearest_neighbour(grid, 0), grid, return_to_start)

    # The depot must come first so the volunteer starts where they are.
    pivot = order.index(0)
    order = order[pivot:] + order[:pivot]

    straight = _tour_length(order, grid, return_to_start)
    plan.total_distance_km = straight * ROAD_DETOUR_FACTOR

    cumulative_km = 0.0
    load = 0.0
    for position, node_index in enumerate(order):
        node = nodes[node_index]
        leg = 0.0 if position == 0 else grid[order[position - 1]][node_index]
        cumulative_km += leg
        minutes = travel_minutes(cumulative_km * ROAD_DETOUR_FACTOR, stops=position)
        plan.stops.append(node.as_dict(position, leg * ROAD_DETOUR_FACTOR, minutes))
        load += node.weight_kg
        if node.window_end and depart_at:
            arrival = depart_at.timestamp() + minutes * 60
            if arrival > node.window_end.timestamp():
                plan.warnings.append(
                    f"{node.label} may be reached after its window closes."
                )

    plan.total_weight_kg = load
    plan.estimated_minutes = travel_minutes(plan.total_distance_km, stops=len(usable))
    if vehicle_capacity_kg and load > vehicle_capacity_kg:
        plan.warnings.append(
            f"The round carries {load:.0f} kg but the vehicle holds "
            f"{vehicle_capacity_kg:.0f} kg. Split it into two trips."
        )
    if plan.naive_distance_km > 0:
        plan.improvement_pct = max(
            0.0, (plan.naive_distance_km - plan.total_distance_km)
            / plan.naive_distance_km * 100.0
        )
    return plan
