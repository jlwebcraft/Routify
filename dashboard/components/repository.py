"""Read-only analytics queries, isolated behind the least-privilege analytics profile."""
from __future__ import annotations

from datetime import date

from psycopg.rows import dict_row

from routify.db.connection import managed_connection


def fetch_overview(data_origins: tuple[str, ...] = ()) -> dict:
    if not data_origins:
        return {"stops": 0, "routes": 0, "sections": 0, "analytics_rows": 0}
    sql = """SELECT
      (SELECT count(*) FROM public.TransportStops WHERE (NOT %s OR data_origin = ANY(%s))) AS stops,
      (SELECT count(*) FROM public.TransportRoutes WHERE is_active AND data_origin = ANY(%s)) AS routes,
      (SELECT count(DISTINCT operational_section) FROM public.TransportRoutes WHERE is_active AND operational_section IS NOT NULL AND data_origin = ANY(%s)) AS sections,
      (SELECT count(*) FROM public.JourneyAnalytics WHERE (NOT %s OR data_origin = ANY(%s))) AS analytics_rows"""
    origins = list(data_origins)
    with managed_connection(profile="analytics") as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (bool(origins), origins, origins, origins, bool(origins), origins))
            row = cur.fetchone()
    return {"stops": row[0], "routes": row[1], "sections": row[2], "analytics_rows": row[3]}


