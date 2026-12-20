"""Provenance-preserving pedestrian routing for location-based journey planning.

Provider hierarchy (NEVER substitutes straight-line Haversine distance or 0 m):
1. **Primary:** Valhalla FOSSGIS pedestrian matrix (``costing="pedestrian"``) —
   real OSM street/footway routing network with rate-limiting and caching.
   Walking *duration* is computed strictly through Routify's authoritative
   ``calculate_walking_duration(distance_m=..., walking_speed_kmh=4.5)``.
2. **Secondary local fallback:** Bundled OSM footway graph
   (``data/processed/osm/osm_walking_nodes.csv`` and ``osm_walking_edges.csv``)
   using exact Dijkstra on connected components with ``<= 150 m`` snap limit.
   (Note: local extract has 1,049 disconnected components and excludes arterial
   roads, so many pairs honestly remain ``UNAVAILABLE`` when offline.)
3. **Unavailable:** Explicit ``status="UNAVAILABLE"``, ``distance_m=None``,
   ``duration_min=None``. Never reports ``0`` metres or Haversine as walking distance.

Also provides ``load_validated_interchanges()`` which enforces the Phase 2
eligibility contract strictly: only the 4 ``VALIDATED_NETWORK_PATH`` rows with
``routing_eligible="true"`` are returned. All 5 ``REQUIRES_REVIEW`` and
6 ``HAVERSINE_FALLBACK_ESTIMATE`` rows remain excluded.
"""
from __future__ import annotations

import csv
import json
import math
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from heapq import heappop, heappush
from pathlib import Path
from typing import Any

from routify.config import PROJECT_ROOT
from routify.engine.calculators import DEFAULT_WALKING_SPEED_KMPH, calculate_walking_duration
from routify.engine.directory import _haversine_m

VALHALLA_MATRIX_URL = "https://valhalla1.openstreetmap.de/sources_to_targets"
DEFAULT_USER_AGENT = "Routify-Ahmedabad-Academic-Prototype/1.0 (https://github.com/jlwebcraft/Routify)"
DEFAULT_OSM_NODES_CSV = PROJECT_ROOT / "data" / "processed" / "osm" / "osm_walking_nodes.csv"
DEFAULT_OSM_EDGES_CSV = PROJECT_ROOT / "data" / "processed" / "osm" / "osm_walking_edges.csv"
DEFAULT_INTERCHANGES_CSV = PROJECT_ROOT / "data" / "processed" / "interchange" / "validated_interchanges.csv"

PROVENANCE_VALHALLA = "osm_valhalla_pedestrian"
PROVENANCE_LOCAL_OSM = "osm_local_footway_network"
PROVENANCE_UNAVAILABLE = "pedestrian_path_unavailable"
PROVENANCE_SAME_STOP = "same_stop_no_walk"

_MAX_CACHE_ENTRIES = 512
_LOCAL_SNAP_MAX_M = 150.0
_LOCAL_MAX_WALK_M = 2500.0
_DEFAULT_MIN_INTERVAL_S = 1.0


@dataclass(frozen=True)
class PedestrianWalkResult:
    """Result of resolving a genuine pedestrian access, egress, or transfer path."""

    status: str  # "AVAILABLE" | "UNAVAILABLE"
    distance_m: float | None
    duration_min: float | None
    walking_speed_kmh: float
    provenance: str
    reason: str | None = None
    snap_overhead_m: float | None = None
    provider_time_min: float | None = None

    @property
    def is_available(self) -> bool:
        return self.status == "AVAILABLE" and self.distance_m is not None and self.duration_min is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "distance_m": None if self.distance_m is None else round(self.distance_m, 1),
            "duration_min": None if self.duration_min is None else round(self.duration_min, 2),
            "walking_speed_kmh": self.walking_speed_kmh,
            "duration_method": "routify_distance_over_speed_4_5_kmph" if self.is_available else "unavailable",
            "provenance": self.provenance,
            "reason": self.reason,
            "snap_overhead_m": None if self.snap_overhead_m is None else round(self.snap_overhead_m, 1),
            "provider_time_min_info_only": None if self.provider_time_min is None else round(self.provider_time_min, 2),
        }


