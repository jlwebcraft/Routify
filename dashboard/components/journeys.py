"""Phase 6 route planning adapters and provenance-aware Phase 7 fare totals."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from routify.analytics import CommutingConfiguration, FareComponent, calculate_commuting_expenditure
from routify.engine.graph import RouteStopRecord, TransitGraph
from routify.engine.planner import JourneyPlan, JourneyPlanner
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop


def plan_routes(*, stops: tuple[TransportStop, ...], routes: tuple[TransportRoute, ...],
                route_stops: tuple[RouteStopRecord, ...], origin_id: str, destination_id: str,
                mode_ids: tuple[str, ...], timetables: tuple[Timetable, ...] = (),
                fare_rules: tuple[FareRule, ...] = (), period: str = "ALL_DAY",
                query_date: date | None = None, smart_card: bool = False,
                card_type: str = "NCMC") -> tuple[JourneyPlan, ...]:
    """Plan through only caller supplied edges; no transfer edges are inferred."""
    graph = TransitGraph.build(stops=stops, routes=routes, route_stops=route_stops,
                               transfers=(), infer_metro_reverse=True, allow_fallback_transfers=False)
    planner = JourneyPlanner(graph)
    plans: list[JourneyPlan] = []
    for mode_id in mode_ids:
        try:
            plans.extend(planner.plan(origin_id, destination_id, k=3, mode_id=mode_id,
                                      timetables=timetables, fare_rules=fare_rules,
                                      query_date=query_date, period_type=period,
                                      uses_smart_card=smart_card, card_type=card_type))
        except Exception as exc:
            # An unavailable mode path is not an error for other selected modes.
            from routify.exceptions import EntityNotFoundError, ValidationError
            if isinstance(exc, (EntityNotFoundError, ValidationError)):
                continue
            raise
    return tuple(sorted(plans, key=lambda p: (p.total_duration_min is None,
                                               p.total_duration_min or float("inf"), p.route_identity)))


def expenditure_for_plan(plan: JourneyPlan, *, commuting_days_per_week: int,
                         commuting_days_per_month: int, query_date: date | None = None):
    """Aggregate planner fare results without upgrading review status or substituting zero."""
    components = []
    if not plan.fare_results:
        components = [FareComponent(mode_id=mode, amount_inr=None, status="UNAVAILABLE",
                                    route_id=route_id, unavailable_reason="No eligible fare rule was resolved.")
                      for mode, route_id in zip(plan.modes, plan.route_ids)]
    else:
        for fare in plan.fare_results:
            status = fare.status if fare.status in ("VERIFIED", "PROVISIONAL") else "UNAVAILABLE"
            components.append(FareComponent(
                mode_id=fare.mode_id,
                amount_inr=fare.amount_inr if status != "UNAVAILABLE" else None,
                status=status,
                provenance=fare.source_record_id,
                route_id=plan.route_ids[0] if len(plan.route_ids) == 1 else None,
                fare_rule_id=fare.fare_rule_id,
                effective_from=fare.effective_from,
                effective_to=fare.effective_to,
                unavailable_reason=fare.detail or fare.reason or "Fare unavailable.",
            ))
    config = CommutingConfiguration(commuting_days_per_week=commuting_days_per_week,
                                    commuting_days_per_month=commuting_days_per_month)
    return calculate_commuting_expenditure(components, configuration=config, query_date=query_date)


def row_to_stop(row: dict[str, Any]) -> TransportStop:
    return TransportStop(row["stop_id"], row["stop_name"], row["mode_id"], row["data_origin"],
                         row["source_record_id"], row.get("latitude"), row.get("longitude"),
                         row.get("zone_code"), row.get("is_interchange", False))


def row_to_route(row: dict[str, Any]) -> TransportRoute:
    return TransportRoute(row["route_id"], row["operator_id"], row["mode_id"], row["route_code"],
                          row["route_name"], row["origin_stop_id"], row["destination_stop_id"],
                          row["effective_from"], row["data_origin"], row["source_record_id"],
                          row.get("corridor_name"), row.get("operational_section"),
                          row.get("is_active", True), row.get("effective_to"))


def row_to_fare_rule(row: dict[str, Any]) -> FareRule:
    return FareRule(row["fare_rule_id"], row["mode_id"], row["metric_type"], row["base_fare_inr"],
                    row["effective_from"], row["data_origin"], row["source_record_id"],
                    row["rider_category"], row.get("from_zone"), row.get("to_zone"),
                    row.get("min_value"), row.get("max_value"), row.get("smart_card_discount_pct", Decimal("0")),
                    row.get("effective_to"), row["review_status"])


def row_to_timetable(row: dict[str, Any]) -> Timetable:
    return Timetable(row["timetable_id"], row["route_id"], row["day_type"], row["period_type"],
                     row["effective_from"], row["source_record_id"], row.get("first_departure"),
                     row.get("last_departure"), row.get("headway_minutes"), row.get("effective_to"),
                     row.get("is_estimated", False))