def fetch_origins() -> tuple[str, ...]:
    with managed_connection(profile="analytics") as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT data_origin FROM public.TransportStops UNION
                          SELECT data_origin FROM public.TransportRoutes UNION
                          SELECT data_origin FROM public.JourneyAnalytics UNION
                          SELECT data_origin FROM public.FareRules ORDER BY data_origin""")
            return tuple(row[0] for row in cur.fetchall())


def fetch_modes() -> tuple[str, ...]:
    with managed_connection(profile="analytics") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT mode_id FROM public.TransportModes ORDER BY mode_id")
            return tuple(row[0] for row in cur.fetchall())


def fetch_stops(mode_ids: tuple[str, ...] = (), data_origins: tuple[str, ...] = ()) -> tuple[tuple[str, str], ...]:
    if not mode_ids or not data_origins:
        return ()
    with managed_connection(profile="analytics") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT stop_id, stop_name FROM public.TransportStops WHERE mode_id = ANY(%s) AND data_origin = ANY(%s) ORDER BY stop_name", (list(mode_ids), list(data_origins)))
            return tuple(cur.fetchall())


def fetch_analytics(data_origins: tuple[str, ...], mode_ids: tuple[str, ...], period: str) -> tuple[tuple, ...]:
    if not data_origins or not mode_ids:
        return ()
    sql = """SELECT r.route_name, r.mode_id, a.period_type, a.measurement_type, a.avg_duration_min,
      a.median_duration_min, a.heuristic_stability_indicator, a.data_origin
      FROM public.JourneyAnalytics a JOIN public.TransportRoutes r ON r.route_id = a.route_id
      WHERE (NOT %s OR a.data_origin = ANY(%s)) AND (NOT %s OR r.mode_id = ANY(%s))
      AND a.period_type = %s ORDER BY r.route_name, a.measurement_type"""
    with managed_connection(profile="analytics") as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (bool(data_origins), list(data_origins), bool(mode_ids), list(mode_ids), period))
            return tuple(cur.fetchall())


def fetch_route_inputs(origin_id: str, destination_id: str, mode_ids: tuple[str, ...],
                       data_origins: tuple[str, ...], query_date: date) -> dict:
    """Load only recorded same-route candidates and their exact input records.

    The schema has no transfer-edge table; this deliberately restricts candidate
    discovery to routes that contain both endpoint stops in the same direction.
    """
    with managed_connection(profile="analytics") as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("""SELECT DISTINCT a.route_id, a.direction
              FROM public.RouteStops a
              JOIN public.TransportRoutes r ON r.route_id = a.route_id
              JOIN public.TransportStops os ON os.stop_id = a.stop_id
              WHERE a.stop_id = %s AND r.is_active AND r.mode_id = ANY(%s)
                AND r.data_origin = ANY(%s) AND os.data_origin = ANY(%s)
                AND r.effective_from <= %s AND (r.effective_to IS NULL OR r.effective_to >= %s)
                AND NOT EXISTS (SELECT 1 FROM public.RouteStops rx JOIN public.TransportStops sx ON sx.stop_id=rx.stop_id
                  WHERE rx.route_id=a.route_id AND sx.data_origin <> ALL(%s))
                AND EXISTS (SELECT 1 FROM public.RouteStops b JOIN public.TransportStops ds ON ds.stop_id=b.stop_id
                  WHERE b.route_id=a.route_id AND b.direction=a.direction AND b.stop_id=%s
                    AND ds.data_origin = ANY(%s))""",
                        (origin_id, list(mode_ids), list(data_origins), list(data_origins), query_date,
                         query_date, list(data_origins), destination_id, list(data_origins)))
            candidates = cur.fetchall()
            if not candidates:
                return {"stops": (), "routes": (), "route_stops": (), "timetables": (), "fare_rules": (), "candidate_routes": ()}
            route_ids = sorted({row["route_id"] for row in candidates})
            cur.execute("SELECT * FROM public.TransportRoutes WHERE route_id = ANY(%s)", (route_ids,))
            routes = tuple(cur.fetchall())
            cur.execute("""SELECT rs.* FROM public.RouteStops rs WHERE rs.route_id = ANY(%s)
                         ORDER BY rs.route_id, rs.direction, rs.stop_sequence""", (route_ids,))
            route_stops = tuple(cur.fetchall())
            stop_ids = sorted({row["stop_id"] for row in route_stops})
            cur.execute("SELECT * FROM public.TransportStops WHERE stop_id = ANY(%s) AND data_origin = ANY(%s)",
                        (stop_ids, list(data_origins)))
            stops = tuple(cur.fetchall())
            cur.execute("""SELECT t.* FROM public.Timetables t
                         JOIN public.SourceRecords sr ON sr.source_record_id = t.source_record_id
                         WHERE t.route_id = ANY(%s) AND sr.data_origin = ANY(%s)
                         AND t.effective_from <= %s AND (t.effective_to IS NULL OR t.effective_to >= %s)""",
                        (route_ids, list(data_origins), query_date, query_date))
            timetables = tuple(cur.fetchall())
            route_modes = sorted({row["mode_id"] for row in routes})
            cur.execute("""SELECT f.* FROM public.FareRules f
                         JOIN public.SourceRecords sr ON sr.source_record_id = f.source_record_id
                         WHERE f.mode_id = ANY(%s) AND f.data_origin = ANY(%s) AND sr.data_origin = ANY(%s)
                         AND f.effective_from <= %s AND (f.effective_to IS NULL OR f.effective_to >= %s)""",
                        (route_modes, list(data_origins), list(data_origins), query_date, query_date))
            fare_rules = tuple(cur.fetchall())
    return {"stops": stops, "routes": routes, "route_stops": route_stops,
            "timetables": timetables, "fare_rules": fare_rules,
            "candidate_routes": tuple(candidates)}


def fetch_stop_records(mode_ids: tuple[str, ...], data_origins: tuple[str, ...]) -> tuple[dict, ...]:
    """Return exactly filtered stop records for StopDirectory radius scenarios."""
    if not mode_ids or not data_origins:
        return ()
    with managed_connection(profile="analytics") as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("""SELECT stop_id, stop_name, mode_id, data_origin, source_record_id,
                         latitude, longitude, zone_code, is_interchange
                         FROM public.TransportStops WHERE mode_id = ANY(%s) AND data_origin = ANY(%s)
                         ORDER BY stop_id""", (list(mode_ids), list(data_origins)))
            return tuple(cur.fetchall())
