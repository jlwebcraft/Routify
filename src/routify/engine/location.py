"""Location validation, Nominatim geocoding proxy, and nearby-stop candidate discovery.

Strictly separates:
- User-selected geographical location (coordinates + optional label).
- Nearby public transport stops (selected via Haversine pre-filter ONLY).
- Actual pedestrian access/egress distance (delegated to ``routify.engine.pedestrian``).

Nominatim Usage Policy compliance (https://operations.osmfoundation.org/policies/nominatim/):
- Explicit user-triggered searches only (NO search-as-you-type autocomplete).
- Identifying ``User-Agent`` header.
- Global minimum 1.05 s interval between outbound requests.
- Bounded in-memory cache to prevent repeated queries.
- Mandatory attribution: ``© OpenStreetMap contributors (ODbL v1.0)``.
"""
from __future__ import annotations

import json
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from routify.engine.directory import _coordinate_pair, _haversine_m
from routify.exceptions import ValidationError
from routify.models.transport import TransportStop

# Ahmedabad-Gandhinagar study area bounding box (matches Phase 1/2 OSM audits)
STUDY_LAT_MIN = 22.80
STUDY_LAT_MAX = 23.36
STUDY_LON_MIN = 72.24
STUDY_LON_MAX = 72.88

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_VIEWBOX = "72.24,23.36,72.88,22.80"  # left,top,right,bottom
DEFAULT_USER_AGENT = "Routify-Ahmedabad-Academic-Prototype/1.0 (https://github.com/jlwebcraft/Routify)"
OSM_ATTRIBUTION = "Map and geocoding data © OpenStreetMap contributors, ODbL v1.0"
GEOCODING_PROVENANCE = "osm_nominatim_geocoded"

_MAX_CACHE_ENTRIES = 256
_DEFAULT_MIN_INTERVAL_S = 1.05
_DEFAULT_CACHE_TTL_S = 3600.0


class GeocodingUnavailableError(RuntimeError):
    """Raised when the configured geocoding provider cannot be reached or fails."""


@dataclass(frozen=True)
class GeoLocation:
    """Validated geographical coordinate selected by a user (never a transport stop)."""

    latitude: float
    longitude: float
    label: str | None = None
    provenance: str = "user_selected_coordinates"

    def __post_init__(self) -> None:
        lat = validate_coord(self.latitude, "latitude", -90.0, 90.0)
        lon = validate_coord(self.longitude, "longitude", -180.0, 180.0)
        object.__setattr__(self, "latitude", lat)
        object.__setattr__(self, "longitude", lon)
        if self.label is not None:
            cleaned = str(self.label).strip()
            object.__setattr__(self, "label", cleaned[:200] if cleaned else None)

    @property
    def in_study_area(self) -> bool:
        return (
            STUDY_LAT_MIN <= self.latitude <= STUDY_LAT_MAX
            and STUDY_LON_MIN <= self.longitude <= STUDY_LON_MAX
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "latitude": round(self.latitude, 6),
            "longitude": round(self.longitude, 6),
            "label": self.label,
            "provenance": self.provenance,
            "in_study_area": self.in_study_area,
        }


@dataclass(frozen=True)
class GeocodedPlace:
    """Geocoded search result preserving OSM attribution and provenance."""

    display_name: str
    latitude: float
    longitude: float
    place_type: str
    provenance: str = GEOCODING_PROVENANCE

    def to_dict(self) -> dict[str, Any]:
        return {
            "display_name": self.display_name,
            "latitude": round(self.latitude, 6),
            "longitude": round(self.longitude, 6),
            "place_type": self.place_type,
            "provenance": self.provenance,
            "in_study_area": (
                STUDY_LAT_MIN <= self.latitude <= STUDY_LAT_MAX
                and STUDY_LON_MIN <= self.longitude <= STUDY_LON_MAX
            ),
        }


@dataclass(frozen=True)
class StopCandidate:
    """Candidate transport stop near a geographical location (Haversine pre-filter ONLY)."""

    stop: TransportStop
    straight_line_m: float

    @property
    def stop_id(self) -> str:
        return self.stop.stop_id