@dataclass(frozen=True)
class ValidatedInterchangePath:
    """One Phase 2 approved OSM interchange path (strictly ``routing_eligible=true``)."""

    origin_stop_id: str
    origin_stop_name: str
    origin_mode: str
    destination_stop_id: str
    destination_stop_name: str
    destination_mode: str
    destination_record_type: str
    distance_m: float
    haversine_m: float
    measurement_method: str
    validation_status: str
    routing_eligible: bool
    source_record_id: str


def unavailable_walk(reason: str, walking_speed_kmh: float = DEFAULT_WALKING_SPEED_KMPH) -> PedestrianWalkResult:
    """Construct an explicit unavailable pedestrian walk (never 0 m)."""
    return PedestrianWalkResult(
        status="UNAVAILABLE",
        distance_m=None,
        duration_min=None,
        walking_speed_kmh=walking_speed_kmh,
        provenance=PROVENANCE_UNAVAILABLE,
        reason=reason,
    )


def _walk_from_network_distance(
    distance_m: float,
    *,
    provenance: str,
    walking_speed_kmh: float = DEFAULT_WALKING_SPEED_KMPH,
    snap_overhead_m: float | None = None,
    provider_time_min: float | None = None,
) -> PedestrianWalkResult:
    if not math.isfinite(distance_m) or distance_m < 0.0:
        return unavailable_walk("invalid_network_distance", walking_speed_kmh)
    dur_res = calculate_walking_duration(distance_m=distance_m, walking_speed_kmh=walking_speed_kmh)
    if dur_res.duration_minutes is None:
        return unavailable_walk("duration_calculation_unavailable", walking_speed_kmh)
    return PedestrianWalkResult(
        status="AVAILABLE",
        distance_m=distance_m,
        duration_min=dur_res.duration_minutes,
        walking_speed_kmh=walking_speed_kmh,
        provenance=provenance,
        snap_overhead_m=snap_overhead_m,
        provider_time_min=provider_time_min,
    )


def load_validated_interchanges(
    csv_path: Path | None = None,
) -> tuple[list[ValidatedInterchangePath], list[dict[str, str]]]:
    """Load Phase 2 interchange records strictly enforcing existing eligibility rules.

    Returns ``(eligible_paths, rejected_records)``.
    Only rows with ``routing_eligible == "true"`` AND
    ``validation_status == "VALIDATED_NETWORK_PATH"`` are placed in ``eligible_paths``.
    """
    path = DEFAULT_INTERCHANGES_CSV if csv_path is None else Path(csv_path)
    if not path.is_file():
        return [], []
    eligible: list[ValidatedInterchangePath] = []
    rejected: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            is_elig = str(row.get("routing_eligible") or "").strip().lower() == "true"
            status = str(row.get("validation_status") or "").strip()
            if is_elig and status == "VALIDATED_NETWORK_PATH":
                try:
                    osm_m = float(row["recalculated_osm_network_m"])
                    hav_m = float(row["recalculated_haversine_m"])
                except (KeyError, TypeError, ValueError):
                    rejected.append(dict(row))
                    continue
                if not (math.isfinite(osm_m) and osm_m >= 0.0 and math.isfinite(hav_m) and hav_m >= 0.0):
                    rejected.append(dict(row))
                    continue
                eligible.append(
                    ValidatedInterchangePath(
                        origin_stop_id=row["origin_stop_id"].strip(),
                        origin_stop_name=row["origin_stop_name"].strip(),
                        origin_mode=row["origin_mode"].strip(),
                        destination_stop_id=row["destination_stop_id"].strip(),
                        destination_stop_name=row["destination_stop_name"].strip(),
                        destination_mode=row["destination_mode"].strip(),
                        destination_record_type=row["destination_record_type"].strip(),
                        distance_m=osm_m,
                        haversine_m=hav_m,
                        measurement_method=row["distance_measurement_method"].strip(),
                        validation_status=status,
                        routing_eligible=True,
                        source_record_id=row["source_record_id"].strip(),
                    )
                )
            else:
                rejected.append(dict(row))
    return eligible, rejected


