"""Deterministic top-K multimodal journey planning for Routify (P06-T03).

The planner enumerates every simple directed path in the supplied graph. A
``MinHeap`` orders the search frontier by known partial duration (a lower bound
because durations, walks, and waits are non-negative); a ``MaxHeap`` retains
only the best K completed journeys. There is no hidden expansion limit.

For V stops and E edges, the number P of simple paths can be exponential in V.
The exhaustive search therefore costs O(P * (E + log P + log K)) time in the
worst case, and O(P + K * L) space, where L is the maximum path length. This
tradeoff guarantees top-K correctness for arbitrary non-negative costs and
preserves incomplete duration data without pretending it is zero. Production
sized networks may require a separately designed, caller-visible search budget.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from routify.dsa import MaxHeap, MinHeap
from routify.engine.calculators import (
    METRO_CARD_TYPES,
    FareCalculationResult,
    TransferCountResult,
    calculate_mode_fare,
    calculate_waiting_time_from_timetable,
    calculate_walking_duration,
    count_transfers,
)
from routify.engine.graph import GraphEdge, TransitEdge, TransitGraph, WalkEdge
from routify.exceptions import EntityNotFoundError, ValidationError
from routify.models._validation import validate_bool, validate_choice, validate_date, validate_non_empty_str
from routify.models.fare import RIDER_CATEGORIES, FareRule
from routify.models.transport import DAY_TYPES, MODE_IDS, PERIOD_TYPES, Timetable


@dataclass(frozen=True)
class JourneyPlan:
    """Immutable path result preserving optional metrics and fare provenance."""

    origin_stop_id: str
    destination_stop_id: str
    segments: tuple[GraphEdge, ...]
    modes: tuple[str, ...]
    route_ids: tuple[str, ...]
    route_identity: tuple[tuple[object, ...], ...]
    walking_distance_m: float
    walking_duration_min: float
    in_vehicle_duration_min: float | None
    waiting_duration_min: float | None
    total_duration_min: float | None
    transfer_summary: TransferCountResult
    fare_results: tuple[FareCalculationResult, ...]
    fare_amount_inr: Decimal | None
    fare_status: str
    fare_currency: str
    is_estimated: bool

    @property
    def transfer_count(self) -> int:
        """Number of transit service changes in the journey."""
        return self.transfer_summary.transfer_count

    @property
    def fare_comparison_available(self) -> bool:
        """Whether all service fares are verified and comparable as a total."""
        return self.fare_status == "VERIFIED" and self.fare_amount_inr is not None


@dataclass(frozen=True)
class _PathCandidate:
    stop_id: str
    edges: tuple[GraphEdge, ...]
    visited_stop_ids: frozenset[str]
    identity: tuple[tuple[object, ...], ...]
    known_partial_minutes: float


def _transit_services(edges: tuple[GraphEdge, ...]) -> tuple[tuple[TransitEdge, ...], ...]:
    """Group ordered transit edges into service boardings, ignoring intervening walks."""
    services: list[list[TransitEdge]] = []
    active_route: str | None = None
    for edge in edges:
        if not isinstance(edge, TransitEdge):
            continue
        if active_route != edge.route_id:
            services.append([])
            active_route = edge.route_id
        services[-1].append(edge)
    return tuple(tuple(service) for service in services)


def _sum_known(values: Iterable[float | None]) -> tuple[float, bool]:
    total = 0.0
    complete = True
    for value in values:
        if value is None:
            complete = False
        else:
            total += value
    return total, complete


class JourneyPlanner:
    """Find deterministic top-K distinct simple paths through a ``TransitGraph``."""

    def __init__(self, graph: TransitGraph) -> None:
        if not isinstance(graph, TransitGraph):
            raise ValidationError("graph must be a TransitGraph instance.")
        self._graph = graph

    def plan(
        self,
        origin_stop_id: str,
        destination_stop_id: str,
        *,
        k: int = 3,
        mode_id: str | None = None,
        timetables: Iterable[Timetable] = (),
        fare_rules: Iterable[FareRule] = (),
        query_date: date | None = None,
        day_type: str = "DAILY",
        period_type: str = "ALL_DAY",
        rider_category: str | None = None,
        uses_smart_card: bool = False,
        card_type: str = "NONE",
        is_cross_phase_metro: bool = False,
        walking_speed_kmph: float = 4.5,
    ) -> tuple[JourneyPlan, ...]:
        """Return up to ``k`` distinct journeys ordered by complete duration first.

        ``mode_id`` restricts transit edges to one mode while allowing explicit
        graph walking edges. With no mode filter, all connected multimodal paths
        are eligible. Timetable and fare records are caller supplied; the planner
        never queries storage or fabricates a headway, fare, or graph connection.

        A total duration is ``None`` if any transit duration or any boarding wait
        is unavailable. Such journeys sort after complete journeys, then by their
        known duration subtotal and deterministic edge identity. Fare never
        participates in ranking; provisional and unavailable fare outcomes remain
        explicit on the result.

        Raises ``ValidationError`` for invalid options, identical endpoints, or
        valid endpoints with no available journey, and ``EntityNotFoundError`` if
        either endpoint is absent.
        """
        origin = validate_non_empty_str(origin_stop_id, "origin_stop_id", min_length=1, max_length=40)
        destination = validate_non_empty_str(
            destination_stop_id, "destination_stop_id", min_length=1, max_length=40
        )
        if isinstance(k, bool) or not isinstance(k, int) or k < 1:
            raise ValidationError("k must be a positive integer.")
        if mode_id is not None:
            mode_id = validate_choice(mode_id, "mode_id", MODE_IDS)
        day_type = validate_choice(day_type, "day_type", DAY_TYPES)
        period_type = validate_choice(period_type, "period_type", PERIOD_TYPES)
        if query_date is not None:
            query_date = validate_date(query_date, "query_date", allow_none=False)
            assert query_date is not None
        if rider_category is not None:
            rider_category = validate_choice(rider_category, "rider_category", RIDER_CATEGORIES)
        validate_bool(uses_smart_card, "uses_smart_card")
        validate_choice(card_type, "card_type", METRO_CARD_TYPES)
        validate_bool(is_cross_phase_metro, "is_cross_phase_metro")
        calculate_walking_duration(distance_m=0, walking_speed_kmh=walking_speed_kmph)
        if not self._graph.has_stop(origin):
            raise EntityNotFoundError(f"Unknown origin_stop_id {origin!r}.")
        if not self._graph.has_stop(destination):
            raise EntityNotFoundError(f"Unknown destination_stop_id {destination!r}.")
        if origin == destination:
            raise ValidationError("origin_stop_id and destination_stop_id must be different.")

        timetable_list = tuple(timetables)
        fare_rule_list = tuple(fare_rules)
        if any(not isinstance(item, Timetable) for item in timetable_list):
            raise ValidationError("timetables must contain only Timetable instances.")
        if any(not isinstance(item, FareRule) for item in fare_rule_list):
            raise ValidationError("fare_rules must contain only FareRule instances.")

        frontier: MinHeap[tuple[float, int, tuple[tuple[object, ...], ...], _PathCandidate]] = MinHeap()
        initial = _PathCandidate(origin, (), frozenset((origin,)), (), 0.0)
        frontier.insert((0.0, 0, (), initial))
        top_k: MaxHeap[tuple[tuple[bool, float, tuple[tuple[object, ...], ...]], JourneyPlan]] = MaxHeap()
        seen_routes: set[tuple[tuple[object, ...], ...]] = set()

        while not frontier.is_empty():
            _, _, _, candidate = frontier.extract_min()
            if candidate.stop_id == destination:
                if any(isinstance(edge, TransitEdge) for edge in candidate.edges):
                    if candidate.identity not in seen_routes:
                        seen_routes.add(candidate.identity)
                        result = self._build_result(
                            origin=origin,
                            destination=destination,
                            edges=candidate.edges,
                            timetables=timetable_list,
                            fare_rules=fare_rule_list,
                            query_date=query_date,
                            day_type=day_type,
                            period_type=period_type,
                            rider_category=rider_category,
                            uses_smart_card=uses_smart_card,
                            card_type=card_type,
                            is_cross_phase_metro=is_cross_phase_metro,
                            walking_speed_kmph=walking_speed_kmph,
                        )
                        rank = self._rank(result)
                        if len(top_k) < k:
                            top_k.insert((rank, result))
                        elif rank < top_k.peek()[0]:
                            top_k.extract_max()
                            top_k.insert((rank, result))
                continue

            outgoing = sorted(
                self._graph.outgoing_edges(candidate.stop_id),
                key=lambda edge: edge.signature(),
            )
            for edge in outgoing:
                if mode_id is not None and isinstance(edge, TransitEdge) and edge.mode_id != mode_id:
                    continue
                if edge.to_stop_id in candidate.visited_stop_ids:
                    continue
                new_edges = candidate.edges + (edge,)
                new_identity = candidate.identity + (edge.signature(),)
                edge_lower_bound = self._edge_duration_lower_bound(edge, walking_speed_kmph)
                new_candidate = _PathCandidate(
                    stop_id=edge.to_stop_id,
                    edges=new_edges,
                    visited_stop_ids=candidate.visited_stop_ids | {edge.to_stop_id},
                    identity=new_identity,
                    known_partial_minutes=candidate.known_partial_minutes + edge_lower_bound,
                )
                frontier.insert(
                    (
                        new_candidate.known_partial_minutes,
                        len(new_edges),
                        new_identity,
                        new_candidate,
                    )
                )

        ranked: list[tuple[tuple[bool, float, tuple[tuple[object, ...], ...]], JourneyPlan]] = []
        while not top_k.is_empty():
            ranked.append(top_k.extract_max())
        ranked.reverse()
        if not ranked:
            raise ValidationError(
                f"No journey is available between the supplied stops "
                f"{origin!r} and {destination!r}."
            )
        return tuple(result for _, result in ranked)

    @staticmethod
    def _edge_duration_lower_bound(edge: GraphEdge, walking_speed_kmph: float) -> float:
        if isinstance(edge, TransitEdge):
            return 0.0 if edge.duration_min is None else edge.duration_min
        duration = edge.walk_duration_min
        if duration is None:
            calculated = calculate_walking_duration(
                distance_m=edge.walk_distance_m,
                walking_speed_kmh=walking_speed_kmph,
                distance_method=edge.distance_method,
            )
            duration = calculated.duration_minutes
        return 0.0 if duration is None else duration

    @staticmethod
    def _rank(
        result: JourneyPlan,
    ) -> tuple[bool, float, tuple[tuple[object, ...], ...]]:
        subtotal = result.walking_duration_min
        if result.in_vehicle_duration_min is not None:
            subtotal += result.in_vehicle_duration_min
        if result.waiting_duration_min is not None:
            subtotal += result.waiting_duration_min
        return (result.total_duration_min is None, subtotal, result.route_identity)

    def _build_result(
        self,
        *,
        origin: str,
        destination: str,
        edges: tuple[GraphEdge, ...],
        timetables: tuple[Timetable, ...],
        fare_rules: tuple[FareRule, ...],
        query_date: date | None,
        day_type: str,
        period_type: str,
        rider_category: str | None,
        uses_smart_card: bool,
        card_type: str,
        is_cross_phase_metro: bool,
        walking_speed_kmph: float,
    ) -> JourneyPlan:
        transit_edges = tuple(edge for edge in edges if isinstance(edge, TransitEdge))
        walk_edges = tuple(edge for edge in edges if isinstance(edge, WalkEdge))
        modes = tuple(dict.fromkeys(edge.mode_id for edge in transit_edges))
        route_ids = tuple(dict.fromkeys(edge.route_id for edge in transit_edges))

        walk_distance, _ = _sum_known(edge.walk_distance_m for edge in walk_edges)
        walk_duration_values = tuple(
            calculate_walking_duration(
                distance_m=edge.walk_distance_m,
                walking_speed_kmh=walking_speed_kmph,
                distance_method=edge.distance_method,
            ).duration_minutes
            for edge in walk_edges
        )
        walk_duration, walk_complete = _sum_known(walk_duration_values)
        if not walk_complete:
            raise ValidationError("Walking calculator unexpectedly returned an unavailable duration.")

        vehicle_duration, vehicle_complete = _sum_known(edge.duration_min for edge in transit_edges)
        service_groups = _transit_services(edges)
        waits: list[float | None] = []
        estimated = bool(walk_edges) or any(edge.is_estimated for edge in transit_edges)
        for service in service_groups:
            timetable = self._select_timetable(
                service[0].route_id,
                timetables,
                query_date=query_date,
                day_type=day_type,
                period_type=period_type,
            )
            if timetable is None:
                waits.append(None)
                continue
            wait_result = calculate_waiting_time_from_timetable(timetable)
            waits.append(wait_result.expected_wait_minutes)
            estimated = estimated or bool(wait_result.is_estimated)

        waiting_duration, waits_complete = _sum_known(waits)
        total_duration = (
            walk_duration + vehicle_duration + waiting_duration
            if vehicle_complete and waits_complete
            else None
        )

        fare_results = tuple(
            self._calculate_service_fare(
                service,
                fare_rules,
                query_date=query_date,
                rider_category=rider_category,
                uses_smart_card=uses_smart_card,
                card_type=card_type,
                is_cross_phase_metro=is_cross_phase_metro,
            )
            for service in service_groups
        )
        if any(not fare.is_available() for fare in fare_results):
            fare_status = "UNAVAILABLE"
            fare_amount = None
        else:
            fare_amount = sum((fare.amount_inr for fare in fare_results if fare.amount_inr is not None), Decimal("0.00"))
            fare_status = "PROVISIONAL" if any(fare.is_provisional() for fare in fare_results) else "VERIFIED"

        return JourneyPlan(
            origin_stop_id=origin,
            destination_stop_id=destination,
            segments=edges,
            modes=modes,
            route_ids=route_ids,
            route_identity=tuple(edge.signature() for edge in edges),
            walking_distance_m=walk_distance,
            walking_duration_min=walk_duration,
            in_vehicle_duration_min=vehicle_duration if vehicle_complete else None,
            waiting_duration_min=waiting_duration if waits_complete else None,
            total_duration_min=total_duration,
            transfer_summary=count_transfers(edges),
            fare_results=fare_results,
            fare_amount_inr=fare_amount,
            fare_status=fare_status,
            fare_currency="INR",
            is_estimated=estimated,
        )

    @staticmethod
    def _select_timetable(
        route_id: str,
        timetables: tuple[Timetable, ...],
        *,
        query_date: date | None,
        day_type: str,
        period_type: str,
    ) -> Timetable | None:
        if query_date is None:
            return None
        candidates = [
            item
            for item in timetables
            if item.route_id == route_id
            and item.is_effective_on(query_date)
            and item.day_type in (day_type, "DAILY")
            and item.period_type in (period_type, "ALL_DAY")
            and item.headway_minutes is not None
        ]
        if not candidates:
            return None
        candidates.sort(
            key=lambda item: (
                item.day_type == day_type,
                item.period_type == period_type,
                item.effective_from,
                item.timetable_id,
            ),
            reverse=True,
        )
        return candidates[0]

    def _calculate_service_fare(
        self,
        service: tuple[TransitEdge, ...],
        fare_rules: tuple[FareRule, ...],
        *,
        query_date: date | None,
        rider_category: str | None,
        uses_smart_card: bool,
        card_type: str,
        is_cross_phase_metro: bool,
    ) -> FareCalculationResult:
        mode_id = service[0].mode_id
        if query_date is None:
            return FareCalculationResult(
                status="UNAVAILABLE",
                mode_id=mode_id,
                amount_inr=None,
                base_fare_inr=None,
                discount_applied_pct=Decimal("0.00"),
                rider_category=rider_category,
                reason="query_date_unavailable",
                detail="A query date is required to select an effective fare rule.",
            )
        mode_rules = tuple(rule for rule in fare_rules if rule.mode_id == mode_id)
        if mode_id == "AMTS":
            return calculate_mode_fare(
                mode_id=mode_id,
                rules=mode_rules,
                query_date=query_date,
                rider_category=rider_category,
            )

        endpoints = (self._graph.get_stop(service[0].from_stop_id), self._graph.get_stop(service[-1].to_stop_id))
        from_zone = None if endpoints[0] is None else endpoints[0].zone_code
        to_zone = None if endpoints[1] is None else endpoints[1].zone_code
        effective_rules = tuple(
            rule
            for rule in mode_rules
            if rule.is_effective_on(query_date)
            and (rider_category is None or rule.rider_category == rider_category)
        )
        zone_rules = tuple(
            rule for rule in effective_rules
            if rule.metric_type == "ZONE_PAIR" and from_zone is not None and to_zone is not None
            and rule.from_zone == from_zone and rule.to_zone == to_zone
        )
        if zone_rules:
            selected_rules = zone_rules
            metric_value: Decimal | None = None
            query_from_zone, query_to_zone = from_zone, to_zone
        else:
            available_metric_types = {rule.metric_type for rule in effective_rules}
            distance_values = [edge.distance_km for edge in service]
            if len(available_metric_types) == 1 and "DISTANCE_KM" in available_metric_types and all(
                value is not None for value in distance_values
            ):
                selected_rules = tuple(rule for rule in effective_rules if rule.metric_type == "DISTANCE_KM")
                metric_value = Decimal(str(sum(value for value in distance_values if value is not None)))
                query_from_zone = query_to_zone = None
            elif len(available_metric_types) == 1 and "STATION_COUNT" in available_metric_types:
                selected_rules = tuple(rule for rule in effective_rules if rule.metric_type == "STATION_COUNT")
                metric_value = Decimal(len(service) + 1)
                query_from_zone = query_to_zone = None
            elif available_metric_types == {"FLAT"}:
                selected_rules = effective_rules
                metric_value = None
                query_from_zone = query_to_zone = None
            else:
                selected_rules = ()
                metric_value = None
                query_from_zone = query_to_zone = None

        return calculate_mode_fare(
            mode_id=mode_id,
            rules=selected_rules,
            query_date=query_date,
            rider_category=rider_category,
            uses_smart_card=uses_smart_card,
            card_type=card_type,
            is_cross_phase_metro=is_cross_phase_metro,
            from_zone=query_from_zone,
            to_zone=query_to_zone,
            metric_value=metric_value,
        )


__all__ = ["JourneyPlan", "JourneyPlanner"]