def validate_coord(value: object, field_name: str, minimum: float, maximum: float) -> float:
    """Validate a finite numeric coordinate (rejecting booleans, strings, NaN, Inf)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field_name} must be a finite number.")
    num = float(value)
    if not math.isfinite(num):
        raise ValidationError(f"{field_name} must be finite.")
    if num < minimum or num > maximum:
        raise ValidationError(f"{field_name} must be between {minimum} and {maximum}.")
    return num


def parse_geo_location(
    raw: Any,
    field_name: str,
    *,
    require_study_area: bool = True,
) -> GeoLocation:
    """Parse and validate a location payload dict with ``lat``/``lon`` (or ``latitude``/``longitude``)."""
    if not isinstance(raw, dict):
        raise ValidationError(f"{field_name} must be an object with latitude and longitude.")
    lat_val = raw.get("latitude", raw.get("lat"))
    lon_val = raw.get("longitude", raw.get("lon"))
    if lat_val is None or lon_val is None:
        raise ValidationError(f"{field_name} requires both latitude and longitude.")
    label_raw = raw.get("label")
    label = str(label_raw).strip() if isinstance(label_raw, str) and label_raw.strip() else None
    provenance_raw = raw.get("provenance")
    allowed_prov = {
        "user_selected_coordinates",
        "map_selected",
        "browser_geolocation",
        GEOCODING_PROVENANCE,
    }
    provenance = (
        provenance_raw
        if isinstance(provenance_raw, str) and provenance_raw in allowed_prov
        else "user_selected_coordinates"
    )
    loc = GeoLocation(latitude=lat_val, longitude=lon_val, label=label, provenance=provenance)
    if require_study_area and not loc.in_study_area:
        raise ValidationError(
            f"{field_name} ({loc.latitude:.5f}, {loc.longitude:.5f}) is outside the "
            f"Ahmedabad–Gandhinagar study area ({STUDY_LAT_MIN}–{STUDY_LAT_MAX}°N, "
            f"{STUDY_LON_MIN}–{STUDY_LON_MAX}°E)."
        )
    return loc


def find_nearby_stop_candidates(
    location: GeoLocation,
    stops: Iterable[TransportStop],
    *,
    max_straight_line_m: float = 1200.0,
    max_candidates: int = 5,
) -> list[StopCandidate]:
    """Select nearby candidate stops using Haversine straight-line distance strictly as a pre-filter.

    NOTE: The returned ``straight_line_m`` is NEVER a walking distance and MUST NOT
    be presented to commuters as pedestrian access/egress distance. Actual walking
    distances must be resolved separately via ``PedestrianRouter``.

    Prefers mode diversity (up to 1 closest stop per available transport mode first)
    before filling remaining candidate slots by nearest straight-line distance.
    """
    if max_straight_line_m <= 0 or max_candidates < 1:
        return []
    origin = (location.latitude, location.longitude)
    hits: list[StopCandidate] = []
    for stop in stops:
        pair = _coordinate_pair(stop)
        if pair is None:
            continue
        dist = _haversine_m(origin, pair)
        if dist <= max_straight_line_m:
            hits.append(StopCandidate(stop=stop, straight_line_m=dist))
    hits.sort(key=lambda c: (c.straight_line_m, c.stop.stop_id))
    if len(hits) <= max_candidates:
        return hits

    # Promote the closest stop per distinct mode first so AMTS/BRTS/Metro are fairly represented.
    selected: list[StopCandidate] = []
    seen_ids: set[str] = set()
    seen_modes: set[str] = set()
    for cand in hits:
        if cand.stop.mode_id not in seen_modes and len(selected) < max_candidates:
            selected.append(cand)
            seen_ids.add(cand.stop.stop_id)
            seen_modes.add(cand.stop.mode_id)
    for cand in hits:
        if len(selected) >= max_candidates:
            break
        if cand.stop.stop_id not in seen_ids:
            selected.append(cand)
            seen_ids.add(cand.stop.stop_id)
    selected.sort(key=lambda c: (c.straight_line_m, c.stop.stop_id))
    return selected


def _default_nominatim_fetch(url: str, headers: dict[str, str], timeout_s: float) -> list[dict[str, Any]]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GeocodingUnavailableError(f"Geocoding request failed: {type(exc).__name__}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GeocodingUnavailableError("Geocoding provider returned invalid JSON.") from exc
    if not isinstance(payload, list):
        raise GeocodingUnavailableError("Geocoding provider returned an unexpected response shape.")
    return payload


class NominatimGeocoder:
    """Rate-limited, cached OpenStreetMap Nominatim geocoding client."""

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        min_interval_s: float = _DEFAULT_MIN_INTERVAL_S,
        cache_ttl_s: float = _DEFAULT_CACHE_TTL_S,
        timeout_s: float = 8.0,
        fetch_fn: Callable[[str, dict[str, str], float], list[dict[str, Any]]] | None = None,
        clock_fn: Callable[[], float] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self._user_agent = user_agent
        self._min_interval_s = max(0.0, float(min_interval_s))
        self._cache_ttl_s = max(0.0, float(cache_ttl_s))
        self._timeout_s = max(1.0, float(timeout_s))
        self._fetch = _default_nominatim_fetch if fetch_fn is None else fetch_fn
        self._clock = time.monotonic if clock_fn is None else clock_fn
        self._sleep = time.sleep if sleep_fn is None else sleep_fn
        self._lock = threading.Lock()
        self._last_request_ts: float = 0.0
        self._cache: OrderedDict[tuple[str, int], tuple[float, list[GeocodedPlace]]] = OrderedDict()

    def search(self, query: str, *, limit: int = 5) -> tuple[list[GeocodedPlace], bool]:
        """Run an explicit user-triggered place/address search in Ahmedabad–Gandhinagar.

        Returns ``(places, from_cache)``. Raises ``ValidationError`` for empty/short
        queries and ``GeocodingUnavailableError`` on provider outages/errors.
        """
        if not isinstance(query, str):
            raise ValidationError("q must be a string.")
        cleaned = " ".join(query.strip().split())
        if len(cleaned) < 2:
            raise ValidationError("Search query must be at least 2 characters.")
        if len(cleaned) > 120:
            raise ValidationError("Search query must be 120 characters or fewer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 6):
            raise ValidationError("limit must be an integer between 1 and 6.")

        cache_key = (cleaned.lower(), limit)
        now = self._clock()
        with self._lock:
            cached = self._cache.get(cache_key)
            if cached is not None and (now - cached[0]) <= self._cache_ttl_s:
                self._cache.move_to_end(cache_key)
                return list(cached[1]), True

            wait = self._min_interval_s - (now - self._last_request_ts)
            if self._last_request_ts > 0.0 and wait > 0.0:
                self._sleep(wait)
            self._last_request_ts = self._clock()

        params = urllib.parse.urlencode(
            {
                "format": "jsonv2",
                "q": cleaned,
                "limit": str(limit),
                "countrycodes": "in",
                "viewbox": NOMINATIM_VIEWBOX,
                "bounded": "1",
                "addressdetails": "0",
            }
        )
        url = f"{NOMINATIM_SEARCH_URL}?{params}"
        headers = {
            "User-Agent": self._user_agent,
            "Accept": "application/json",
            "Accept-Language": "en",
        }
        raw_items = self._fetch(url, headers, self._timeout_s)
        places: list[GeocodedPlace] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            try:
                lat = float(item["lat"])
                lon = float(item["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            if not (math.isfinite(lat) and math.isfinite(lon)):
                continue
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                continue
            display_name = str(item.get("display_name") or "").strip()
            if not display_name:
                continue
            place_type = str(item.get("type") or item.get("category") or "place").strip()
            places.append(
                GeocodedPlace(
                    display_name=display_name,
                    latitude=lat,
                    longitude=lon,
                    place_type=place_type,
                )
            )
            if len(places) >= limit:
                break

        with self._lock:
            self._cache[cache_key] = (self._clock(), list(places))
            self._cache.move_to_end(cache_key)
            while len(self._cache) > _MAX_CACHE_ENTRIES:
                self._cache.popitem(last=False)

        return places, False


__all__ = [
    "STUDY_LAT_MIN",
    "STUDY_LAT_MAX",
    "STUDY_LON_MIN",
    "STUDY_LON_MAX",
    "OSM_ATTRIBUTION",
    "GEOCODING_PROVENANCE",
    "GeocodingUnavailableError",
    "GeoLocation",
    "GeocodedPlace",
    "StopCandidate",
    "validate_coord",
    "parse_geo_location",
    "find_nearby_stop_candidates",
    "NominatimGeocoder",
]
