"""In-memory directed multimodal transportation graph for Routify (P06-T01).

Scope (strictly graph construction & integrity — no routing/planning yet):
    - Nodes represent unique ``TransportStop`` instances keyed by ``stop_id``.
    - ``TRANSIT`` edges connect consecutive ordered ``RouteStops`` on a single route.
    - ``WALK`` edges represent explicitly supplied, routing-eligible ``TransferEdge`` inputs.
    - Symmetric inferred ``DOWN`` edges are generated from verified ``UP`` Metro sequences
      (only when no explicit source ``DOWN`` records exist for that Metro route).

Approved Architectural Decisions:
    1. **Transfer edges:** Caller-supplied only. Zero automatic CSV loading, zero
       automatic OSM-to-Metro name matching, and zero automatic inclusion of
       ``HAVERSINE_FALLBACK_ESTIMATE`` pairs (``routing_eligible=False`` and
       ``is_fallback=True`` rejected by default).
    2. **Metro directionality:** Reverse ``DOWN`` edges are generated from ``UP``
       ``RouteStops`` records and explicitly tagged ``source_direction="UP"`` and
       ``is_inferred_direction=True``.
    3. **Internal numeric type:** Finite ``float`` weights for compatibility with
       Phase 5 ``PriorityQueue`` (never mixing ``float`` and ``Decimal``). Exact
       ``Decimal`` values remain preserved inside the attached domain objects.
    4. **No fabricated data:** Missing durations, distances, coordinates, headways,
       and fares remain ``None`` and are never silently converted to ``0.0``.
    5. **Phase 5 DSA usage:** Primary graph indexes (``_stops``, ``_routes``,
       ``_adjacency``) use ``routify.dsa.HashTable``. ``Queue`` (BFS), ``Stack``
       (path reconstruction), and ``PriorityQueue`` (Dijkstra) are intentionally
       deferred to ``P06-T03`` (``planner.py``) rather than forced here.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from routify.dsa import HashTable
from routify.exceptions import DuplicateEntityError, EntityNotFoundError, ValidationError
from routify.models._validation import validate_bool, validate_choice, validate_non_empty_str, validate_optional_str
from routify.models.transport import DATA_ORIGINS, MODE_IDS, TransportRoute, TransportStop

DIRECTIONS: tuple[str, ...] = ("UP", "DOWN")
DURATION_BASES: tuple[str, ...] = ("scheduled", "estimated", "unavailable")

type GraphEdge = TransitEdge | WalkEdge


def _validate_non_negative_float(
    value: object,
    field_name: str,
    *,
    allow_none: bool = False,
) -> float | None:
    """Validate finite non-negative ``int``, ``float``, or ``Decimal`` and return ``float``."""
    if value is None:
        if allow_none:
            return None
        raise ValidationError(f"{field_name} cannot be None.")
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValidationError(f"{field_name} must be a finite non-negative number.")
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValidationError(f"{field_name} must be finite (NaN and Infinity are rejected).")
    result = float(value)
    if math.isnan(result) or math.isinf(result):
        raise ValidationError(f"{field_name} must be finite (NaN and Infinity are rejected).")
    if result < 0.0:
        raise ValidationError(f"{field_name} must be >= 0.")
    return result


def _validate_positive_int(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValidationError(f"{field_name} must be a positive integer (>= 1).")
    return value


@dataclass(frozen=True)
class RouteStopRecord:
    """Validated ordered route-stop input matching PostgreSQL ``RouteStops``."""

    route_id: str
    direction: str
    stop_sequence: int
    stop_id: str
    cumulative_distance_km: float | None = None
    scheduled_segment_minutes: float | None = None
    is_estimated: bool = False

    def __post_init__(self) -> None:
        rid = validate_non_empty_str(self.route_id, "route_id", min_length=1, max_length=48)
        direction = validate_choice(self.direction, "direction", DIRECTIONS)
        seq = _validate_positive_int(self.stop_sequence, "stop_sequence")
        sid = validate_non_empty_str(self.stop_id, "stop_id", min_length=1, max_length=40)
        cum_dist = _validate_non_negative_float(
            self.cumulative_distance_km, "cumulative_distance_km", allow_none=True
        )
        sched_min = _validate_non_negative_float(
            self.scheduled_segment_minutes, "scheduled_segment_minutes", allow_none=True
        )
        estimated = validate_bool(self.is_estimated, "is_estimated")

        object.__setattr__(self, "route_id", rid)
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "stop_sequence", seq)
        object.__setattr__(self, "stop_id", sid)
        object.__setattr__(self, "cumulative_distance_km", cum_dist)
        object.__setattr__(self, "scheduled_segment_minutes", sched_min)
        object.__setattr__(self, "is_estimated", estimated)

    @classmethod
    def from_mapping(cls, row: Mapping[str, object]) -> RouteStopRecord:
        """Construct from a ``TransportDAO.list_route_stops()`` projection dictionary."""
        return cls(
            route_id=row["route_id"],  # type: ignore[arg-type]
            direction=row["direction"],  # type: ignore[arg-type]
            stop_sequence=row["stop_sequence"],  # type: ignore[arg-type]
            stop_id=row["stop_id"],  # type: ignore[arg-type]
            cumulative_distance_km=row.get("cumulative_distance_km"),  # type: ignore[arg-type]
            scheduled_segment_minutes=row.get("scheduled_segment_minutes"),  # type: ignore[arg-type]
            is_estimated=row["is_estimated"] if "is_estimated" in row else False,  # type: ignore[arg-type]
        )


@dataclass(frozen=True)
class TransferEdge:
    """Explicit caller-supplied walking-transfer connection between two stops."""

    from_stop_id: str
    to_stop_id: str
    walk_distance_m: float
    source_record_id: str
    data_origin: str
    routing_eligible: bool = True
    bidirectional: bool = False
    is_fallback: bool = False
    distance_method: str | None = None
    walk_duration_min: float | None = None
    validation_status: str | None = None

    def __post_init__(self) -> None:
        orig = validate_non_empty_str(self.from_stop_id, "from_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(self.to_stop_id, "to_stop_id", min_length=1, max_length=40)
        if orig == dest:
            raise ValidationError(f"Walking transfer cannot connect stop {orig!r} to itself.")
        dist = _validate_non_negative_float(self.walk_distance_m, "walk_distance_m", allow_none=False)
        assert dist is not None
        dur = _validate_non_negative_float(self.walk_duration_min, "walk_duration_min", allow_none=True)
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)
        origin = validate_choice(self.data_origin, "data_origin", DATA_ORIGINS)
        eligible = validate_bool(self.routing_eligible, "routing_eligible")
        bidir = validate_bool(self.bidirectional, "bidirectional")
        fallback = validate_bool(self.is_fallback, "is_fallback")
        method = validate_optional_str(self.distance_method, "distance_method", max_length=48)
        vstatus = validate_optional_str(self.validation_status, "validation_status", max_length=48)

        object.__setattr__(self, "from_stop_id", orig)
        object.__setattr__(self, "to_stop_id", dest)
        object.__setattr__(self, "walk_distance_m", dist)
        object.__setattr__(self, "walk_duration_min", dur)
        object.__setattr__(self, "source_record_id", srid)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "routing_eligible", eligible)
        object.__setattr__(self, "bidirectional", bidir)
        object.__setattr__(self, "is_fallback", fallback)
        object.__setattr__(self, "distance_method", method)
        object.__setattr__(self, "validation_status", vstatus)


@dataclass(frozen=True)
class TransitEdge:
    """Directed in-vehicle movement edge between consecutive stops on one route."""

    route_id: str
    from_stop_id: str
    to_stop_id: str
    mode_id: str
    direction: str
    source_direction: str
    from_sequence: int
    to_sequence: int
    duration_min: float | None
    distance_km: float | None
    duration_basis: str
    is_estimated: bool
    is_inferred_direction: bool
    data_origin: str
    source_record_id: str

    def __post_init__(self) -> None:
        rid = validate_non_empty_str(self.route_id, "route_id", min_length=1, max_length=48)
        orig = validate_non_empty_str(self.from_stop_id, "from_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(self.to_stop_id, "to_stop_id", min_length=1, max_length=40)
        if orig == dest:
            raise ValidationError(f"Transit edge cannot connect stop {orig!r} directly to itself.")
        mid = validate_choice(self.mode_id, "mode_id", MODE_IDS)
        direction = validate_choice(self.direction, "direction", DIRECTIONS)
        src_dir = validate_choice(self.source_direction, "source_direction", DIRECTIONS)
        fseq = _validate_positive_int(self.from_sequence, "from_sequence")
        tseq = _validate_positive_int(self.to_sequence, "to_sequence")
        dur = _validate_non_negative_float(self.duration_min, "duration_min", allow_none=True)
        dist = _validate_non_negative_float(self.distance_km, "distance_km", allow_none=True)
        basis = validate_choice(self.duration_basis, "duration_basis", DURATION_BASES)
        estimated = validate_bool(self.is_estimated, "is_estimated")
        inferred = validate_bool(self.is_inferred_direction, "is_inferred_direction")
        origin = validate_choice(self.data_origin, "data_origin", DATA_ORIGINS)
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)

        object.__setattr__(self, "route_id", rid)
        object.__setattr__(self, "from_stop_id", orig)
        object.__setattr__(self, "to_stop_id", dest)
        object.__setattr__(self, "mode_id", mid)
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "source_direction", src_dir)
        object.__setattr__(self, "from_sequence", fseq)
        object.__setattr__(self, "to_sequence", tseq)
        object.__setattr__(self, "duration_min", dur)
        object.__setattr__(self, "distance_km", dist)
        object.__setattr__(self, "duration_basis", basis)
        object.__setattr__(self, "is_estimated", estimated)
        object.__setattr__(self, "is_inferred_direction", inferred)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "source_record_id", srid)

    @property
    def edge_type(self) -> str:
        return "TRANSIT"

    def signature(self) -> tuple[object, ...]:
        """Unique edge identity distinguishing loop-route revisits by sequence."""
        return (
            "TRANSIT",
            self.route_id,
            self.direction,
            self.from_stop_id,
            self.to_stop_id,
            self.from_sequence,
            self.to_sequence,
        )


@dataclass(frozen=True)
class WalkEdge:
    """Directed walking-transfer edge derived from an explicit ``TransferEdge``."""

    from_stop_id: str
    to_stop_id: str
    walk_distance_m: float
    walk_duration_min: float | None
    source_record_id: str
    data_origin: str
    routing_eligible: bool
    is_fallback: bool
    distance_method: str | None
    validation_status: str | None
    is_inferred_direction: bool

    def __post_init__(self) -> None:
        orig = validate_non_empty_str(self.from_stop_id, "from_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(self.to_stop_id, "to_stop_id", min_length=1, max_length=40)
        if orig == dest:
            raise ValidationError(f"Walk edge cannot connect stop {orig!r} to itself.")
        dist = _validate_non_negative_float(self.walk_distance_m, "walk_distance_m", allow_none=False)
        assert dist is not None
        dur = _validate_non_negative_float(self.walk_duration_min, "walk_duration_min", allow_none=True)
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)
        origin = validate_choice(self.data_origin, "data_origin", DATA_ORIGINS)
        eligible = validate_bool(self.routing_eligible, "routing_eligible")
        fallback = validate_bool(self.is_fallback, "is_fallback")
        method = validate_optional_str(self.distance_method, "distance_method", max_length=48)
        vstatus = validate_optional_str(self.validation_status, "validation_status", max_length=48)
        inferred = validate_bool(self.is_inferred_direction, "is_inferred_direction")

        object.__setattr__(self, "from_stop_id", orig)
        object.__setattr__(self, "to_stop_id", dest)
        object.__setattr__(self, "walk_distance_m", dist)
        object.__setattr__(self, "walk_duration_min", dur)
        object.__setattr__(self, "source_record_id", srid)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "routing_eligible", eligible)
        object.__setattr__(self, "is_fallback", fallback)
        object.__setattr__(self, "distance_method", method)
        object.__setattr__(self, "validation_status", vstatus)
        object.__setattr__(self, "is_inferred_direction", inferred)

    @property
    def edge_type(self) -> str:
        return "WALK"

    def signature(self) -> tuple[object, ...]:
        return ("WALK", self.from_stop_id, self.to_stop_id, self.source_record_id)


@dataclass(frozen=True)
class GraphStats:
    """Immutable summary statistics snapshot for a ``TransitGraph``."""

    node_count: int
    route_count: int
    edge_count: int
    transit_edge_count: int
    walk_edge_count: int
    inferred_metro_reverse_edge_count: int
    inferred_reverse_walk_edge_count: int
    fallback_walk_edge_count: int
    stops_without_coordinates: int
    nodes_by_mode: Mapping[str, int]
    transit_edges_by_mode: Mapping[str, int]

    def __post_init__(self) -> None:
        object.__setattr__(self, "nodes_by_mode", MappingProxyType(dict(self.nodes_by_mode)))
        object.__setattr__(
            self, "transit_edges_by_mode", MappingProxyType(dict(self.transit_edges_by_mode))
        )


def _derive_segment_metrics(
    from_rec: RouteStopRecord,
    to_rec: RouteStopRecord,
) -> tuple[float | None, float | None, str, bool]:
    """Extract segment ``(duration_min, distance_km, duration_basis, is_estimated)``.

    Never fabricates missing distances or durations as ``0.0``.
    """
    distance_km: float | None = None
    if from_rec.cumulative_distance_km is not None and to_rec.cumulative_distance_km is not None:
        delta = to_rec.cumulative_distance_km - from_rec.cumulative_distance_km
        if delta < -1e-9:
            raise ValidationError(
                f"Non-monotonic cumulative_distance_km on route {to_rec.route_id!r} "
                f"({to_rec.direction}): seq {from_rec.stop_sequence} ({from_rec.cumulative_distance_km}) "
                f"> seq {to_rec.stop_sequence} ({to_rec.cumulative_distance_km})."
            )
        distance_km = 0.0 if delta < 0.0 else round(delta, 6)

    duration_min = to_rec.scheduled_segment_minutes
    is_estimated = to_rec.is_estimated
    if duration_min is None:
        duration_basis = "unavailable"
    elif is_estimated:
        duration_basis = "estimated"
    else:
        duration_basis = "scheduled"
    return duration_min, distance_km, duration_basis, is_estimated


class TransitGraph:
    """Directed multimodal transportation graph backed by Phase 5 ``HashTable`` indexes."""

    def __init__(self) -> None:
        self._stops: HashTable[str, TransportStop] = HashTable()
        self._routes: HashTable[str, TransportRoute] = HashTable()
        self._adjacency: HashTable[str, list[GraphEdge]] = HashTable()
        self._edge_signatures: HashTable[tuple[object, ...], bool] = HashTable()

    def add_stop(self, stop: TransportStop) -> None:
        """Add a ``TransportStop`` node keyed strictly by ``stop_id``.

        Exact duplicate objects are idempotent; conflicting definitions raise
        ``DuplicateEntityError``.
        """
        if not isinstance(stop, TransportStop):
            raise ValidationError("stop must be a TransportStop instance.")
        existing = self._stops.get(stop.stop_id)
        if existing is not None:
            if existing != stop:
                raise DuplicateEntityError(
                    f"Conflicting stop definition for stop_id {stop.stop_id!r}."
                )
            return
        self._stops.insert(stop.stop_id, stop)
        self._adjacency.insert(stop.stop_id, [])

    def add_route(self, route: TransportRoute) -> None:
        """Register a ``TransportRoute`` whose endpoint stops already exist in the graph."""
        if not isinstance(route, TransportRoute):
            raise ValidationError("route must be a TransportRoute instance.")
        if not self._stops.contains(route.origin_stop_id):
            raise EntityNotFoundError(
                f"Route {route.route_id!r} references unknown origin_stop_id {route.origin_stop_id!r}."
            )
        if not self._stops.contains(route.destination_stop_id):
            raise EntityNotFoundError(
                f"Route {route.route_id!r} references unknown destination_stop_id {route.destination_stop_id!r}."
            )
        existing = self._routes.get(route.route_id)
        if existing is not None:
            if existing != route:
                raise DuplicateEntityError(
                    f"Conflicting route definition for route_id {route.route_id!r}."
                )
            return
        self._routes.insert(route.route_id, route)

    def add_transit_edge(self, edge: TransitEdge) -> None:
        """Add a validated ``TransitEdge`` to the graph."""
        if not isinstance(edge, TransitEdge):
            raise ValidationError("edge must be a TransitEdge instance.")
        route = self._routes.get(edge.route_id)
        if route is None:
            raise EntityNotFoundError(f"TransitEdge references unknown route_id {edge.route_id!r}.")
        if edge.mode_id != route.mode_id:
            raise ValidationError(
                f"TransitEdge mode_id {edge.mode_id!r} does not match route {route.route_id!r} "
                f"mode_id {route.mode_id!r}."
            )
        if not self._stops.contains(edge.from_stop_id):
            raise EntityNotFoundError(f"TransitEdge references unknown from_stop_id {edge.from_stop_id!r}.")
        if not self._stops.contains(edge.to_stop_id):
            raise EntityNotFoundError(f"TransitEdge references unknown to_stop_id {edge.to_stop_id!r}.")
        sig = edge.signature()
        if self._edge_signatures.contains(sig):
            raise DuplicateEntityError(f"Duplicate transit edge detected: {sig!r}.")
        edges = self._adjacency.get(edge.from_stop_id)
        assert edges is not None
        edges.append(edge)
        self._edge_signatures.insert(sig, True)

    def add_transfer_edge(
        self,
        transfer: TransferEdge,
        *,
        allow_fallback: bool = False,
    ) -> None:
        """Add explicit ``WalkEdge``(s) from a caller-supplied ``TransferEdge``.

        Rejects ``routing_eligible=False`` edges unconditionally and rejects
        ``is_fallback=True`` edges unless ``allow_fallback=True`` is passed explicitly.
        Reverse walking edges are added **only** when ``transfer.bidirectional=True``.
        """
        if not isinstance(transfer, TransferEdge):
            raise ValidationError("transfer must be a TransferEdge instance.")
        allow_fb = validate_bool(allow_fallback, "allow_fallback")
        if not transfer.routing_eligible:
            raise ValidationError(
                f"Transfer {transfer.from_stop_id!r} -> {transfer.to_stop_id!r} "
                "is not routing_eligible and cannot be added to the graph."
            )
        if transfer.is_fallback and not allow_fb:
            raise ValidationError(
                f"Fallback transfer {transfer.from_stop_id!r} -> {transfer.to_stop_id!r} "
                "requires allow_fallback=True."
            )
        if not self._stops.contains(transfer.from_stop_id):
            raise EntityNotFoundError(
                f"Transfer references unknown from_stop_id {transfer.from_stop_id!r}."
            )
        if not self._stops.contains(transfer.to_stop_id):
            raise EntityNotFoundError(
                f"Transfer references unknown to_stop_id {transfer.to_stop_id!r}."
            )

        forward = WalkEdge(
            from_stop_id=transfer.from_stop_id,
            to_stop_id=transfer.to_stop_id,
            walk_distance_m=transfer.walk_distance_m,
            walk_duration_min=transfer.walk_duration_min,
            source_record_id=transfer.source_record_id,
            data_origin=transfer.data_origin,
            routing_eligible=transfer.routing_eligible,
            is_fallback=transfer.is_fallback,
            distance_method=transfer.distance_method,
            validation_status=transfer.validation_status,
            is_inferred_direction=False,
        )
        edges_to_add = [forward]
        if transfer.bidirectional:
            reverse = WalkEdge(
                from_stop_id=transfer.to_stop_id,
                to_stop_id=transfer.from_stop_id,
                walk_distance_m=transfer.walk_distance_m,
                walk_duration_min=transfer.walk_duration_min,
                source_record_id=transfer.source_record_id,
                data_origin=transfer.data_origin,
                routing_eligible=transfer.routing_eligible,
                is_fallback=transfer.is_fallback,
                distance_method=transfer.distance_method,
                validation_status=transfer.validation_status,
                is_inferred_direction=True,
            )
            edges_to_add.append(reverse)

        # Pre-check all signatures so bidirectional insertion is atomic
        for edge in edges_to_add:
            sig = edge.signature()
            if self._edge_signatures.contains(sig):
                raise DuplicateEntityError(f"Duplicate walk edge detected: {sig!r}.")

        for edge in edges_to_add:
            bucket = self._adjacency.get(edge.from_stop_id)
            assert bucket is not None
            bucket.append(edge)
            self._edge_signatures.insert(edge.signature(), True)

    def get_stop(self, stop_id: str) -> TransportStop | None:
        """Return the ``TransportStop`` for ``stop_id``, or ``None`` if absent."""
        sid = validate_non_empty_str(stop_id, "stop_id", min_length=1, max_length=40)
        return self._stops.get(sid)

    def has_stop(self, stop_id: str) -> bool:
        """Return ``True`` if ``stop_id`` exists in the graph."""
        sid = validate_non_empty_str(stop_id, "stop_id", min_length=1, max_length=40)
        return self._stops.contains(sid)

    def get_route(self, route_id: str) -> TransportRoute | None:
        """Return the ``TransportRoute`` for ``route_id``, or ``None`` if absent."""
        rid = validate_non_empty_str(route_id, "route_id", min_length=1, max_length=48)
        return self._routes.get(rid)

    def outgoing_edges(self, stop_id: str) -> tuple[GraphEdge, ...]:
        """Return an immutable tuple of outgoing edges for ``stop_id``.

        Raises:
            EntityNotFoundError: If ``stop_id`` is not present in the graph.
        """
        sid = validate_non_empty_str(stop_id, "stop_id", min_length=1, max_length=40)
        edges = self._adjacency.get(sid)
        if edges is None:
            raise EntityNotFoundError(f"Unknown stop_id {sid!r}.")
        return tuple(edges)

    def stop_ids(self) -> tuple[str, ...]:
        """Return all stop IDs in deterministic sorted order."""
        return tuple(sorted(self._stops.keys()))

    def route_ids(self) -> tuple[str, ...]:
        """Return all route IDs in deterministic sorted order."""
        return tuple(sorted(self._routes.keys()))

    def stats(self) -> GraphStats:
        """Compute immutable graph inventory and provenance statistics."""
        nodes_by_mode: dict[str, int] = {m: 0 for m in MODE_IDS}
        transit_edges_by_mode: dict[str, int] = {m: 0 for m in MODE_IDS}
        stops_no_coords = 0
        for stop in self._stops.values():
            nodes_by_mode[stop.mode_id] += 1
            if not stop.has_coordinates():
                stops_no_coords += 1

        transit_count = 0
        walk_count = 0
        inferred_metro_rev = 0
        inferred_walk_rev = 0
        fallback_walk = 0

        for edges in self._adjacency.values():
            for edge in edges:
                if isinstance(edge, TransitEdge):
                    transit_count += 1
                    transit_edges_by_mode[edge.mode_id] += 1
                    if edge.mode_id == "METRO" and edge.is_inferred_direction:
                        inferred_metro_rev += 1
                else:
                    walk_count += 1
                    if edge.is_inferred_direction:
                        inferred_walk_rev += 1
                    if edge.is_fallback:
                        fallback_walk += 1

        return GraphStats(
            node_count=self._stops.size(),
            route_count=self._routes.size(),
            edge_count=transit_count + walk_count,
            transit_edge_count=transit_count,
            walk_edge_count=walk_count,
            inferred_metro_reverse_edge_count=inferred_metro_rev,
            inferred_reverse_walk_edge_count=inferred_walk_rev,
            fallback_walk_edge_count=fallback_walk,
            stops_without_coordinates=stops_no_coords,
            nodes_by_mode=nodes_by_mode,
            transit_edges_by_mode=transit_edges_by_mode,
        )

    @classmethod
    def build(
        cls,
        *,
        stops: Iterable[TransportStop],
        routes: Iterable[TransportRoute],
        route_stops: Iterable[RouteStopRecord | Mapping[str, object]],
        transfers: Iterable[TransferEdge] = (),
        infer_metro_reverse: bool = True,
        allow_fallback_transfers: bool = False,
    ) -> TransitGraph:
        """Atomically construct a validated multimodal ``TransitGraph``.

        Builds into a fresh graph instance so any validation error leaves no
        partially constructed graph exposed to the caller.
        """
        infer_rev = validate_bool(infer_metro_reverse, "infer_metro_reverse")
        allow_fb = validate_bool(allow_fallback_transfers, "allow_fallback_transfers")

        graph = cls()

        # 1. Add nodes in deterministic order
        for stop in stops:
            graph.add_stop(stop)

        # 2. Register routes (validating origin/destination stop references)
        for route in routes:
            graph.add_route(route)

        # 3. Validate and group route-stop records by (route_id, direction)
        grouped: HashTable[tuple[str, str], list[RouteStopRecord]] = HashTable()
        seen_seq: HashTable[tuple[str, str, int], bool] = HashTable()
        has_explicit_down: HashTable[str, bool] = HashTable()

        for raw_rec in route_stops:
            rec = raw_rec if isinstance(raw_rec, RouteStopRecord) else RouteStopRecord.from_mapping(raw_rec)
            if not graph._routes.contains(rec.route_id):
                raise EntityNotFoundError(
                    f"RouteStopRecord references unknown route_id {rec.route_id!r}."
                )
            if not graph._stops.contains(rec.stop_id):
                raise EntityNotFoundError(
                    f"RouteStopRecord references unknown stop_id {rec.stop_id!r}."
                )
            seq_key = (rec.route_id, rec.direction, rec.stop_sequence)
            if seen_seq.contains(seq_key):
                raise DuplicateEntityError(
                    f"Duplicate RouteStopRecord for route={rec.route_id!r}, "
                    f"direction={rec.direction!r}, stop_sequence={rec.stop_sequence}."
                )
            seen_seq.insert(seq_key, True)
            if rec.direction == "DOWN":
                has_explicit_down.insert(rec.route_id, True)

            group_key = (rec.route_id, rec.direction)
            bucket = grouped.get(group_key)
            if bucket is None:
                bucket = []
                grouped.insert(group_key, bucket)
            bucket.append(rec)

        # 4. Construct ordered consecutive TRANSIT edges (+ inferred symmetric Metro DOWN)
        for group_key in sorted(grouped.keys()):
            route_id, direction = group_key
            route = graph._routes.get(route_id)
            assert route is not None
            ordered = sorted(grouped.get(group_key) or [], key=lambda r: r.stop_sequence)
            if len(ordered) < 2:
                continue

            for idx in range(len(ordered) - 1):
                from_rec = ordered[idx]
                to_rec = ordered[idx + 1]
                dur, dist, basis, is_est = _derive_segment_metrics(from_rec, to_rec)
                forward_edge = TransitEdge(
                    route_id=route.route_id,
                    from_stop_id=from_rec.stop_id,
                    to_stop_id=to_rec.stop_id,
                    mode_id=route.mode_id,
                    direction=direction,
                    source_direction=direction,
                    from_sequence=from_rec.stop_sequence,
                    to_sequence=to_rec.stop_sequence,
                    duration_min=dur,
                    distance_km=dist,
                    duration_basis=basis,
                    is_estimated=is_est,
                    is_inferred_direction=False,
                    data_origin=route.data_origin,
                    source_record_id=route.source_record_id,
                )
                graph.add_transit_edge(forward_edge)

            # Decision 2: generate inferred symmetric DOWN edges for UP-only Metro routes
            if (
                infer_rev
                and route.mode_id == "METRO"
                and direction == "UP"
                and not has_explicit_down.contains(route.route_id)
            ):
                for idx in range(len(ordered) - 1, 0, -1):
                    from_rec = ordered[idx]
                    to_rec = ordered[idx - 1]
                    # Segment metrics belong to the forward (to_rec -> from_rec) leg
                    dur, dist, basis, is_est = _derive_segment_metrics(to_rec, from_rec)
                    reverse_edge = TransitEdge(
                        route_id=route.route_id,
                        from_stop_id=from_rec.stop_id,
                        to_stop_id=to_rec.stop_id,
                        mode_id=route.mode_id,
                        direction="DOWN",
                        source_direction="UP",
                        from_sequence=from_rec.stop_sequence,
                        to_sequence=to_rec.stop_sequence,
                        duration_min=dur,
                        distance_km=dist,
                        duration_basis=basis,
                        is_estimated=is_est,
                        is_inferred_direction=True,
                        data_origin=route.data_origin,
                        source_record_id=route.source_record_id,
                    )
                    graph.add_transit_edge(reverse_edge)

        # 5. Add explicitly supplied walking-transfer edges
        for transfer in transfers:
            graph.add_transfer_edge(transfer, allow_fallback=allow_fb)

        return graph


__all__ = [
    "DIRECTIONS",
    "DURATION_BASES",
    "RouteStopRecord",
    "TransferEdge",
    "TransitEdge",
    "WalkEdge",
    "GraphEdge",
    "GraphStats",
    "TransitGraph",
]
