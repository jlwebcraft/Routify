"""Pure-Python structured journey-leg & commuter-summary builder (Slice 1).

Transforms existing in-memory ``JourneyPlan`` edges plus already-loaded route,
stop, timetable, and optional access/egress walk objects into ordered,
commuter-ready ``legs[]`` suitable for recommendation cards and vertical
journey timelines — with **zero** extra SQL queries and **zero** fabricated data.

Leg types emitted in chronological order:
- ``ACCESS_WALK`` (only when ``access_walk`` is provided)
- ``RIDE`` (contiguous ``TransitEdge`` hops on the same canonical ``route_id``)
- ``TRANSFER`` (between two consecutive ``RIDE`` legs; same-stop transfers are
  explicitly marked ``is_walking_transfer=False``)
- ``EGRESS_WALK`` (only when ``egress_walk`` is provided)

Data-integrity invariants:
- Never merges different ``route_id``s into one ``RIDE`` leg.
- Never invents missing stop names, route names, fares, schedules, or walks.
- Never replaces missing durations with ``0``.
- ``wait_min`` on ``TRANSFER`` is an informational reference to the next leg's
  boarding wait and is never double-counted in journey totals.
- Access and egress walks are kept distinct and never duplicated.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from routify.engine.calculators import calculate_waiting_time_from_timetable
from routify.engine.graph import GraphEdge, TransitEdge, WalkEdge
from routify.engine.pedestrian import (
    PROVENANCE_LOCAL_OSM,
    PROVENANCE_SAME_STOP,
    PROVENANCE_UNAVAILABLE,
    PROVENANCE_VALHALLA,
    PedestrianWalkResult,
)
from routify.engine.planner import JourneyPlan
from routify.engine.scoring import _select_timetable
from routify.models.transport import Timetable, TransportRoute, TransportStop

_MODE_LABELS = {
    "AMTS": "AMTS",
    "BRTS": "BRTS",
    "METRO": "Ahmedabad Metro",
}

_WALK_SOURCE_LABELS = {
    PROVENANCE_VALHALLA: "Street walking route (4.5 km/h)",
    PROVENANCE_LOCAL_OSM: "Local footway path (4.5 km/h)",
    PROVENANCE_UNAVAILABLE: "Walking route unavailable",
    PROVENANCE_SAME_STOP: "No street walk (same stop)",
}


def format_mode_label(mode_id: str | None) -> str:
    if not mode_id:
        return "Transit"
    return _MODE_LABELS.get(mode_id.upper(), mode_id)


def format_route_display(mode_id: str, route: TransportRoute | None, route_id: str) -> tuple[str | None, str | None, str]:
    """Return ``(route_code, route_name, commuter_display_label)`` without inventing names."""
    mode_label = format_mode_label(mode_id)
    if route is None:
        return None, None, mode_label
    code = route.route_code.strip() if route.route_code and route.route_code.strip() else None
    name = route.route_name.strip() if route.route_name and route.route_name.strip() else None
    if mode_id.upper() == "METRO":
        if name:
            return code, name, f"{mode_label} · {name}"
        if code:
            return code, None, f"{mode_label} {code}"
        return None, None, mode_label
    if code:
        return code, name, f"{mode_label} {code}"
    if name:
        return None, name, f"{mode_label} · {name}"
    return None, None, mode_label


def _stop_name_info(stop_id: str, stops_by_id: Mapping[str, TransportStop]) -> tuple[str | None, bool]:
    stop = stops_by_id.get(stop_id)
    if stop is None or not stop.stop_name or not stop.stop_name.strip():
        return None, False
    return stop.stop_name.strip(), True


def _format_stop_fallback(stop_name: str | None) -> str:
    return stop_name if stop_name else "Stop name unavailable"


def _format_ride_label(stops_count: int) -> str:
    return "Ride 1 stop" if stops_count == 1 else f"Ride {stops_count} stops"


def _format_walk_distance_label(distance_m: float | None, duration_min: float | None) -> str:
    if distance_m is None or not math.isfinite(distance_m):
        return "Walking route unavailable"
    if distance_m == 0.0:
        return "No street walk"
    dist_text = f"{distance_m / 1000.0:.1f} km walk" if distance_m >= 1000.0 else f"{int(round(distance_m))} m walk"
    if duration_min is not None and math.isfinite(duration_min):
        mins = max(1, int(round(duration_min))) if duration_min > 0 else 0
        return f"{dist_text} ({mins} min)"
    return dist_text


def _format_fare_label(fare_status: str, fare_amount: Decimal | str | float | None) -> str:
    status = str(fare_status or "UNAVAILABLE").upper()
    if status == "UNAVAILABLE" or fare_amount is None or fare_amount == "":
        return "Fare unavailable"
    try:
        dec = Decimal(str(fare_amount))
    except Exception:
        return "Fare unavailable"
    if not dec.is_finite():
        return "Fare unavailable"
    if status == "VERIFIED":
        return f"₹{dec:.2f} (verified)"
    if status == "PROVISIONAL":
        return f"₹{dec:.2f} (estimated fare)"
    return "Fare unavailable"


def _format_duration_label(total_duration_min: float | None, is_estimated: bool) -> str:
    if total_duration_min is None or not math.isfinite(total_duration_min):
        return "Timing unavailable"
    rounded = int(round(total_duration_min))
    suffix = " (estimated)" if is_estimated else ""
    return f"{rounded} min{suffix}" if rounded >= 1 else f"{total_duration_min:.1f} min{suffix}"


def _format_ride_timing_label(
    duration_basis: str,
    wait_min: float | None,
    duration_complete: bool,
) -> str:
    if not duration_complete:
        if wait_min is not None and math.isfinite(wait_min):
            return f"Ride time unavailable · Est. wait {int(round(wait_min))} min"
        return "Timing unavailable"
    base = {
        "scheduled": "Scheduled segment",
        "estimated": "Estimated segment",
        "mixed": "Scheduled/estimated mix",
    }.get(duration_basis, "Timing unavailable")
    if wait_min is not None and math.isfinite(wait_min):
        return f"{base} · Est. wait {int(round(wait_min))} min"
    return f"{base} · Wait time unavailable"


def _group_segment_runs(edges: tuple[GraphEdge, ...]) -> list[tuple[str, list[GraphEdge]]]:
    """Group consecutive ``TransitEdge``s with identical ``route_id``; keep ``WalkEdge``s separate.

    Guarantees different routes are never merged, and intervening walk edges split runs cleanly.
    """
    runs: list[tuple[str, list[GraphEdge]]] = []
    for edge in edges:
        if isinstance(edge, WalkEdge):
            runs.append(("WALK", [edge]))
        elif isinstance(edge, TransitEdge):
            if runs and runs[-1][0] == "RIDE" and isinstance(runs[-1][1][0], TransitEdge):
                if runs[-1][1][0].route_id == edge.route_id and runs[-1][1][0].direction == edge.direction:
                    runs[-1][1].append(edge)
                    continue
            runs.append(("RIDE", [edge]))
    return runs


def _walk_leg_dict(
    *,
    leg_order: int,
    leg_type: str,
    walk: PedestrianWalkResult,
    from_label: str | None,
    to_label: str | None,
    from_stop_id: str | None = None,
    to_stop_id: str | None = None,
    from_stop_name: str | None = None,
    to_stop_name: str | None = None,
) -> dict[str, Any]:
    available = walk.is_available
    payload: dict[str, Any] = {
        "leg_order": leg_order,
        "leg_type": leg_type,
        "distance_m": None if not available or walk.distance_m is None else round(walk.distance_m, 1),
        "duration_min": None if not available or walk.duration_min is None else round(walk.duration_min, 2),
        "duration_status": "ESTIMATED" if available else "UNAVAILABLE",
        "duration_method": "routify_distance_over_speed_4_5_kmph" if available else "unavailable",
        "walk_source_label": _WALK_SOURCE_LABELS.get(walk.provenance, "Walking route unavailable"),
        "provenance": walk.provenance,
        "reason": walk.reason,
    }
    if leg_type == "ACCESS_WALK":
        payload["from_label"] = from_label
        payload["to_stop_id"] = to_stop_id
        payload["to_stop_name"] = to_stop_name
        payload["to_stop_name_available"] = to_stop_name is not None
        payload["summary_label"] = (
            f"Walk to {_format_stop_fallback(to_stop_name)}"
            if available
            else f"Walking route to {_format_stop_fallback(to_stop_name)} unavailable"
        )
    else:
        payload["from_stop_id"] = from_stop_id
        payload["from_stop_name"] = from_stop_name
        payload["from_stop_name_available"] = from_stop_name is not None
        payload["to_label"] = to_label
        payload["summary_label"] = (
            f"Walk to {to_label or 'destination'}"
            if available
            else f"Walking route to {to_label or 'destination'} unavailable"
        )
    return payload


def build_journey_legs(
    plan: JourneyPlan,
    *,
    stops_by_id: Mapping[str, TransportStop],
    routes_by_id: Mapping[str, TransportRoute],
    timetables: Iterable[Timetable] = (),
    query_date: date | None = None,
    day_type: str = "DAILY",
    period_type: str = "ALL_DAY",
    access_walk: PedestrianWalkResult | None = None,
    egress_walk: PedestrianWalkResult | None = None,
    origin_label: str | None = None,
    destination_label: str | None = None,
) -> tuple[dict[str, Any], ...]:
    """Build ordered commuter-friendly ``legs[]`` without issuing any SQL queries."""
    tt_tuple = tuple(timetables)
    runs = _group_segment_runs(plan.segments)
    legs: list[dict[str, Any]] = []
    next_order = 1

    # 1. Optional ACCESS_WALK leg
    if access_walk is not None:
        first_stop_name, _ = _stop_name_info(plan.origin_stop_id, stops_by_id)
        legs.append(
            _walk_leg_dict(
                leg_order=next_order,
                leg_type="ACCESS_WALK",
                walk=access_walk,
                from_label=origin_label,
                to_label=None,
                to_stop_id=plan.origin_stop_id,
                to_stop_name=first_stop_name,
            )
        )
        next_order += 1

    # 2. Pre-build RIDE metadata so TRANSFER legs can accurately name prev/next services.
    ride_meta_by_run: dict[int, dict[str, Any]] = {}
    fare_idx = 0
    for run_idx, (kind, run_edges) in enumerate(runs):
        if kind != "RIDE":
            continue
        t_edges = [e for e in run_edges if isinstance(e, TransitEdge)]
        first = t_edges[0]
        last = t_edges[-1]
        route = routes_by_id.get(first.route_id)
        route_code, route_name, display_label = format_route_display(first.mode_id, route, first.route_id)
        boarding_name, boarding_avail = _stop_name_info(first.from_stop_id, stops_by_id)
        alighting_name, alighting_avail = _stop_name_info(last.to_stop_id, stops_by_id)

        intermediate_stops: list[dict[str, Any]] = []
        for edge in t_edges[:-1]:
            iname, iavail = _stop_name_info(edge.to_stop_id, stops_by_id)
            intermediate_stops.append(
                {
                    "stop_id": edge.to_stop_id,
                    "stop_name": iname,
                    "name_available": iavail,
                    "stop_sequence": edge.to_sequence,
                }
            )

        dur_sum = 0.0
        dur_complete = True
        dist_km_sum = 0.0
        dist_complete = True
        bases: set[str] = set()
        any_estimated = False
        any_inferred_dir = False

        for edge in t_edges:
            if edge.duration_min is None or not math.isfinite(edge.duration_min):
                dur_complete = False
            else:
                dur_sum += edge.duration_min
            if edge.distance_km is None or not math.isfinite(edge.distance_km):
                dist_complete = False
            else:
                dist_km_sum += edge.distance_km
            bases.add(edge.duration_basis)
            any_estimated = any_estimated or edge.is_estimated
            any_inferred_dir = any_inferred_dir or edge.is_inferred_direction

        if not dur_complete:
            duration_basis = "unavailable"
        elif bases == {"scheduled"}:
            duration_basis = "scheduled"
        elif "scheduled" in bases and ("estimated" in bases or any_estimated):
            duration_basis = "mixed"
        elif bases == {"estimated"} or any_estimated:
            duration_basis = "estimated"
        else:
            duration_basis = "unavailable"

        tt = _select_timetable(
            first.route_id,
            tt_tuple,
            query_date=query_date,
            day_type=day_type,
            period_type=period_type,
        )
        headway_min: float | None = None
        wait_min: float | None = None
        service_window: dict[str, Any] | None = None
        if tt is not None:
            wait_res = calculate_waiting_time_from_timetable(tt)
            headway_min = wait_res.headway_minutes
            wait_min = wait_res.expected_wait_minutes
            service_window = {
                "first_departure": tt.first_departure,
                "last_departure": tt.last_departure,
                "day_type": tt.day_type,
                "period_type": tt.period_type,
                "is_estimated": bool(tt.is_estimated),
            }

        fare_status = "UNAVAILABLE"
        fare_inr: str | None = None
        if fare_idx < len(plan.fare_results):
            fr = plan.fare_results[fare_idx]
            fare_status = fr.status
            if fr.status in ("VERIFIED", "PROVISIONAL") and fr.amount_inr is not None:
                fare_inr = str(fr.amount_inr)
        fare_idx += 1

        stops_count = len(t_edges)
        ride_meta_by_run[run_idx] = {
            "leg_type": "RIDE",
            "mode_id": first.mode_id,
            "mode_label": format_mode_label(first.mode_id),
            "route_id": first.route_id,
            "route_code": route_code,
            "route_name": route_name,
            "display_label": display_label,
            "direction": first.direction,
            "is_inferred_direction": any_inferred_dir,
            "boarding_stop_id": first.from_stop_id,
            "boarding_stop_name": boarding_name,
            "boarding_stop_name_available": boarding_avail,
            "alighting_stop_id": last.to_stop_id,
            "alighting_stop_name": alighting_name,
            "alighting_stop_name_available": alighting_avail,
            "stops_count": stops_count,
            "ride_label": _format_ride_label(stops_count),
            "intermediate_stops": intermediate_stops,
            "duration_min": round(dur_sum, 2) if dur_complete else None,
            "duration_complete": dur_complete,
            "duration_basis": duration_basis,
            "distance_m": round(dist_km_sum * 1000.0, 1) if dist_complete else None,
            "wait_min": None if wait_min is None else round(wait_min, 2),
            "headway_minutes": None if headway_min is None else round(headway_min, 2),
            "service_window": service_window,
            "departure_estimate": None,
            "arrival_estimate": None,
            "timing_label": _format_ride_timing_label(duration_basis, wait_min, dur_complete),
            "fare_status": fare_status,
            "fare_inr": fare_inr,
            "fare_label": _format_fare_label(fare_status, fare_inr),
            "is_estimated": any_estimated or (service_window is not None and service_window["is_estimated"]),
        }

    # 3. Emit ordered RIDE and TRANSFER legs (never duplicating transfers or walks)
    prev_ride_idx: int | None = None
    pending_walk_edges: list[WalkEdge] = []
    for run_idx, (kind, run_edges) in enumerate(runs):
        if kind == "WALK":
            pending_walk_edges.extend(e for e in run_edges if isinstance(e, WalkEdge))
            continue

        cur_ride = ride_meta_by_run[run_idx]
        if prev_ride_idx is not None:
            prev_ride = ride_meta_by_run[prev_ride_idx]
            if pending_walk_edges:
                walk_m = sum(e.walk_distance_m for e in pending_walk_edges)
                walk_dur_vals = [e.walk_duration_min for e in pending_walk_edges]
                walk_dur = sum(v for v in walk_dur_vals if v is not None) if all(v is not None for v in walk_dur_vals) else None
                from_name = prev_ride["alighting_stop_name"]
                to_name = cur_ride["boarding_stop_name"]
                next_label = cur_ride["display_label"]
                walk_dist_text = f"{int(round(walk_m))} m"
                legs.append(
                    {
                        "leg_order": next_order,
                        "leg_type": "TRANSFER",
                        "transfer_kind": "VERIFIED_WALK",
                        "is_walking_transfer": True,
                        "transfer_stop_id": prev_ride["alighting_stop_id"],
                        "transfer_stop_name": from_name,
                        "to_stop_id": cur_ride["boarding_stop_id"],
                        "to_stop_name": to_name,
                        "from_route_id": prev_ride["route_id"],
                        "from_route_label": prev_ride["display_label"],
                        "to_route_id": cur_ride["route_id"],
                        "to_route_label": next_label,
                        "transfer_walk_m": round(walk_m, 1),
                        "transfer_walk_min": None if walk_dur is None else round(walk_dur, 2),
                        "wait_min": cur_ride["wait_min"],
                        "transfer_provenance": pending_walk_edges[0].distance_method or "verified_pedestrian_path",
                        "instruction": f"Walk {walk_dist_text} to {_format_stop_fallback(to_name)} and board {next_label}",
                        "timing_label": (
                            f"Walk {int(round(walk_m))} m · Est. wait {int(round(cur_ride['wait_min']))} min"
                            if cur_ride["wait_min"] is not None
                            else f"Walk {int(round(walk_m))} m · Wait time unavailable"
                        ),
                    }
                )
                next_order += 1
            else:
                xfer_stop_name = cur_ride["boarding_stop_name"] or prev_ride["alighting_stop_name"]
                next_label = cur_ride["display_label"]
                legs.append(
                    {
                        "leg_order": next_order,
                        "leg_type": "TRANSFER",
                        "transfer_kind": "SAME_STOP",
                        "is_walking_transfer": False,
                        "transfer_stop_id": cur_ride["boarding_stop_id"],
                        "transfer_stop_name": xfer_stop_name,
                        "from_route_id": prev_ride["route_id"],
                        "from_route_label": prev_ride["display_label"],
                        "to_route_id": cur_ride["route_id"],
                        "to_route_label": next_label,
                        "transfer_walk_m": 0.0,
                        "transfer_walk_min": 0.0,
                        "wait_min": cur_ride["wait_min"],
                        "transfer_provenance": "same_stop_canonical_id",
                        "instruction": f"Transfer at {_format_stop_fallback(xfer_stop_name)} to {next_label} (same stop)",
                        "timing_label": (
                            f"Estimated boarding wait ~{int(round(cur_ride['wait_min']))} min"
                            if cur_ride["wait_min"] is not None
                            else "Wait time unavailable"
                        ),
                    }
                )
                next_order += 1
            pending_walk_edges = []

        ride_entry = dict(cur_ride)
        ride_entry["leg_order"] = next_order
        legs.append(ride_entry)
        next_order += 1
        prev_ride_idx = run_idx

    # 4. Optional EGRESS_WALK leg
    if egress_walk is not None:
        last_stop_name, _ = _stop_name_info(plan.destination_stop_id, stops_by_id)
        legs.append(
            _walk_leg_dict(
                leg_order=next_order,
                leg_type="EGRESS_WALK",
                walk=egress_walk,
                from_label=None,
                to_label=destination_label,
                from_stop_id=plan.destination_stop_id,
                from_stop_name=last_stop_name,
            )
        )

    return tuple(legs)


def build_journey_summary(
    plan: JourneyPlan,
    legs: Iterable[Mapping[str, Any]],
    *,
    walk_status: str,
    total_duration_min: float | None,
    total_walk_m: float | None,
    total_walk_min: float | None,
    fare_status: str,
    fare_amount_inr: Decimal | str | float | None,
) -> dict[str, Any]:
    """Build commuter-facing summary metadata directly from a plan and its legs."""
    ride_legs = [leg for leg in legs if leg.get("leg_type") == "RIDE"]
    is_estimated = bool(plan.is_estimated) or any(leg.get("is_estimated") for leg in ride_legs)
    if total_duration_min is None or not math.isfinite(total_duration_min):
        timing_status = "UNAVAILABLE"
    elif is_estimated:
        timing_status = "ESTIMATED"
    else:
        timing_status = "SCHEDULED"

    route_badges = [
        {
            "mode_id": leg["mode_id"],
            "mode_label": leg["mode_label"],
            "route_code": leg["route_code"],
            "display_label": leg["display_label"],
        }
        for leg in ride_legs
    ]
    transfer_count = plan.transfer_count
    transfer_label = "Direct" if transfer_count == 0 else ("1 transfer" if transfer_count == 1 else f"{transfer_count} transfers")

    walk_label = (
        "Walking route unavailable"
        if walk_status == PROVENANCE_UNAVAILABLE
        else (
            "No street walk"
            if walk_status == PROVENANCE_SAME_STOP
            else _format_walk_distance_label(total_walk_m, total_walk_min)
        )
    )

    return {
        "total_duration_min": None if total_duration_min is None else round(total_duration_min, 2),
        "duration_available": total_duration_min is not None and math.isfinite(total_duration_min),
        "duration_label": _format_duration_label(total_duration_min, is_estimated),
        "timing_status": timing_status,
        "total_walk_m": None if total_walk_m is None else round(total_walk_m, 1),
        "total_walk_min": None if total_walk_min is None else round(total_walk_min, 2),
        "walk_status": walk_status,
        "walk_label": walk_label,
        "transfer_count": transfer_count,
        "transfer_label": transfer_label,
        "total_fare_inr": None if fare_status == "UNAVAILABLE" or fare_amount_inr is None else str(fare_amount_inr),
        "fare_status": fare_status,
        "fare_label": _format_fare_label(fare_status, fare_amount_inr),
        "route_badges": route_badges,
        "departure_estimate": None,
        "arrival_estimate": None,
        "schedule_note": (
            "Frequency-based estimate; live arrival times unavailable."
            if any(leg.get("service_window") is not None for leg in ride_legs)
            else "Schedule timing unavailable; live arrival times unavailable."
        ),
    }


__all__ = [
    "format_mode_label",
    "format_route_display",
    "build_journey_legs",
    "build_journey_summary",
]
