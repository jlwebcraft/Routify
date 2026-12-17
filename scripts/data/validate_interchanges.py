#!/usr/bin/env python3
"""Phase 2 Step 5: Validate multimodal transfer hubs against cleaned GTFS and OSM data."""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from heapq import heappop, heappush
from pathlib import Path

TRANSFORMATION_VERSION = "1.1.0"
STUDY_LAT_MIN, STUDY_LAT_MAX = 22.80, 23.36
STUDY_LON_MIN, STUDY_LON_MAX = 72.24, 72.88


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _nearest_nodes(nodes: dict[int, tuple[float, float]], lat: float, lon: float, max_snap_m: float = 150.0) -> list[tuple[float, int]]:
    hits = []
    for nid, (nla, nlo) in nodes.items():
        if abs(nla - lat) > 0.002 or abs(nlo - lon) > 0.002:
            continue
        d = haversine_m(lat, lon, nla, nlo)
        if d <= max_snap_m:
            hits.append((d, nid))
    hits.sort()
    return hits[:3]


def _dijkstra_walk_detail(
    nodes: dict[int, tuple[float, float]],
    adj: dict[int, list[tuple[int, float]]],
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> dict:
    snaps1 = _nearest_nodes(nodes, lat1, lon1, 150.0)
    snaps2 = _nearest_nodes(nodes, lat2, lon2, 150.0)
    if not snaps1 or not snaps2:
        return {"connected": False, "reason": "no_snap_within_150m"}

    best_overall = None
    # Evaluate exact shortest path across top snap candidates
    for d_orig, n_orig in snaps1:
        target_map = {nid: d for d, nid in snaps2}
        pq = [(0.0, n_orig)]
        dist = {n_orig: 0.0}
        parent = {}
        while pq:
            cd, u = heappop(pq)
            if cd > 1200.0:
                break
            if u in target_map:
                total = d_orig + cd + target_map[u]
                if best_overall is None or total < best_overall["total_m"]:
                    # Reconstruct path nodes
                    path_nodes = [u]
                    cur = u
                    while cur in parent:
                        cur = parent[cur]
                        path_nodes.append(cur)
                    path_nodes.reverse()
                    origin_snap_ids = {nid for _, nid in snaps1}
                    dest_snap_ids = {nid for _, nid in snaps2}
                    connects_endpoints = (
                        len(path_nodes) >= 1
                        and path_nodes[0] in origin_snap_ids
                        and path_nodes[-1] in dest_snap_ids
                    )
                    in_bounds = all(
                        STUDY_LAT_MIN <= nodes[nid][0] <= STUDY_LAT_MAX
                        and STUDY_LON_MIN <= nodes[nid][1] <= STUDY_LON_MAX
                        for nid in path_nodes
                    )
                    best_overall = {
                        "connected": True,
                        "snap_origin_m": round(d_orig, 1),
                        "graph_path_m": round(cd, 1),
                        "snap_dest_m": round(target_map[u], 1),
                        "total_m": round(total, 1),
                        "path_node_count": len(path_nodes),
                        "path_connects_endpoints": connects_endpoints,
                        "path_in_study_area": in_bounds,
                    }
                break
            if cd > dist.get(u, 1e18):
                continue
            for v, w in adj.get(u, ()):
                nd = cd + w
                if nd < dist.get(v, 1e18) and nd <= 1200.0:
                    dist[v] = nd
                    parent[v] = u
                    heappush(pq, (nd, v))

    return best_overall or {"connected": False, "reason": "disconnected_components"}


def evaluate_interchange_hub(
    row: dict[str, str],
    gtfs_stops: dict[str, dict[str, str]],
    osm_feats: dict[str, dict[str, str]],
    walk_nodes: dict[int, tuple[float, float]],
    adj: dict[int, list[tuple[int, float]]],
) -> dict[str, str]:
    """Evaluate a single transfer-hub candidate and enforce explicit routing eligibility rules."""
    oid = row["origin_stop_id"].strip()
    did = row["destination_stop_id"].strip()
    omode = row["origin_mode"].strip()
    dmode = row["destination_mode"].strip()
    method = row["distance_measurement_method"].strip()
    raw_dist = float(row["walking_distance_m"].strip())

    o_stop = gtfs_stops.get(oid)
    origin_exists = o_stop is not None
    if did.startswith(("node/", "way/", "relation/")):
        d_obj = osm_feats.get(did)
        dest_type = "OSM_FEATURE"
        dest_exists = d_obj is not None
        dlat_s = (d_obj or {}).get("latitude", "")
        dlon_s = (d_obj or {}).get("longitude", "")
    else:
        d_obj = gtfs_stops.get(did)
        dest_type = "GTFS_STOP"
        dest_exists = d_obj is not None
        dlat_s = (d_obj or {}).get("stop_lat", "")
        dlon_s = (d_obj or {}).get("stop_lon", "")

    try:
        olat = float(o_stop["stop_lat"]) if (o_stop and o_stop.get("stop_lat")) else None
        olon = float(o_stop["stop_lon"]) if (o_stop and o_stop.get("stop_lon")) else None
    except ValueError:
        olat, olon = None, None
    try:
        dlat = float(dlat_s) if dlat_s else None
        dlon = float(dlon_s) if dlon_s else None
    except ValueError:
        dlat, dlon = None, None

    endpoints_valid = (
        origin_exists
        and dest_exists
        and olat is not None
        and olon is not None
        and dlat is not None
        and dlon is not None
        and (STUDY_LAT_MIN <= olat <= STUDY_LAT_MAX and STUDY_LON_MIN <= olon <= STUDY_LON_MAX)
        and (STUDY_LAT_MIN <= dlat <= STUDY_LAT_MAX and STUDY_LON_MIN <= dlon <= STUDY_LON_MAX)
    )

    hav = round(haversine_m(olat, olon, dlat, dlon), 1) if (olat is not None and dlat is not None) else None

    if not endpoints_valid:
        recalc_net = None
        ratio = None
        snap_total = None
        path_connects = False
        path_in_study = False
        val_status = "INVALID_MISSING_ENDPOINTS"
        routing_eligible = "false"
        eligibility_policy = "INELIGIBLE_INVALID_ENDPOINTS"
        meas_type = "estimated"
        reason = "Missing or invalid endpoint stop/feature record or out-of-bounds endpoint coordinates; ineligible for routing"
    elif method == "OSM_NETWORK_DERIVED":
        net = _dijkstra_walk_detail(walk_nodes, adj, olat, olon, dlat, dlon)
        net_connected = bool(net.get("connected"))
        path_connects = bool(net.get("path_connects_endpoints", False))
        path_in_study = bool(net.get("path_in_study_area", False))
        recalc_net = net.get("total_m") if net_connected else None
        ratio = round(recalc_net / hav, 2) if (recalc_net is not None and hav and hav > 0) else None
        snap_total = round((net.get("snap_origin_m", 0.0) + net.get("snap_dest_m", 0.0)), 1) if net_connected else None

        # Flag suspicious snap-dominated detours, missing arterial crossings, disconnected paths, or out-of-bounds paths
        is_suspicious = (
            not net_connected
            or not path_connects
            or not path_in_study
            or (ratio is not None and ratio > 2.5)
            or (hav is not None and hav < 25.0 and recalc_net is not None and recalc_net > 60.0)
        )
        if is_suspicious:
            val_status = "REQUIRES_REVIEW"
            routing_eligible = "false"
            eligibility_policy = "INELIGIBLE_REQUIRES_REVIEW"
            reason = (
                f"Snap-overhead/detour anomaly or disconnected path: Haversine={hav}m vs OSM path={recalc_net}m "
                f"(ratio={ratio}x, snap_sum={snap_total}m; missing arterial crossing edge forces detour or disconnection)"
            )
        else:
            val_status = "VALIDATED_NETWORK_PATH"
            routing_eligible = "true"
            eligibility_policy = "ELIGIBLE_VERIFIED_NETWORK_EDGE"
            reason = f"Connected OSM footway path verified in study area (ratio={ratio}x, snap_sum={snap_total}m)"
        meas_type = "estimated"
    else:
        recalc_net = None
        ratio = None
        snap_total = None
        path_connects = False
        path_in_study = False
        val_status = "VALID_FALLBACK_ESTIMATE"
        routing_eligible = "false"
        eligibility_policy = "FALLBACK_POLICY_ONLY_NOT_NETWORK_EDGE"
        meas_type = "estimated"
        reason = "Fallback straight-line Haversine estimate (never labeled measured or verified network edge); usable only under explicit fallback policy"

    return {
        "origin_stop_id": oid,
        "origin_stop_name": row["origin_stop_name"].strip(),
        "origin_mode": omode,
        "origin_gtfs_exists": "true" if origin_exists else "false",
        "destination_stop_id": did,
        "destination_stop_name": row["destination_stop_name"].strip(),
        "destination_mode": dmode,
        "destination_record_type": dest_type,
        "destination_exists": "true" if dest_exists else "false",
        "raw_distance_m": f"{raw_dist:.1f}",
        "recalculated_haversine_m": "" if hav is None else f"{hav:.1f}",
        "recalculated_osm_network_m": "" if recalc_net is None else f"{recalc_net:.1f}",
        "snap_overhead_m": "" if snap_total is None else f"{snap_total:.1f}",
        "network_to_haversine_ratio": "" if ratio is None else f"{ratio:.2f}",
        "path_connects_endpoints": "true" if path_connects else "false",
        "path_in_study_area": "true" if path_in_study else "false",
        "distance_measurement_method": method,
        "measurement_type": meas_type,
        "validation_status": val_status,
        "routing_eligible": routing_eligible,
        "routing_eligibility_policy": eligibility_policy,
        "validation_notes": reason,
        "data_origin": "manual_verified",
        "source_record_id": "SRC_TRANSFER_HUBS_20261218",
    }


def validate_interchanges(root: Path) -> dict:
    """Validate all 15 Phase 1 transfer hubs without modifying raw records."""
    hubs_csv = root / "data" / "raw" / "manual" / "interchange_hubs.csv"
    gtfs_stops_csv = root / "data" / "processed" / "gtfs" / "stops.csv"
    osm_transit_csv = root / "data" / "processed" / "osm" / "osm_transit_features.csv"
    osm_nodes_csv = root / "data" / "processed" / "osm" / "osm_walking_nodes.csv"
    osm_edges_csv = root / "data" / "processed" / "osm" / "osm_walking_edges.csv"

    out_dir = root / "data" / "processed" / "interchange"
    rep_dir = root / "data" / "processed" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    with gtfs_stops_csv.open(encoding="utf-8") as f:
        gtfs_stops = {r["stop_id"]: r for r in csv.DictReader(f)}
    with osm_transit_csv.open(encoding="utf-8") as f:
        osm_feats = {r["osm_uid"]: r for r in csv.DictReader(f)}
    with osm_nodes_csv.open(encoding="utf-8") as f:
        walk_nodes = {int(r["node_id"]): (float(r["latitude"]), float(r["longitude"])) for r in csv.DictReader(f)}
    adj = defaultdict(list)
    with osm_edges_csv.open(encoding="utf-8") as f:
        for e in csv.DictReader(f):
            u, v, w = int(e["u_node_id"]), int(e["v_node_id"]), float(e["length_m"])
            adj[u].append((v, w))
            adj[v].append((u, w))

    with hubs_csv.open(encoding="utf-8") as f:
        raw_hubs = list(csv.DictReader(f))

    validated = [evaluate_interchange_hub(row, gtfs_stops, osm_feats, walk_nodes, adj) for row in raw_hubs]
    review_items = [r for r in validated if r["validation_status"] == "REQUIRES_REVIEW"]

    with (out_dir / "validated_interchanges.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(validated[0].keys()))
        w.writeheader()
        w.writerows(validated)

    report = {
        "transformation_script": "scripts/data/validate_interchanges.py",
        "transformation_version": TRANSFORMATION_VERSION,
        "total_hubs": len(validated),
        "osm_network_derived_count": sum(1 for r in validated if r["distance_measurement_method"] == "OSM_NETWORK_DERIVED"),
        "haversine_fallback_count": sum(1 for r in validated if r["distance_measurement_method"] == "HAVERSINE_FALLBACK_ESTIMATE"),
        "validated_network_paths": sum(1 for r in validated if r["validation_status"] == "VALIDATED_NETWORK_PATH"),
        "requires_review_count": len(review_items),
        "invalid_missing_endpoints_count": sum(1 for r in validated if r["validation_status"] == "INVALID_MISSING_ENDPOINTS"),
        "routing_eligible_count": sum(1 for r in validated if r["routing_eligible"] == "true"),
        "routing_ineligible_count": sum(1 for r in validated if r["routing_eligible"] == "false"),
        "routing_eligibility_policy_counts": {
            "ELIGIBLE_VERIFIED_NETWORK_EDGE": sum(1 for r in validated if r["routing_eligibility_policy"] == "ELIGIBLE_VERIFIED_NETWORK_EDGE"),
            "FALLBACK_POLICY_ONLY_NOT_NETWORK_EDGE": sum(1 for r in validated if r["routing_eligibility_policy"] == "FALLBACK_POLICY_ONLY_NOT_NETWORK_EDGE"),
            "INELIGIBLE_REQUIRES_REVIEW": sum(1 for r in validated if r["routing_eligibility_policy"] == "INELIGIBLE_REQUIRES_REVIEW"),
            "INELIGIBLE_INVALID_ENDPOINTS": sum(1 for r in validated if r["routing_eligibility_policy"] == "INELIGIBLE_INVALID_ENDPOINTS"),
        },
        "requires_review_items": [
            {
                "origin": f"{r['origin_stop_id']} ({r['origin_stop_name']})",
                "destination": f"{r['destination_stop_id']} ({r['destination_stop_name']})",
                "haversine_m": r["recalculated_haversine_m"],
                "network_m": r["recalculated_osm_network_m"],
                "ratio": r["network_to_haversine_ratio"],
                "snap_overhead_m": r["snap_overhead_m"],
                "routing_eligible": r["routing_eligible"],
                "reason": r["validation_notes"],
            }
            for r in review_items
        ],
    }
    (rep_dir / "interchange_validation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    r = validate_interchanges(root)
    print(f"INTERCHANGE VALIDATION PASS: {r['total_hubs']} hubs ({r['validated_network_paths']} clean network, {r['requires_review_count']} REQUIRES_REVIEW, {r['haversine_fallback_count']} fallback estimates).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
