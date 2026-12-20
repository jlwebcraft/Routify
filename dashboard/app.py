"""Routify read-only Streamlit analytics dashboard; import has no database side effects."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st

from dashboard.components.callbacks import (
    run_custom_weights_scenario, run_dsa_demos, run_headway_scenario,
    run_preference_scenario, run_walking_radius_scenario,
)
from dashboard.components.journeys import (
    expenditure_for_plan, plan_routes, row_to_fare_rule, row_to_route,
    row_to_stop, row_to_timetable,
)
from dashboard.components.repository import (
    fetch_analytics, fetch_modes, fetch_origins, fetch_overview,
    fetch_route_inputs, fetch_stop_records, fetch_stops,
)
from routify.db.connection import DatabaseConfigError, DatabaseConnectionError, load_dotenv_file
from routify.engine.directory import StopDirectory
from routify.engine.graph import RouteStopRecord
from routify.analytics import CommutingConfiguration, calculate_commuting_expenditure, calculate_statistics
from routify.analytics.reliability import calculate_journey_stability
from routify.viz import (
    CostDurationPoint, JourneyBreakdown, StabilityObservation,
    plot_cost_duration_tradeoff, plot_journey_breakdown,
    plot_monthly_expenditure, plot_stability_distribution,
)

DISCLAIMER = (
    "Deterministic schedule/headway analytics use recorded source data and configurable assumptions. "
    "The Heuristic Journey Stability Indicator is a design heuristic, not a prediction of live delays. "
    "Nearby-stop candidates are not verified pedestrian transfers. Scenario outputs are not observations."
)


def _load_plans(origin_id: str, destination_id: str, modes: tuple[str, ...],
                origins: tuple[str, ...], period: str, smart_card: bool):
    inputs = fetch_route_inputs(origin_id, destination_id, modes, origins, date.today())
    stops = tuple(row_to_stop(row) for row in inputs["stops"])
    routes = tuple(row_to_route(row) for row in inputs["routes"])
    route_stops = tuple(RouteStopRecord.from_mapping(row) for row in inputs["route_stops"])
    timetables = tuple(row_to_timetable(row) for row in inputs["timetables"])
    fare_rules = tuple(row_to_fare_rule(row) for row in inputs["fare_rules"])
    if not stops or not routes or not route_stops:
        return inputs, (), stops, routes, route_stops, timetables
    plans = plan_routes(stops=stops, routes=routes, route_stops=route_stops,
                        origin_id=origin_id, destination_id=destination_id,
                        mode_ids=modes, timetables=timetables, fare_rules=fare_rules,
                        period=period, query_date=date.today(), smart_card=smart_card)
    return inputs, plans, stops, routes, route_stops, timetables


def _render_plans(plans, timetables, *, commuting_days_week: int, commuting_days_month: int):
    if not plans:
        st.info("No recorded same-route path matches the selected endpoints, provenance, and modes. The current schema has no verified transfer-edge source, so a cross-route path is unavailable.")
        return
    table = []
    breakdowns = []
    cost_points = []
    stability = []
    for index, plan in enumerate(plans, start=1):
        provenance = ", ".join(sorted({edge.source_record_id for edge in plan.segments}))
        expenditure = expenditure_for_plan(plan, commuting_days_per_week=commuting_days_week,
                                            commuting_days_per_month=commuting_days_month, query_date=date.today())
        table.append({
            "rank": index, "modes": " → ".join(plan.modes), "routes": ", ".join(plan.route_ids),
            "duration_min": plan.total_duration_min if plan.total_duration_min is not None else "UNAVAILABLE",
            "ride_min": plan.in_vehicle_duration_min if plan.in_vehicle_duration_min is not None else "UNAVAILABLE",
            "wait_min": plan.waiting_duration_min if plan.waiting_duration_min is not None else "UNAVAILABLE",
            "walk_min": plan.walking_duration_min, "walk_m": plan.walking_distance_m,
            "transfers": plan.transfer_count, "fare_status": expenditure.status,
            "one_way_INR": str(expenditure.one_way_fare_inr) if expenditure.one_way_fare_inr is not None else "UNAVAILABLE",
            "daily_round_trip_INR": str(expenditure.daily_commuting_expenditure_inr) if expenditure.daily_commuting_expenditure_inr is not None else "UNAVAILABLE",
            "weekly_INR": str(expenditure.weekly_expenditure_inr) if expenditure.weekly_expenditure_inr is not None else "UNAVAILABLE",
            "monthly_INR": str(expenditure.monthly_expenditure_inr) if expenditure.monthly_expenditure_inr is not None else "UNAVAILABLE",
            "data_origins": ", ".join(sorted({edge.data_origin for edge in plan.segments if hasattr(edge, "data_origin")})),
            "provenance": provenance,
        })
        measurement = "synthetic" if any(getattr(edge, "data_origin", None) == "synthetic" for edge in plan.segments) else ("headway_estimated" if plan.is_estimated else "scheduled")
        breakdowns.append(JourneyBreakdown(f"Alternative {index}", plan.in_vehicle_duration_min,
                                           plan.waiting_duration_min, plan.walking_duration_min,
                                           measurement, provenance or None))
        cost_points.append(CostDurationPoint(f"Alternative {index}", "+".join(plan.modes),
                                             plan.total_duration_min, expenditure.one_way_fare_inr,
                                             expenditure.status, measurement, provenance or None))
        try:
            indicator = calculate_journey_stability(plan, timetables, query_date=date.today())
            stability.append(StabilityObservation(f"Alternative {index}", indicator, provenance or None))
        except Exception:
            pass
    st.dataframe(table, use_container_width=True)
    # The Phase 8 chart requires one clean measurement series per figure.
    for measurement in sorted({item.measurement_type for item in breakdowns}):
        group = [item for item in breakdowns if item.measurement_type == measurement]
        st.pyplot(plot_journey_breakdown(group), clear_figure=True)
    for measurement in sorted({item.measurement_type for item in cost_points}):
        group = [item for item in cost_points if item.measurement_type == measurement]
        if group:
            st.pyplot(plot_cost_duration_tradeoff(group), clear_figure=True)
    st.pyplot(plot_stability_distribution(stability), clear_figure=True)
    st.caption("Unavailable duration or fare values remain unavailable. Walking is shown separately. Stability is heuristic.")


def main() -> None:
    st.set_page_config(page_title="Routify | Ahmedabad Transit Analytics", layout="wide")
    st.title("Routify — Ahmedabad Transit Analytics")
    st.info(DISCLAIMER)
    load_dotenv_file(ROOT / ".env")
    view = st.sidebar.radio("View", ("Overview", "Routes & charts", "Peak & expenditure", "Scenarios & DSA"))
    try:
        origins = fetch_origins()
        selected_origins = tuple(st.sidebar.multiselect(
            "data_origin", origins, default=[origin for origin in origins if origin != "synthetic"]))
        modes = fetch_modes()
        selected_modes = tuple(st.sidebar.multiselect("Mode", modes, default=list(modes)))
        period = st.sidebar.selectbox("Service period", ("PEAK", "OFF_PEAK", "ALL_DAY"))
        stop_rows = fetch_stops(selected_modes, selected_origins)
        stop_names = {stop_id: name for stop_id, name in stop_rows}
        stop_ids = tuple(stop_names)
        origin_id = st.sidebar.selectbox("Origin stop", stop_ids, format_func=stop_names.get) if stop_ids else None
        destination_options = tuple(stop_id for stop_id in stop_ids if stop_id != origin_id)
        destination_id = st.sidebar.selectbox("Destination stop", destination_options,
                                               format_func=stop_names.get) if destination_options else None
        smart_card = st.sidebar.checkbox("Apply eligible smart-card discount", value=False)

        if view == "Overview":
            metrics = fetch_overview(selected_origins)
            columns = st.columns(4)
            for col, key in zip(columns, ("stops", "routes", "sections", "analytics_rows")):
                col.metric(key.replace("_", " ").title(), metrics[key])
            rows = fetch_analytics(selected_origins, selected_modes, period)
            scheduled_means = [row[4] for row in rows if row[3] == "scheduled"]
            schedule_stats = calculate_statistics(scheduled_means, measurement_type="scheduled", unit="minutes",
                                                  provenance="JourneyAnalytics.avg_duration_min")
            metric_cols = st.columns(2)
            metric_cols[0].metric("Mean of stored scheduled route means (min)",
                                  f"{schedule_stats.mean:.2f}" if schedule_stats.mean is not None else "UNAVAILABLE")
            metric_cols[1].metric("Median of stored scheduled route means (min)",
                                  f"{schedule_stats.median:.2f}" if schedule_stats.median is not None else "UNAVAILABLE")
            if rows:
                st.subheader("Mode performance — stored analytical rows")
                st.dataframe([{"route": r[0], "mode": r[1], "period": r[2],
                               "measurement_type": r[3], "mean_min": r[4], "median_min": r[5],
                               "heuristic_stability": r[6], "data_origin": r[7]} for r in rows],
                             use_container_width=True)
            else:
                st.info("No analytics records match the selected filters.")
        elif view == "Routes & charts":
            st.subheader("Phase 6 route comparison and Phase 8 chart gallery")
            week_days = st.number_input("Commuting days per week", 1, 7, 5, key="route_week_days")
            month_days = st.number_input("Commuting days per month", 1, 31, 24, key="route_month_days")
            if origin_id and destination_id and selected_modes and selected_origins:
                inputs, plans, _, _, _, timetables = _load_plans(origin_id, destination_id, selected_modes,
                                                                 selected_origins, period, smart_card)
                _render_plans(plans, timetables, commuting_days_week=week_days,
                              commuting_days_month=month_days)
                if not inputs["candidate_routes"]:
                    st.caption("No same-route corridor contains both selected stops under the selected provenance.")
            else:
                st.info("Select at least one mode, provenance origin, and two distinct stops.")
        elif view == "Peak & expenditure":
            st.subheader("Stored peak/off-peak aggregates and commuting expenditure")
            week_days = st.number_input("Commuting days per week", 1, 7, 5)
            month_days = st.number_input("Commuting days per month", 1, 31, 24)
            st.caption("Weekly/monthly totals use the explicitly configured commute days and round-trip multiplier. Fare status is retained.")
            profile = st.selectbox("Journey preference", ("FASTEST", "LOW_COST", "MIN_TRANSFER", "BALANCED"))
            rows = fetch_analytics(selected_origins, selected_modes, "PEAK") + fetch_analytics(selected_origins, selected_modes, "OFF_PEAK")
            if rows:
                st.dataframe([{"route": r[0], "mode": r[1], "period": r[2], "measurement_type": r[3],
                               "mean_duration_min": r[4], "heuristic_stability": r[6], "data_origin": r[7]}
                              for r in rows], use_container_width=True)
            if origin_id and destination_id and selected_modes and selected_origins:
                _, standard_plans, _, _, _, standard_timetables = _load_plans(
                    origin_id, destination_id, selected_modes, selected_origins, period, False)
                _, card_plans, _, _, _, _ = _load_plans(
                    origin_id, destination_id, selected_modes, selected_origins, period, True)
                if standard_plans:
                    ranked = run_preference_scenario(standard_plans, profile, standard_timetables)
                    preferred_plans = tuple(item.journey for item in ranked.recommendations)
                    st.caption(f"Recommendation profile: {profile} — Phase 6 scorer ranking.")
                    _render_plans(preferred_plans, standard_timetables, commuting_days_week=week_days,
                                  commuting_days_month=month_days)
                    selected_plan = preferred_plans[0]
                    standard_cost = expenditure_for_plan(selected_plan, commuting_days_per_week=week_days,
                                                         commuting_days_per_month=month_days, query_date=date.today())
                    matching_card = next((item for item in card_plans
                                          if item.route_identity == selected_plan.route_identity), None)
                    card_cost = (expenditure_for_plan(matching_card, commuting_days_per_week=week_days,
                                                       commuting_days_per_month=month_days, query_date=date.today())
                                 if matching_card else calculate_commuting_expenditure(
                                     (), configuration=CommutingConfiguration(week_days, month_days),
                                     query_date=date.today()))
                    st.pyplot(plot_monthly_expenditure(standard_cost, card_cost), clear_figure=True)
                    st.caption("Smart-card comparison applies only explicit eligible discounts from the selected fare rules; unavailable stays unavailable.")
                else:
                    st.info("Fare totals are unavailable because no eligible same-route journey was found.")
            st.caption("Peak/off-peak values are stored aggregates; they are not reclassified from invented timestamps.")
        else:
            st.subheader("Interactive deterministic scenarios")
            if origin_id and destination_id and selected_modes and selected_origins:
                inputs, plans, stops, routes, route_stops, timetables = _load_plans(
                    origin_id, destination_id, selected_modes, selected_origins, period, smart_card)
                reduction = st.slider("Headway reduction (%)", 0, 80, 10)
                source_timetables = tuple(item for item in timetables if item.period_type in (period, "ALL_DAY"))
                if source_timetables:
                    result = run_headway_scenario(source_timetables, reduction)
                    st.success(f"SCENARIO {result.metadata.scenario_id}: deterministic headway adjustment; source records {', '.join(result.metadata.provenance)}")
                    st.dataframe([{"timetable_id": item.timetable_id,
                                   "baseline_headway_min": str(item.headway_minutes) if item.headway_minutes is not None else "UNAVAILABLE",
                                   "scenario_headway_min": str(adjusted.headway_minutes) if adjusted.headway_minutes is not None else "UNAVAILABLE",
                                   "baseline_wait_min": result.baseline_wait_minutes[item.timetable_id],
                                   "scenario_wait_min": result.expected_wait_minutes[item.timetable_id]}
                                  for item, adjusted in zip(result.source_timetables, result.scenario_timetables)],
                                 use_container_width=True)
                else:
                    st.info("Headway scenario unavailable: no matching timetable source records.")
                radius = st.slider("Nearby-stop candidate radius (m)", 100, 2000, 500, step=50)
                stop_records = tuple(row_to_stop(row) for row in fetch_stop_records(selected_modes, selected_origins))
                if stop_records:
                    directory = StopDirectory(stop_records)
                    radius_result = run_walking_radius_scenario(directory, origin_id, radius)
                    st.caption(f"SCENARIO candidate discovery: {radius_result.metadata.provenance}; candidates are not verified pedestrian links.")
                    st.write([{"stop": item.nearby_stop.stop_name, "distance_m": item.distance_m,
                               "data_origin": item.nearby_stop.data_origin,
                               "verified_pedestrian_connection": False}
                              for item in radius_result.scenario.candidates])
                profile = st.selectbox("Preference profile", ("FASTEST", "LOW_COST", "MIN_TRANSFER", "BALANCED"))
                if plans:
                    preference_result = run_preference_scenario(plans, profile, timetables)
                    st.caption(f"SCENARIO preference ranking: {profile}; {len(preference_result.recommendations)} recorded journey candidates.")
                    st.write([{"rank": item.ranking_position, "routes": item.journey.route_ids,
                               "score": item.composite_score} for item in preference_result.recommendations])
                else:
                    st.info("Preference scenario unavailable without eligible recorded route candidates.")
                st.markdown("**Custom preference weights** (each weight is normalized by the Phase 6 scorer)")
                weight_columns = st.columns(5)
                weight_names = ("duration", "cost", "walking", "transfers", "stability")
                custom_weights = {
                    name: weight_columns[index].slider(name.title(), 0.0, 1.0, 0.2, 0.05,
                                                       key=f"custom_weight_{name}")
                    for index, name in enumerate(weight_names)
                }
                if plans and sum(custom_weights.values()) > 0:
                    custom_ranked = run_custom_weights_scenario(
                        plans, **custom_weights, timetables=timetables)
                    st.caption("SCENARIO custom-weight ranking; weights are normalized by their positive total.")
                    st.write([{"rank": item.ranking_position, "routes": item.journey.route_ids,
                               "score": item.composite_score,
                               "normalized_weights": dict(item.normalized_weights)}
                              for item in custom_ranked])
                elif plans:
                    st.info("Set at least one preference weight above zero.")
            else:
                st.info("Select recorded endpoints, modes, and data origins to load scenario source records.")
            st.subheader("Category B data structures")
            st.json(run_dsa_demos())
        st.caption("Selected data_origin: " + (", ".join(selected_origins) if selected_origins else "none") +
                   (" — synthetic included" if "synthetic" in selected_origins else " — synthetic excluded"))
    except (DatabaseConfigError, DatabaseConnectionError) as exc:
        st.error(f"Analytics database unavailable: {exc}")
    except Exception as exc:
        st.error(f"Unable to load dashboard data ({type(exc).__name__}). Details are omitted to protect configuration data.")


if __name__ == "__main__":
    main()
