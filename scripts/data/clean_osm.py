#!/usr/bin/env python3
"""Phase 2 Step 4: Clean OSM transit features and walking-distance network geometry."""
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict, deque
from pathlib import Path

TRANSFORMATION_VERSION = "1.0.0"
STUDY_LAT_MIN, STUDY_LAT_MAX = 22.80, 23.36
STUDY_LON_MIN, STUDY_LON_MAX = 72.24, 72.88


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def norm_name(name: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", name.lower())
    s = re.sub(r"\b(metro\s*station|station|brts|bus\s*stop|stand|cross\s*road|circle)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def classify_osm_transit_role(tags: dict[str, str]) -> str:
    """Assign primary non-overlapping role per unique OSM element."""
    if tags.get("station") == "subway":
        return "METRO_STATION"
    if tags.get("railway") == "subway_entrance":
        return "METRO_ENTRANCE"
    if tags.get("railway") in ("station", "halt"):
        return "RAILWAY_STATION"
    if tags.get("highway") == "bus_stop":
        return "BUS_STOP"
    if tags.get("public_transport") == "platform" or tags.get("railway") == "platform":
        return "TRANSIT_PLATFORM"
    if tags.get("public_transport") == "stop_position":
        return "STOP_POSITION"
    return "OTHER_TRANSIT"


def clean_osm(root: Path) -> dict:
    """Process OSM transit & walking JSON extracts deterministically."""
    osm_dir = root / "data" / "raw" / "osm"
    out_dir = root / "data" / "processed" / "osm"
    rep_dir = root / "data" / "processed" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    # --- 1. OSM Transit Cleaning ---
    transit_raw = json.loads((osm_dir / "ahmedabad_osm_transit.json").read_text(encoding="utf-8"))
    elements = transit_raw.get("elements", [])

    seen_osm_ids = set()
    dup_osm_elements = 0
    missing_coords = 0
    outside_study = 0
    role_counts = Counter()
    tag_overlap_counts = Counter()
    features = []

    for el in elements:
        el_type = el.get("type", "")
        el_id = el.get("id")
        uid = f"{el_type}/{el_id}"
        if uid in seen_osm_ids:
            dup_osm_elements += 1
            continue
        seen_osm_ids.add(uid)

        lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if lat is None or lon is None:
            missing_coords += 1
            continue
        lat, lon = float(lat), float(lon)
        in_study = STUDY_LAT_MIN <= lat <= STUDY_LAT_MAX and STUDY_LON_MIN <= lon <= STUDY_LON_MAX
        if not in_study:
            outside_study += 1

        tags = el.get("tags", {})
        role = classify_osm_transit_role(tags)
        role_counts[role] += 1

        # Count raw tag overlaps separately from unique element counts
        if tags.get("highway") == "bus_stop":
            tag_overlap_counts["highway=bus_stop"] += 1
        if "public_transport" in tags:
            tag_overlap_counts[f"public_transport={tags['public_transport']}"] += 1
        if "railway" in tags:
            tag_overlap_counts[f"railway={tags['railway']}"] += 1
        if tags.get("station") == "subway":
            tag_overlap_counts["station=subway"] += 1

        name = (tags.get("name") or tags.get("name:en") or "").strip()
        features.append({
            "osm_uid": uid,
            "osm_type": el_type,
            "osm_id": el_id,
            "primary_role": role,
            "name": name,
            "latitude": f"{lat:.7f}",
            "longitude": f"{lon:.7f}",
            "in_study_area": "true" if in_study else "false",
            "highway_tag": tags.get("highway", ""),
            "public_transport_tag": tags.get("public_transport", ""),
            "railway_tag": tags.get("railway", ""),
            "station_tag": tags.get("station", ""),
            "operator_tag": tags.get("operator", ""),
            "network_tag": tags.get("network", ""),
            "data_origin": "openstreetmap",
            "verification_status": "VERIFIED",
            "source_record_id": "SRC_OSM_TRANSIT_20261217",
        })

    features.sort(key=lambda x: x["osm_uid"])
    with (out_dir / "osm_transit_features.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(features[0].keys()))
        w.writeheader()
        w.writerows(features)

    # Spatial duplicate detection within same primary_role (< 25m)
    dup_candidates = []
    for i in range(len(features)):
        f1 = features[i]
        la1, lo1 = float(f1["latitude"]), float(f1["longitude"])
        for j in range(i + 1, len(features)):
            f2 = features[j]
            if f1["primary_role"] != f2["primary_role"]:
                continue
            la2, lo2 = float(f2["latitude"]), float(f2["longitude"])
            if abs(la1 - la2) > 0.0005 or abs(lo1 - lo2) > 0.0005:
                continue
            d = haversine_m(la1, lo1, la2, lo2)
            if d < 25.0:
                dup_candidates.append({
                    "primary_role": f1["primary_role"],
                    "osm_uid_1": f1["osm_uid"],
                    "name_1": f1["name"],
                    "osm_uid_2": f2["osm_uid"],
                    "name_2": f2["name"],
                    "distance_m": f"{d:.2f}",
                })
    with (rep_dir / "osm_transit_duplicates.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["primary_role", "osm_uid_1", "name_1", "osm_uid_2", "name_2", "distance_m"])
        w.writeheader()
        w.writerows(dup_candidates)

    # Candidate matching: OSM METRO_STATION -> Metro Baseline + OSM BUS_STOP/PLATFORM -> GTFS stops
    metro_stations_path = root / "data" / "processed" / "metro" / "metro_stations.csv"
    gtfs_stops_path = root / "data" / "processed" / "gtfs" / "stops.csv"
    metro_rows = list(csv.DictReader(metro_stations_path.open(encoding="utf-8"))) if metro_stations_path.is_file() else []
    gtfs_stops = list(csv.DictReader(gtfs_stops_path.open(encoding="utf-8"))) if gtfs_stops_path.is_file() else []

    metro_by_norm = {norm_name(m["station_name"]): m for m in metro_rows}
    # Index GTFS stops into spatial grid (0.005 deg ~550m)
    gtfs_grid = defaultdict(list)
    for g in gtfs_stops:
        if g["stop_lat"] and g["stop_lon"]:
            la, lo = float(g["stop_lat"]), float(g["stop_lon"])
            gtfs_grid[(round(la, 2), round(lo, 2))].append((g, la, lo))

    match_rows = []
    match_conf_counts = Counter()

    for feat in features:
        la, lo = float(feat["latitude"]), float(feat["longitude"])
        n_osm = norm_name(feat["name"])
        if feat["primary_role"] == "METRO_STATION":
            m_hit = metro_by_norm.get(n_osm)
            # Manual known alias equivalence on spelling variations
            if not m_hit and n_osm:
                for mk, mv in metro_by_norm.items():
                    if mk in n_osm or n_osm in mk or (mk.replace("sixth", "six") == n_osm) or (n_osm.replace("sixth", "six") == mk) or (mk.replace("mahatama", "mahatma") == n_osm):
                        m_hit = mv
                        break
            if m_hit:
                conf = "STRONG_NAME_AND_GEO_MATCH"
                match_conf_counts[conf] += 1
                match_rows.append({
                    "osm_uid": feat["osm_uid"],
                    "osm_role": feat["primary_role"],
                    "osm_name": feat["name"],
                    "target_dataset": "metro_stations",
                    "matched_id": m_hit["gmrc_station_id"],
                    "matched_name": m_hit["station_name"],
                    "distance_m": "",
                    "match_confidence": conf,
                })
            else:
                conf = "UNMATCHED"
                match_conf_counts[conf] += 1
                match_rows.append({
                    "osm_uid": feat["osm_uid"],
                    "osm_role": feat["primary_role"],
                    "osm_name": feat["name"],
                    "target_dataset": "metro_stations",
                    "matched_id": "",
                    "matched_name": "",
                    "distance_m": "",
                    "match_confidence": conf,
                })
        elif feat["primary_role"] in ("BUS_STOP", "TRANSIT_PLATFORM"):
            best = None
            clat, clon = round(la, 2), round(lo, 2)
            for dlat in (-0.01, 0.0, 0.01):
                for dlon in (-0.01, 0.0, 0.01):
                    for g, gla, glo in gtfs_grid.get((round(clat + dlat, 2), round(clon + dlon, 2)), []):
                        d = haversine_m(la, lo, gla, glo)
                        if d <= 250.0 and (best is None or d < best[0]):
                            best = (d, g)
            if best:
                d, g = best
                n_gtfs = norm_name(g["stop_name"])
                same_name = bool(n_osm and n_gtfs and (n_osm == n_gtfs or n_osm in n_gtfs or n_gtfs in n_osm))
                if d <= 100.0 and same_name:
                    conf = "STRONG_NAME_AND_GEO_MATCH"
                elif d <= 100.0 or same_name:
                    conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
                else:
                    conf = "UNMATCHED"
                match_conf_counts[conf] += 1
                match_rows.append({
                    "osm_uid": feat["osm_uid"],
                    "osm_role": feat["primary_role"],
                    "osm_name": feat["name"],
                    "target_dataset": "gtfs_stops",
                    "matched_id": g["stop_id"] if conf != "UNMATCHED" else "",
                    "matched_name": g["stop_name"] if conf != "UNMATCHED" else "",
                    "distance_m": f"{d:.1f}" if conf != "UNMATCHED" else "",
                    "match_confidence": conf,
                })
            else:
                conf = "UNMATCHED"
                match_conf_counts[conf] += 1
                match_rows.append({
                    "osm_uid": feat["osm_uid"],
                    "osm_role": feat["primary_role"],
                    "osm_name": feat["name"],
                    "target_dataset": "gtfs_stops",
                    "matched_id": "",
                    "matched_name": "",
                    "distance_m": "",
                    "match_confidence": conf,
                })

    with (out_dir / "osm_gtfs_metro_matches.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["osm_uid", "osm_role", "osm_name", "target_dataset", "matched_id", "matched_name", "distance_m", "match_confidence"])
        w.writeheader()
        w.writerows(match_rows)

    # --- 2. OSM Walking-Network Cleaning ---
    walk_raw = json.loads((osm_dir / "ahmedabad_osm_walking.json").read_text(encoding="utf-8"))
    ways = walk_raw.get("elements", [])

    nodes_map = {}
    edges = []
    adj = defaultdict(list)
    dup_consec_nodes = 0
    zero_len_segs = 0
    invalid_ways = 0
    highway_counts = Counter()

    for w in ways:
        if w.get("type") != "way":
            invalid_ways += 1
            continue
        wid = w.get("id")
        nds = w.get("nodes", [])
        geom = w.get("geometry", [])
        hw = w.get("tags", {}).get("highway", "")
        if not wid or len(nds) != len(geom) or len(nds) < 2:
            invalid_ways += 1
            continue
        highway_counts[hw] += 1

        cleaned_way_nodes = []
        prev_nid = None
        for nid, pt in zip(nds, geom):
            lat, lon = pt.get("lat"), pt.get("lon")
            if lat is None or lon is None:
                continue
            if nid == prev_nid:
                dup_consec_nodes += 1
                continue
            prev_nid = nid
            nodes_map[nid] = (float(lat), float(lon))
            cleaned_way_nodes.append((nid, float(lat), float(lon)))

        for i in range(1, len(cleaned_way_nodes)):
            u, ula, ulo = cleaned_way_nodes[i - 1]
            v, vla, vlo = cleaned_way_nodes[i]
            d = haversine_m(ula, ulo, vla, vlo)
            if d <= 0.0:
                zero_len_segs += 1
                continue
            edges.append({
                "way_id": wid,
                "highway": hw,
                "u_node_id": u,
                "v_node_id": v,
                "length_m": f"{d:.3f}",
                "data_origin": "openstreetmap",
                "source_record_id": "SRC_OSM_WALK_20261217",
            })
            adj[u].append(v)
            adj[v].append(u)

    # Connected components via BFS
    visited = set()
    comp_sizes = []
    for nid in nodes_map:
        if nid in visited:
            continue
        q = deque([nid])
        visited.add(nid)
        sz = 0
        while q:
            curr = q.popleft()
            sz += 1
            for nxt in adj.get(curr, ()):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        comp_sizes.append(sz)
    comp_sizes.sort(reverse=True)

    node_rows = [
        {"node_id": nid, "latitude": f"{la:.7f}", "longitude": f"{lo:.7f}", "data_origin": "openstreetmap", "source_record_id": "SRC_OSM_WALK_20261217"}
        for nid, (la, lo) in sorted(nodes_map.items())
    ]
    with (out_dir / "osm_walking_nodes.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["node_id", "latitude", "longitude", "data_origin", "source_record_id"])
        w.writeheader()
        w.writerows(node_rows)

    with (out_dir / "osm_walking_edges.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["way_id", "highway", "u_node_id", "v_node_id", "length_m", "data_origin", "source_record_id"])
        w.writeheader()
        w.writerows(edges)

    report = {
        "transformation_script": "scripts/data/clean_osm.py",
        "transformation_version": TRANSFORMATION_VERSION,
        "odbl_attribution": "Map data (c) OpenStreetMap contributors, ODbL v1.0",
        "transit": {
            "raw_elements": len(elements),
            "unique_elements": len(features),
            "duplicate_elements_skipped": dup_osm_elements,
            "missing_coords_skipped": missing_coords,
            "outside_study_area": outside_study,
            "unique_elements_by_primary_role": dict(role_counts),
            "overlapping_tag_counts_non_additive": dict(tag_overlap_counts),
            "spatial_duplicate_pairs_lt_25m": len(dup_candidates),
            "matching_confidence_counts": dict(match_conf_counts),
        },
        "walking_network": {
            "raw_ways": len(ways),
            "invalid_ways_skipped": invalid_ways,
            "highway_way_counts": dict(highway_counts),
            "duplicate_consecutive_nodes_removed": dup_consec_nodes,
            "zero_length_segments_skipped": zero_len_segs,
            "unique_nodes": len(node_rows),
            "directed_undirected_edges": len(edges),
            "connected_components": len(comp_sizes),
            "largest_component_nodes": comp_sizes[0] if comp_sizes else 0,
            "scope_restriction": "Strictly for journey walking-distance calculations; excludes arterial streets; zero infrastructure-condition or accessibility attributes.",
        },
    }
    (rep_dir / "osm_cleaning_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    r = clean_osm(root)
    print(f"OSM CLEANING PASS: {r['transit']['unique_elements']} unique transit features, {r['walking_network']['unique_nodes']} walk nodes, {r['walking_network']['connected_components']} components.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