class LocalOsmWalkingGraph:
    """Pure-Python Dijkstra router over Routify's cleaned local OSM footway subset.

    Never fabricates straight-line distances: returns ``UNAVAILABLE`` when either
    point cannot snap within ``snap_max_m`` or when nodes lie in disconnected components.
    """

    def __init__(
        self,
        nodes_csv: Path | None = None,
        edges_csv: Path | None = None,
        *,
        snap_max_m: float = _LOCAL_SNAP_MAX_M,
        max_graph_walk_m: float = _LOCAL_MAX_WALK_M,
    ) -> None:
        self._nodes_csv = DEFAULT_OSM_NODES_CSV if nodes_csv is None else Path(nodes_csv)
        self._edges_csv = DEFAULT_OSM_EDGES_CSV if edges_csv is None else Path(edges_csv)
        self._snap_max_m = snap_max_m
        self._max_graph_walk_m = max_graph_walk_m
        self._loaded = False
        self._lock = threading.Lock()
        self._nodes: dict[int, tuple[float, float]] = {}
        self._adj: dict[int, list[tuple[int, float]]] = {}
        self._grid: dict[tuple[int, int], list[int]] = {}
        self._load_error: str | None = None

    def _grid_cell(self, lat: float, lon: float) -> tuple[int, int]:
        # ~220 m buckets for fast O(1) neighbourhood lookup
        return (int(math.floor(lat / 0.002)), int(math.floor(lon / 0.002)))

    def ensure_loaded(self) -> bool:
        if self._loaded:
            return self._load_error is None
        with self._lock:
            if self._loaded:
                return self._load_error is None
            if not self._nodes_csv.is_file() or not self._edges_csv.is_file():
                self._load_error = "local_osm_files_missing"
                self._loaded = True
                return False
            nodes: dict[int, tuple[float, float]] = {}
            grid: dict[tuple[int, int], list[int]] = defaultdict(list)
            try:
                with self._nodes_csv.open("r", encoding="utf-8", newline="") as handle:
                    for row in csv.DictReader(handle):
                        nid = int(row["node_id"])
                        lat = float(row["latitude"])
                        lon = float(row["longitude"])
                        if not (math.isfinite(lat) and math.isfinite(lon)):
                            continue
                        nodes[nid] = (lat, lon)
                        grid[self._grid_cell(lat, lon)].append(nid)
                adj: dict[int, list[tuple[int, float]]] = defaultdict(list)
                with self._edges_csv.open("r", encoding="utf-8", newline="") as handle:
                    for row in csv.DictReader(handle):
                        u = int(row["u_node_id"])
                        v = int(row["v_node_id"])
                        length_m = float(row["length_m"])
                        if u not in nodes or v not in nodes or not math.isfinite(length_m) or length_m < 0.0:
                            continue
                        adj[u].append((v, length_m))
                        adj[v].append((u, length_m))
            except (OSError, KeyError, TypeError, ValueError) as exc:
                self._load_error = f"local_osm_load_error:{type(exc).__name__}"
                self._loaded = True
                return False

            self._nodes = nodes
            self._adj = dict(adj)
            self._grid = dict(grid)
            self._loaded = True
            return True

    def _nearest_snaps(self, lat: float, lon: float, k: int = 3) -> list[tuple[float, int]]:
        cy, cx = self._grid_cell(lat, lon)
        hits: list[tuple[float, int]] = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for nid in self._grid.get((cy + dy, cx + dx), ()):
                    nlat, nlon = self._nodes[nid]
                    d = _haversine_m((lat, lon), (nlat, nlon))
                    if d <= self._snap_max_m:
                        hits.append((d, nid))
        hits.sort()
        return hits[:k]

    def shortest_walk(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        *,
        walking_speed_kmh: float = DEFAULT_WALKING_SPEED_KMPH,
    ) -> PedestrianWalkResult:
        if not self.ensure_loaded():
            return unavailable_walk(self._load_error or "local_osm_unavailable", walking_speed_kmh)
        snaps1 = self._nearest_snaps(origin[0], origin[1])
        snaps2 = self._nearest_snaps(destination[0], destination[1])
        if not snaps1 or not snaps2:
            return unavailable_walk("local_osm_no_node_within_snap_radius", walking_speed_kmh)

        best_total: float | None = None
        best_snap = 0.0
        target_map = {nid: d for d, nid in snaps2}
        for d_orig, n_orig in snaps1:
            pq: list[tuple[float, int]] = [(0.0, n_orig)]
            dist: dict[int, float] = {n_orig: 0.0}
            while pq:
                cd, u = heappop(pq)
                if cd > self._max_graph_walk_m:
                    break
                if u in target_map:
                    total = d_orig + cd + target_map[u]
                    if best_total is None or total < best_total:
                        best_total = total
                        best_snap = d_orig + target_map[u]
                    break
                if cd > dist.get(u, math.inf):
                    continue
                for v, w in self._adj.get(u, ()):
                    nd = cd + w
                    if nd < dist.get(v, math.inf) and nd <= self._max_graph_walk_m:
                        dist[v] = nd
                        heappush(pq, (nd, v))

        if best_total is None:
            return unavailable_walk("local_osm_disconnected_components", walking_speed_kmh)
        return _walk_from_network_distance(
            best_total,
            provenance=PROVENANCE_LOCAL_OSM,
            walking_speed_kmh=walking_speed_kmh,
            snap_overhead_m=best_snap,
        )


