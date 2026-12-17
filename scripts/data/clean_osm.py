#!/usr/bin/env python3
"""Phase 2 Step 4: Clean OSM transit features and walking-distance network geometry."""
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter, defaultdict, deque
from pathlib import Path

TRANSFORMATION_VERSION = "1.1.1"
STUDY_LAT_MIN, STUDY_LAT_MAX = 22.80, 23.36
STUDY_LON_MIN, STUDY_LON_MAX = 72.24, 72.88
METRO_GEO_THRESHOLD_M = 250.0
BUS_STRONG_GEO_THRESHOLD_M = 100.0
BUS_SEARCH_RADIUS_M = 250.0

# Explicit documented station-name aliases between OSM tags and official GMRC baseline names
# (avoids unsafe arbitrary substring matching while documenting real naming variants).
METRO_EXPLICIT_ALIASES: dict[str, str] = {
    "motera stadium": "fortune motera stadium",
    "pdpu": "pdeu",
    "mahatma mandir": "mahatama mandir",
    "kalupur railway": "kalupur",
    "ranip": "kohinoor ranip",
    "rajiv nagar": "rajivnagar",
    "stadium": "sp stadium",
    "commerce sixth road": "commerce six road",
    "vadaj": "adc bank vadaj",
    "vijay nagar": "vijaynagar",
    "nirant cross roads": "nirant cross road",
    "amraiwadi": "amraivadi",
    "koba gam": "koba gaam",
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def norm_name(name: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", name.lower())
    s = re.sub(r"\b(metro\s*stations?|stations?|brts|bus\s*stops?|stand|cross\s*roads?|circle)\b", " ", s)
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


def _parse_optional_coords(row: dict[str, str]) -> tuple[float, float] | None:
    """Return finite (lat, lon) only if explicitly present on the target record; never fabricate."""
    lat_s = (row.get("latitude") or row.get("stop_lat") or "").strip()
    lon_s = (row.get("longitude") or row.get("stop_lon") or "").strip()
    if not lat_s or not lon_s:
        return None
    try:
        lat, lon = float(lat_s), float(lon_s)
    except ValueError:
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)) or (lat == 0.0 and lon == 0.0):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon


def match_metro_candidates(
    osm_metro_features: list[dict[str, str]],
    metro_rows: list[dict[str, str]],
    geo_threshold_m: float = METRO_GEO_THRESHOLD_M,
    aliases: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    """Match OSM METRO_STATION features against GMRC Metro stations using explicit name/alias + geo check.

    Confidence policy:
      - STRONG_NAME_AND_GEO_MATCH: unique name/alias match AND independent target coordinates exist AND distance_m <= geo_threshold_m
      - NAME_MATCH_GEO_UNVERIFIED: unique name/alias match WITHOUT independent target coordinates (distance_m left blank)
      - POSSIBLE_MATCH_REQUIRES_REVIEW: ambiguous candidates (>1 target OR duplicate OSM feature for same station) OR geographic distance > geo_threshold_m
      - UNMATCHED: no normalized name or alias match found
    """
    alias_map = METRO_EXPLICIT_ALIASES if aliases is None else aliases
    metro_by_norm: dict[str, list[dict[str, str]]] = defaultdict(list)
    for m in metro_rows:
        metro_by_norm[norm_name(m["station_name"])].append(m)

    # First pass: collect candidate matches per OSM feature to detect duplicate OSM -> same station collisions
    preliminary: list[tuple[dict[str, str], list[dict[str, str]], str]] = []
    station_hit_counts: Counter[str] = Counter()

    for feat in osm_metro_features:
        n_osm = norm_name(feat.get("name", ""))
        candidates: list[dict[str, str]] = []
        rule = "NONE"
        if n_osm:
            if n_osm in metro_by_norm:
                candidates = list(metro_by_norm[n_osm])
                rule = "EXACT_NORMALIZED_NAME"
            elif n_osm in alias_map and alias_map[n_osm] in metro_by_norm:
                candidates = list(metro_by_norm[alias_map[n_osm]])
                rule = "EXPLICIT_ALIAS"
        preliminary.append((feat, candidates, rule))
        if len(candidates) == 1:
            station_hit_counts[candidates[0]["gmrc_station_id"]] += 1

    rows: list[dict[str, str]] = []
    for feat, candidates, rule in preliminary:
        la = float(feat["latitude"])
        lo = float(feat["longitude"])
        if not candidates:
            rows.append({
                "osm_uid": feat["osm_uid"],
                "osm_role": feat["primary_role"],
                "osm_name": feat["name"],
                "target_dataset": "metro_stations",
                "matched_id": "",
                "matched_name": "",
                "match_rule": rule,
                "candidate_count": "0",
                "geo_verified": "false",
                "distance_m": "",
                "geo_threshold_m": f"{geo_threshold_m:.1f}",
                "match_confidence": "UNMATCHED",
            })
            continue

        if len(candidates) > 1:
            # Ambiguous station name across multiple Metro records
            rows.append({
                "osm_uid": feat["osm_uid"],
                "osm_role": feat["primary_role"],
                "osm_name": feat["name"],
                "target_dataset": "metro_stations",
                "matched_id": "|".join(c["gmrc_station_id"] for c in candidates),
                "matched_name": "|".join(c["station_name"] for c in candidates),
                "match_rule": f"{rule}_AMBIGUOUS",
                "candidate_count": str(len(candidates)),
                "geo_verified": "false",
                "distance_m": "",
                "geo_threshold_m": f"{geo_threshold_m:.1f}",
                "match_confidence": "POSSIBLE_MATCH_REQUIRES_REVIEW",
            })
            continue

        m_hit = candidates[0]
        dup_osm_hits = station_hit_counts[m_hit["gmrc_station_id"]]
        coords = _parse_optional_coords(m_hit)
        if coords is None:
            dist_str = ""
            geo_ver = "false"
            if dup_osm_hits > 1:
                conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
                rule_out = f"{rule}_DUPLICATE_OSM_CANDIDATES"
            else:
                conf = "NAME_MATCH_GEO_UNVERIFIED"
                rule_out = rule
        else:
            d = haversine_m(la, lo, coords[0], coords[1])
            dist_str = f"{d:.1f}"
            within_geo = d <= geo_threshold_m
            if dup_osm_hits > 1:
                conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
                geo_ver = "true" if within_geo else "false"
                rule_out = f"{rule}_DUPLICATE_OSM_CANDIDATES"
            elif within_geo:
                conf = "STRONG_NAME_AND_GEO_MATCH"
                geo_ver = "true"
                rule_out = f"{rule}_AND_GEO"
            else:
                conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
                geo_ver = "false"
                rule_out = f"{rule}_DIST_EXCEEDS_THRESHOLD"

        rows.append({
            "osm_uid": feat["osm_uid"],
            "osm_role": feat["primary_role"],
            "osm_name": feat["name"],
            "target_dataset": "metro_stations",
            "matched_id": m_hit["gmrc_station_id"],
            "matched_name": m_hit["station_name"],
            "match_rule": rule_out,
            "candidate_count": str(dup_osm_hits),
            "geo_verified": geo_ver,
            "distance_m": dist_str,
            "geo_threshold_m": f"{geo_threshold_m:.1f}",
            "match_confidence": conf,
        })
    return rows


def match_gtfs_bus_candidates(
    osm_bus_features: list[dict[str, str]],
    gtfs_stops: list[dict[str, str]],
    strong_geo_threshold_m: float = BUS_STRONG_GEO_THRESHOLD_M,
    search_radius_m: float = BUS_SEARCH_RADIUS_M,
) -> list[dict[str, str]]:
    """Match OSM bus/platform features against coordinate-bearing GTFS stops."""
    gtfs_grid: dict[tuple[float, float], list[tuple[dict[str, str], float, float]]] = defaultdict(list)
    for g in gtfs_stops:
        coords = _parse_optional_coords(g)
        if coords is not None:
            la, lo = coords
            gtfs_grid[(round(la, 2), round(lo, 2))].append((g, la, lo))

    rows: list[dict[str, str]] = []
    for feat in osm_bus_features:
        la, lo = float(feat["latitude"]), float(feat["longitude"])
        n_osm = norm_name(feat.get("name", ""))
        clat, clon = round(la, 2), round(lo, 2)
        nearby: list[tuple[float, dict[str, str], bool]] = []
        for dlat in (-0.01, 0.0, 0.01):
            for dlon in (-0.01, 0.0, 0.01):
                for g, gla, glo in gtfs_grid.get((round(clat + dlat, 2), round(clon + dlon, 2)), []):
                    d = haversine_m(la, lo, gla, glo)
                    if d <= search_radius_m:
                        n_gtfs = norm_name(g["stop_name"])
                        same_name = bool(n_osm and n_gtfs and (n_osm == n_gtfs or n_osm in n_gtfs or n_gtfs in n_osm))
                        nearby.append((d, g, same_name))
        nearby.sort(key=lambda item: (0 if item[2] else 1, item[0]))

        if not nearby:
            rows.append({
                "osm_uid": feat["osm_uid"],
                "osm_role": feat["primary_role"],
                "osm_name": feat["name"],
                "target_dataset": "gtfs_stops",
                "matched_id": "",
                "matched_name": "",
                "match_rule": "NONE",
                "candidate_count": "0",
                "geo_verified": "false",
                "distance_m": "",
                "geo_threshold_m": f"{strong_geo_threshold_m:.1f}",
                "match_confidence": "UNMATCHED",
            })
            continue

        d, g, same_name = nearby[0]
        within_geo_threshold = d <= strong_geo_threshold_m
        # Ambiguous if multiple distinct GTFS stops within threshold share name & near-equal proximity (<15m diff)
        name_hits_close = [item for item in nearby if item[2] and item[0] <= strong_geo_threshold_m]
        distinct_name_hits = len({item[1]["stop_id"] for item in name_hits_close})
        is_ambiguous = distinct_name_hits > 1 and (name_hits_close[1][0] - d) < 15.0

        if same_name and within_geo_threshold and not is_ambiguous:
            conf = "STRONG_NAME_AND_GEO_MATCH"
            rule = "GTFS_GEO_AND_NAME"
            geo_ver = "true"
        elif same_name and within_geo_threshold and is_ambiguous:
            conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
            rule = "GEO_AND_NAME_AMBIGUOUS_MULTI_STOP"
            geo_ver = "true"
        elif same_name and not within_geo_threshold:
            conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
            rule = "GTFS_NAME_MATCH_DIST_EXCEEDS_THRESHOLD"
            geo_ver = "false"
        elif within_geo_threshold and not same_name:
            conf = "POSSIBLE_MATCH_REQUIRES_REVIEW"
            rule = "GTFS_GEO_ONLY_REVIEW"
            geo_ver = "true"
        else:
            conf = "UNMATCHED"
            rule = "NONE"
            geo_ver = "false"

        rows.append({
            "osm_uid": feat["osm_uid"],
            "osm_role": feat["primary_role"],
            "osm_name": feat["name"],
            "target_dataset": "gtfs_stops",
            "matched_id": g["stop_id"] if conf != "UNMATCHED" else "",
            "matched_name": g["stop_name"] if conf != "UNMATCHED" else "",
            "match_rule": rule,
            "candidate_count": str(len(nearby) if conf != "UNMATCHED" else 0),
            "geo_verified": geo_ver,
            "distance_m": f"{d:.1f}" if conf != "UNMATCHED" else "",
            "geo_threshold_m": f"{strong_geo_threshold_m:.1f}",
            "match_confidence": conf,
        })
    return rows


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
            "source_extraction_status": "EXTRACTED_VALID",
            "geographic_validity": "IN_STUDY_AREA" if in_study else "OUTSIDE_STUDY_AREA",
            "identity_verification_status": "OSM_COMMUNITY_UNVERIFIED",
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
    if metro_stations_path.is_file():
        with metro_stations_path.open(encoding="utf-8") as f:
            metro_rows = list(csv.DictReader(f))
    else:
        metro_rows = []
    if gtfs_stops_path.is_file():
        with gtfs_stops_path.open(encoding="utf-8") as f:
            gtfs_stops = list(csv.DictReader(f))
    else:
        gtfs_stops = []

    osm_metro_feats = [feat for feat in features if feat["primary_role"] == "METRO_STATION"]
    osm_bus_feats = [feat for feat in features if feat["primary_role"] in ("BUS_STOP", "TRANSIT_PLATFORM")]

    metro_matches = match_metro_candidates(osm_metro_feats, metro_rows, geo_threshold_m=METRO_GEO_THRESHOLD_M)
    bus_matches = match_gtfs_bus_candidates(osm_bus_feats, gtfs_stops)
    match_rows = sorted(metro_matches + bus_matches, key=lambda r: r["osm_uid"])

    match_conf_counts = Counter(r["match_confidence"] for r in match_rows)
    metro_conf_counts = Counter(r["match_confidence"] for r in metro_matches)
    bus_conf_counts = Counter(r["match_confidence"] for r in bus_matches)
    geo_verified_count = sum(1 for r in match_rows if r["geo_verified"] == "true")

    match_fieldnames = [
        "osm_uid",
        "osm_role",
        "osm_name",
        "target_dataset",
        "matched_id",
        "matched_name",
        "match_rule",
        "candidate_count",
        "geo_verified",
        "distance_m",
        "geo_threshold_m",
        "match_confidence",
    ]
    with (out_dir / "osm_gtfs_metro_matches.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=match_fieldnames)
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
            "feature_verification_metadata": {
                "source_extraction_status": dict(Counter(f["source_extraction_status"] for f in features)),
                "geographic_validity": dict(Counter(f["geographic_validity"] for f in features)),
                "identity_verification_status": dict(Counter(f["identity_verification_status"] for f in features)),
                "note": "OSM Overpass extraction confirms community map presence and bounding-box geometry only; not independent physical station verification.",
            },
            "total_matching_candidates": len(match_rows),
            "matching_confidence_counts": dict(match_conf_counts),
            "matching_by_target_dataset": {
                "metro_stations": dict(metro_conf_counts),
                "gtfs_stops": dict(bus_conf_counts),
            },
            "geo_verified_matches_count": geo_verified_count,
            "geo_verified_matches_by_target_dataset": {
                "metro_stations": sum(1 for r in metro_matches if r["geo_verified"] == "true"),
                "gtfs_stops": sum(1 for r in bus_matches if r["geo_verified"] == "true"),
            },
            "geo_verified_meaning": "Indicates ONLY that the candidate geographic distance satisfies the configured threshold (<=250m Metro / <=100m GTFS bus); NOT independent physical identity verification.",
            "metro_geo_threshold_m": METRO_GEO_THRESHOLD_M,
            "bus_strong_geo_threshold_m": BUS_STRONG_GEO_THRESHOLD_M,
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
