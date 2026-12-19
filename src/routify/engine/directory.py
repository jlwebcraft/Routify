"""Deterministic stop, route-information, and geographic-proximity directory (P06-T05).

Stop identifiers and normalized names are indexed with Phase 5 ``AVLTree``
instances. Exact identifier lookup is O(log n); name and partial-name searches
traverse the name tree in O(n), returning deterministic results.

Nearby distances use the Haversine great-circle formula with mean Earth radius
6,371,008.8 metres. They are straight-line geographic measurements only. A
nearby result is a candidate and never establishes a pedestrian path or creates
a ``TransitGraph`` edge. Missing or invalid coordinates remain unavailable.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Literal

from routify.dsa import AVLTree
from routify.engine.graph import RouteStopRecord
from routify.exceptions import DuplicateEntityError, EntityNotFoundError, ValidationError
from routify.models._validation import validate_choice, validate_non_empty_str
from routify.models.transport import MODE_IDS, TransportRoute, TransportStop

_EARTH_MEAN_RADIUS_M = 6_371_008.8
RouteInfoStatus = Literal["NOT_FOUND", "AMBIGUOUS", "INCOMPLETE", "COMPLETE_AVAILABLE"]
NearbyStatus = Literal["AVAILABLE", "UNAVAILABLE_MISSING_ORIGIN_COORDINATES"]


def _coordinate_pair(stop: TransportStop) -> tuple[float, float] | None:
    """Return valid finite latitude/longitude, otherwise mark coordinates unavailable."""
    lat, lon = stop.latitude, stop.longitude
    if lat is None or lon is None:
        return None
    if isinstance(lat, bool) or isinstance(lon, bool) or not isinstance(lat, (Decimal, int, float)) or not isinstance(lon, (Decimal, int, float)):
        return None
    latitude, longitude = float(lat), float(lon)
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        return None
    if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
        return None
    return latitude, longitude


def _haversine_m(first: tuple[float, float], second: tuple[float, float]) -> float:
    """Calculate great-circle distance in metres using the Haversine formula."""
    lat1, lon1 = map(math.radians, first)
    lat2, lon2 = map(math.radians, second)
    delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
    a = math.sin(delta_lat / 2.0) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2.0) ** 2
    return 2.0 * _EARTH_MEAN_RADIUS_M * math.asin(math.sqrt(min(1.0, max(0.0, a))))


@dataclass(frozen=True)
class RouteStopEntry:
    """One supplied sequence record and its resolved stop, if available."""

    record: RouteStopRecord
    stop: TransportStop | None


@dataclass(frozen=True)
class RouteInformation:
    """Route lookup response distinguishing absent, ambiguous, incomplete, and available data."""

    status: RouteInfoStatus
    route: TransportRoute | None
    stops_by_direction: Mapping[str, tuple[RouteStopEntry, ...]]
    detail: str

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "stops_by_direction",
            MappingProxyType({key: tuple(value) for key, value in self.stops_by_direction.items()}),
        )

    @property
    def stops(self) -> tuple[RouteStopEntry, ...]:
        """Return all supplied stop entries in direction then sequence order."""
        return tuple(entry for direction in sorted(self.stops_by_direction) for entry in self.stops_by_direction[direction])


@dataclass(frozen=True)
class NearbyConnectionCandidate:
    """A geographically nearby stop, explicitly not a verified pedestrian connection."""

    origin_stop: TransportStop
    nearby_stop: TransportStop
    distance_m: float
    distance_units: str = "m"
    relationship: str = "GEOGRAPHIC_PROXIMITY_ONLY"
    is_verified_pedestrian_connection: bool = False


@dataclass(frozen=True)
class NearbyConnectionsResult:
    """Immutable result for a radius search around an indexed stop."""

    status: NearbyStatus
    origin_stop: TransportStop
    radius_m: float
    candidates: tuple[NearbyConnectionCandidate, ...]
    distance_method: str = "HAVERSINE_GREAT_CIRCLE_MEAN_EARTH_RADIUS_6371008_8_M"


class StopDirectory:
    """Immutable-snapshot directory backed by AVL trees for stop identifier and name indexes."""

    def __init__(
        self,
        stops: Iterable[TransportStop] = (),
        *,
        routes: Iterable[TransportRoute] = (),
        route_stops: Iterable[RouteStopRecord] = (),
    ) -> None:
        self._stops_by_id: AVLTree[str, TransportStop] = AVLTree()
        self._stops_by_name: AVLTree[tuple[str, str], TransportStop] = AVLTree()
        for stop in tuple(stops):
            if not isinstance(stop, TransportStop):
                raise ValidationError("stops must contain only TransportStop instances.")
            if self._stops_by_id.contains(stop.stop_id):
                raise DuplicateEntityError(f"Duplicate stop_id {stop.stop_id!r} in directory input.")
            self._stops_by_id.insert(stop.stop_id, stop)
            self._stops_by_name.insert((stop.stop_name.casefold(), stop.stop_id), stop)

        route_items = tuple(routes)
        if any(not isinstance(route, TransportRoute) for route in route_items):
            raise ValidationError("routes must contain only TransportRoute instances.")
        # Preserve duplicate identifiers so lookup can report ambiguity rather than select one.
        self._routes = tuple(sorted(route_items, key=lambda item: (item.route_id, item.mode_id, item.source_record_id)))

        grouped: dict[tuple[str, str], list[RouteStopRecord]] = {}
        seen: set[tuple[str, str, int]] = set()
        for record in tuple(route_stops):
            if not isinstance(record, RouteStopRecord):
                raise ValidationError("route_stops must contain only RouteStopRecord instances.")
            key = (record.route_id, record.direction, record.stop_sequence)
            if key in seen:
                raise DuplicateEntityError(
                    f"Duplicate route stop sequence for route={record.route_id!r}, "
                    f"direction={record.direction!r}, sequence={record.stop_sequence}."
                )
            seen.add(key)
            grouped.setdefault((record.route_id, record.direction), []).append(record)
        self._route_stops = {
            key: tuple(sorted(records, key=lambda item: item.stop_sequence))
            for key, records in grouped.items()
        }

    def __len__(self) -> int:
        """Return indexed stop count."""
        return len(self._stops_by_id)

    def get_stop(self, stop_id: str) -> TransportStop:
        """Look up a stop by exact identifier; raise ``EntityNotFoundError`` if absent."""
        identifier = validate_non_empty_str(stop_id, "stop_id", max_length=40)
        stop = self._stops_by_id.search(identifier)
        if stop is None:
            raise EntityNotFoundError(f"Unknown stop_id {identifier!r}.")
        return stop

    def search_stops(self, query: str, *, exact_name: bool = False) -> tuple[TransportStop, ...]:
        """Search names case-insensitively; partial mode matches a substring."""
        text = validate_non_empty_str(query, "query", max_length=160).casefold()
        if not isinstance(exact_name, bool):
            raise ValidationError("exact_name must be a boolean.")
        matches = [
            stop
            for _, stop in self._stops_by_name
            if (stop.stop_name.casefold() == text if exact_name else text in stop.stop_name.casefold())
        ]
        matches.sort(key=lambda stop: (stop.stop_name.casefold(), stop.stop_id))
        return tuple(matches)

    def stop_ids(self) -> tuple[str, ...]:
        """Return indexed identifiers in ascending deterministic order."""
        return tuple(key for key, _ in self._stops_by_id)

    def get_route_info(self, route_id: str, *, mode_id: str | None = None) -> RouteInformation:
        """Return route information, explicitly reporting missing or ambiguous identifiers.

        ``COMPLETE_AVAILABLE`` means route metadata exists, supplied sequence data
        resolves all referenced stops, and both declared endpoint identifiers occur
        among supplied route records. Unprovided source records cannot be inferred.
        """
        identifier = validate_non_empty_str(route_id, "route_id", max_length=48)
        if mode_id is not None:
            mode_id = validate_choice(mode_id, "mode_id", MODE_IDS)
        matches = [route for route in self._routes if route.route_id == identifier and (mode_id is None or route.mode_id == mode_id)]
        if not matches:
            return RouteInformation("NOT_FOUND", None, {}, f"No route {identifier!r} matches the requested mode.")
        if len(matches) > 1:
            return RouteInformation("AMBIGUOUS", None, {}, f"Route identifier {identifier!r} matches multiple supplied routes; specify a unique identifier.")

        route = matches[0]
        identifier_collisions = sum(item.route_id == identifier for item in self._routes) > 1
        if identifier_collisions:
            # RouteStopRecord has no mode or route-revision key beyond route_id;
            # records cannot be safely attributed when caller input reuses an ID.
            return RouteInformation(
                "INCOMPLETE",
                route,
                {},
                "Route metadata is available, but route-stop records cannot be attributed "
                "because this route_id is shared by multiple supplied routes.",
            )

        entries_by_direction: dict[str, tuple[RouteStopEntry, ...]] = {}
        route_records: list[RouteStopRecord] = []
        for (record_route_id, direction), records in sorted(self._route_stops.items()):
            if record_route_id != identifier:
                continue
            entries = tuple(
                RouteStopEntry(record, self._stops_by_id.search(record.stop_id))
                for record in records
            )
            entries_by_direction[direction] = entries
            route_records.extend(records)
        endpoint_ids = {record.stop_id for record in route_records}
        complete = bool(route_records) and all(
            self._stops_by_id.search(record.stop_id) is not None for record in route_records
        ) and route.origin_stop_id in endpoint_ids and route.destination_stop_id in endpoint_ids
        if complete:
            return RouteInformation("COMPLETE_AVAILABLE", route, entries_by_direction, "All supplied route-stop records resolve and include both declared route endpoints; no omitted records are inferred.")
        detail = "Route metadata exists, but supplied route-stop information is absent, unresolved, or does not include both declared endpoints."
        return RouteInformation("INCOMPLETE", route, entries_by_direction, detail)

    def find_nearby_connections(
        self,
        stop_id: str,
        *,
        radius_m: float | int | Decimal = 500.0,
        mode_id: str | None = None,
    ) -> NearbyConnectionsResult:
        """Find other-mode stops within a straight-line radius, without asserting walkability."""
        origin = self.get_stop(stop_id)
        radius = self._validate_radius(radius_m)
        if mode_id is not None:
            mode_id = validate_choice(mode_id, "mode_id", MODE_IDS)
        origin_coords = _coordinate_pair(origin)
        if origin_coords is None:
            return NearbyConnectionsResult("UNAVAILABLE_MISSING_ORIGIN_COORDINATES", origin, radius, ())

        candidates: list[NearbyConnectionCandidate] = []
        for _, nearby in self._stops_by_id:
            if nearby.stop_id == origin.stop_id or nearby.mode_id == origin.mode_id:
                continue
            if mode_id is not None and nearby.mode_id != mode_id:
                continue
            nearby_coords = _coordinate_pair(nearby)
            if nearby_coords is None:
                continue
            distance = _haversine_m(origin_coords, nearby_coords)
            if distance <= radius:
                candidates.append(NearbyConnectionCandidate(origin, nearby, distance))
        candidates.sort(key=lambda item: (item.distance_m, item.nearby_stop.mode_id, item.nearby_stop.stop_id))
        return NearbyConnectionsResult("AVAILABLE", origin, radius, tuple(candidates))

    @staticmethod
    def _validate_radius(value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
            raise ValidationError("radius_m must be a finite non-negative number; booleans are rejected.")
        try:
            radius = float(value)
        except (OverflowError, ValueError) as exc:
            raise ValidationError("radius_m must be a finite non-negative number.") from exc
        if not math.isfinite(radius) or radius < 0.0:
            raise ValidationError("radius_m must be finite and greater than or equal to zero.")
        return radius


__all__ = [
    "RouteInfoStatus",
    "NearbyStatus",
    "RouteStopEntry",
    "RouteInformation",
    "NearbyConnectionCandidate",
    "NearbyConnectionsResult",
    "StopDirectory",
]