def _default_valhalla_post(url: str, body: dict[str, Any], headers: dict[str, str], timeout_s: float) -> dict[str, Any]:
    encoded = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=encoded, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Valhalla request failed: {type(exc).__name__}") from exc
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise RuntimeError("Valhalla returned unexpected JSON shape.")
    return data


def _round_coord_key(pt: tuple[float, float]) -> tuple[float, float]:
    # 5 decimal places ≈ 1.1 m precision for cache stability
    return (round(pt[0], 5), round(pt[1], 5))


class PedestrianRouter:
    """Resolve real pedestrian access/egress matrices with caching and honest fallbacks."""

    def __init__(
        self,
        *,
        local_graph: LocalOsmWalkingGraph | None = None,
        enable_valhalla: bool = True,
        valhalla_url: str = VALHALLA_MATRIX_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        min_interval_s: float = _DEFAULT_MIN_INTERVAL_S,
        timeout_s: float = 8.0,
        post_fn: Callable[[str, dict[str, Any], dict[str, str], float], dict[str, Any]] | None = None,
        clock_fn: Callable[[], float] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self._local = LocalOsmWalkingGraph() if local_graph is None else local_graph
        self._enable_valhalla = enable_valhalla
        self._valhalla_url = valhalla_url
        self._user_agent = user_agent
        self._min_interval_s = max(0.0, float(min_interval_s))
        self._timeout_s = max(1.0, float(timeout_s))
        self._post = _default_valhalla_post if post_fn is None else post_fn
        self._clock = time.monotonic if clock_fn is None else clock_fn
        self._sleep = time.sleep if sleep_fn is None else sleep_fn
        self._lock = threading.Lock()
        self._last_request_ts = 0.0
        self._cache: OrderedDict[tuple[tuple[float, float], tuple[float, float]], PedestrianWalkResult] = OrderedDict()

    def _get_cached(self, src: tuple[float, float], dst: tuple[float, float]) -> PedestrianWalkResult | None:
        key = (_round_coord_key(src), _round_coord_key(dst))
        with self._lock:
            res = self._cache.get(key)
            if res is not None:
                self._cache.move_to_end(key)
            return res

    def _put_cached(self, src: tuple[float, float], dst: tuple[float, float], result: PedestrianWalkResult) -> None:
        key = (_round_coord_key(src), _round_coord_key(dst))
        with self._lock:
            self._cache[key] = result
            self._cache.move_to_end(key)
            while len(self._cache) > _MAX_CACHE_ENTRIES:
                self._cache.popitem(last=False)

    def _call_valhalla_matrix(
        self,
        sources: Sequence[tuple[float, float]],
        targets: Sequence[tuple[float, float]],
        walking_speed_kmh: float,
    ) -> list[list[PedestrianWalkResult]] | None:
        if not self._enable_valhalla or not sources or not targets:
            return None
        with self._lock:
            now = self._clock()
            wait = self._min_interval_s - (now - self._last_request_ts)
            if self._last_request_ts > 0.0 and wait > 0.0:
                self._sleep(wait)
            self._last_request_ts = self._clock()

        body = {
            "sources": [{"lat": s[0], "lon": s[1]} for s in sources],
            "targets": [{"lat": t[0], "lon": t[1]} for t in targets],
            "costing": "pedestrian",
            "units": "km",
        }
        headers = {
            "User-Agent": self._user_agent,
            "Content-Type": "application/json",
            "X-Client-Id": "routify-academic-prototype",
        }
        try:
            payload = self._post(self._valhalla_url, body, headers, self._timeout_s)
        except Exception:
            return None
        matrix = payload.get("sources_to_targets")
        if not isinstance(matrix, list) or len(matrix) != len(sources):
            return None

        results: list[list[PedestrianWalkResult]] = []
        for i, row in enumerate(matrix):
            if not isinstance(row, list) or len(row) != len(targets):
                return None
            out_row: list[PedestrianWalkResult] = []
            for j, cell in enumerate(row):
                if not isinstance(cell, dict):
                    out_row.append(unavailable_walk("valhalla_cell_missing", walking_speed_kmh))
                    continue
                dist_km = cell.get("distance")
                time_s = cell.get("time")
                if dist_km is None or isinstance(dist_km, bool) or not isinstance(dist_km, (int, float)):
                    out_row.append(unavailable_walk("valhalla_no_pedestrian_path", walking_speed_kmh))
                    continue
                dist_m = float(dist_km) * 1000.0
                if not math.isfinite(dist_m) or dist_m < 0.0:
                    out_row.append(unavailable_walk("valhalla_invalid_distance", walking_speed_kmh))
                    continue
                provider_min = (
                    float(time_s) / 60.0
                    if isinstance(time_s, (int, float)) and not isinstance(time_s, bool) and math.isfinite(float(time_s))
                    else None
                )
                walk_res = _walk_from_network_distance(
                    dist_m,
                    provenance=PROVENANCE_VALHALLA,
                    walking_speed_kmh=walking_speed_kmh,
                    provider_time_min=provider_min,
                )
                out_row.append(walk_res)
                self._put_cached(sources[i], targets[j], walk_res)
            results.append(out_row)
        return results

    def one_to_many(
        self,
        origin: tuple[float, float],
        targets: Sequence[tuple[float, float]],
        *,
        walking_speed_kmh: float = DEFAULT_WALKING_SPEED_KMPH,
    ) -> list[PedestrianWalkResult]:
        """Resolve walking distance from one origin coordinate to multiple target coordinates."""
        if not targets:
            return []
        results: list[PedestrianWalkResult | None] = [self._get_cached(origin, t) for t in targets]
        missing_idx = [i for i, r in enumerate(results) if r is None]
        if missing_idx:
            missing_targets = [targets[i] for i in missing_idx]
            matrix = self._call_valhalla_matrix([origin], missing_targets, walking_speed_kmh)
            if matrix is not None:
                for pos, idx in enumerate(missing_idx):
                    results[idx] = matrix[0][pos]
            else:
                for idx in missing_idx:
                    fallback = self._local.shortest_walk(
                        origin, targets[idx], walking_speed_kmh=walking_speed_kmh
                    )
                    results[idx] = fallback
                    if fallback.is_available:
                        self._put_cached(origin, targets[idx], fallback)
        return [
            unavailable_walk("pedestrian_resolution_failed", walking_speed_kmh) if r is None else r
            for r in results
        ]

    def many_to_one(
        self,
        sources: Sequence[tuple[float, float]],
        destination: tuple[float, float],
        *,
        walking_speed_kmh: float = DEFAULT_WALKING_SPEED_KMPH,
    ) -> list[PedestrianWalkResult]:
        """Resolve walking distance from multiple source coordinates to one destination coordinate."""
        if not sources:
            return []
        results: list[PedestrianWalkResult | None] = [self._get_cached(s, destination) for s in sources]
        missing_idx = [i for i, r in enumerate(results) if r is None]
        if missing_idx:
            missing_sources = [sources[i] for i in missing_idx]
            matrix = self._call_valhalla_matrix(missing_sources, [destination], walking_speed_kmh)
            if matrix is not None:
                for pos, idx in enumerate(missing_idx):
                    results[idx] = matrix[pos][0]
            else:
                for idx in missing_idx:
                    fallback = self._local.shortest_walk(
                        sources[idx], destination, walking_speed_kmh=walking_speed_kmh
                    )
                    results[idx] = fallback
                    if fallback.is_available:
                        self._put_cached(sources[idx], destination, fallback)
        return [
            unavailable_walk("pedestrian_resolution_failed", walking_speed_kmh) if r is None else r
            for r in results
        ]


__all__ = [
    "VALHALLA_MATRIX_URL",
    "PROVENANCE_VALHALLA",
    "PROVENANCE_LOCAL_OSM",
    "PROVENANCE_UNAVAILABLE",
    "PROVENANCE_SAME_STOP",
    "PedestrianWalkResult",
    "ValidatedInterchangePath",
    "unavailable_walk",
    "load_validated_interchanges",
    "LocalOsmWalkingGraph",
    "PedestrianRouter",
]
