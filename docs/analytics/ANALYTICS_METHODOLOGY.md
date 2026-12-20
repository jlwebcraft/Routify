# Analytics & Modeling Methodology — Routify

**Modeling Paradigm:** Deterministic Transportation Analytics & Multi-Criteria Decision Scoring  
**Machine Learning Policy:** Routify does not use ML model training. No suitably labelled historical Ahmedabad ridership/GPS telemetry dataset exists, and an unnecessary ML layer is out of scope.

---

## 1. Data, Measurement, Component, and Scenario Classifications

Routify keeps these measurement/data categories distinct. Statistical vectors and visual series must be homogeneous by measurement type unless separate, explicitly labelled results are shown:

1. **Measured (`measured`):** Verified observations of actual service or journey performance. No verified observed-delay or historical AVL dataset currently exists; empirical reliability is unavailable.
2. **Scheduled (`scheduled`):** Source-attributed timetable information. The community GTFS snapshot is `PARTIALLY_VERIFIED`, not operator-certified. A scheduled value describes the supplied timetable, not observed performance.
3. **Headway-estimated (`headway_estimated`):** Deterministic waiting-time estimates derived from applicable headway inputs and stated assumptions. Missing headway remains unavailable, never zero.
4. **Synthetic (`synthetic`):** Generated test observations when explicitly produced and tagged as such. `data/synthetic/` is currently empty; the documented seed does not imply that synthetic records exist.

A journey's **measurement type** characterizes its analytic series. Individual journey **components** retain their own basis: transit ride may be `scheduled`, waiting may be `headway_estimated`, and walking duration uses the Phase 6 `walk_estimated` duration basis. Walking distance method/provenance (such as OSM network, Haversine-derived where explicitly supplied, or manual) is separate from both journey measurement type and duration basis.

A deterministic what-if result has separate output classification `SCENARIO`. It is not an observed measurement and does not add a value to the database's existing four-value `JourneyAnalytics.measurement_type` constraint. Generated synthetic test observations remain `SYNTHETIC`; they are not equivalent to a scenario result.

## 2. Pipeline Separation of Concerns

1. Data acquisition and source verification preserve source records and retrieval/effective dates.
2. Data cleaning keeps raw, processed, and synthetic datasets separate and retains verification/provenance labels.
3. Phase 6 constructs journeys and calculates route components.
4. Phase 7 computes deterministic statistics and scenario summaries over explicitly classified inputs.
5. Later visualization and dashboard phases present distinct, labelled series.

## 3. Metric Contracts and Reproducible Cases

### Metric 1: Walking distance and duration

For explicit walking distance $d_w$ in meters and speed $v$ in km/h:

$$T_{walk} = \frac{d_w / 1000}{v} \times 60$$

Phase 6 `calculate_walking_duration` accepts an explicit distance and defaults to 4.5 km/h. It does not infer distance from coordinates; missing distance yields an unavailable result, not zero. Negative or non-finite numeric inputs are rejected. Preserve existing distance method and provenance on explicit transfer edges. The older methodology description of automatic Haversine × 1.25 fallback differs from the implemented Phase 6 explicit-distance behavior; do not change Phase 6 on the basis of the older wording.

Walking duration is a component with `walk_estimated` duration basis. `MANUAL_MEASURED` or another distance method identifies distance provenance; it does not, by itself, make the whole journey's measurement type `measured`.

**Reference case:** 450 m at 4.5 km/h gives 6.00 minutes.

### Metric 2: Headway-derived waiting time

Under Phase 6's uniform-random-arrival assumption, for an available headway $H_s$:

$$T_{wait}(s) = H_s / 2, \qquad T_{wait,total}(J) = \sum_{s \in S_{transit}} T_{wait}(s)$$

Phase 6 `calculate_waiting_time` uses exactly $H/2$ and applies no optional waiting-time cap. This supersedes the older methodology wording that capped waiting at 30 minutes. Missing headway is never zero. Use an applicable sourced headway, or a separately documented and approved derivation; do not invent peak/off-peak headways or operator defaults. A derived headway and its resulting wait remain estimated and retain provenance. The Phase 6 stability fallback is specific to that indicator and cannot supply a waiting-time or statistical observation.

**Reference case:** Headways 8 and 12 minutes produce 4 + 6 = 10 minutes total expected wait.

### Metric 3: Total journey duration

Sum components without erasing their basis:

$$T_{total}(J) = \sum T_{walk} + \sum (T_{wait} + T_{ride})$$

Scheduled ride, headway-estimated wait, and estimated walking duration remain separately inspectable. Missing component values remain unavailable and are not silently substituted with zero.

**Reference case:** Walk 6.0 + wait 4.0 + scheduled ride 22.5 = 32.50 minutes.

### Metric 4: Transfers and transfer penalty

For an ordered journey containing transit segments, transfer count is `max(0, transit_segment_count - 1)`. It is an exact structural count. The methodology's example behavioral penalty is 5.0 perceived minutes per transfer; do not confuse this preference penalty with elapsed time or change Phase 6 scoring behavior under this contract.

**Reference case:** `WALK → AMTS → WALK → METRO` has two transit segments, one transfer, and a 5.0-minute example penalty.

### Metric 5: Fares and commuting expenditure

Money calculations use exact `Decimal` arithmetic. Keep one-way fare, round-trip daily expenditure, weekly expenditure, and monthly expenditure as distinct quantities:

- `one_way_fare`: fare for one journey in one direction.
- `daily_commuting_expenditure = one_way_fare × 2` for a return commute on that same fare basis.
- `weekly_expenditure = daily_commuting_expenditure × commuting_days_per_week`; days per week are configurable and no universal five- or six-day commute is assumed.
- `monthly_expenditure = one_way_fare × 2 × commuting_days_per_month`; default `commuting_days_per_month = 24`, configurable by caller.

Each fare/expenditure result preserves status `VERIFIED`, `PROVISIONAL`, or `UNAVAILABLE`, along with source provenance and effective dates when available. Verified fares may yield verified expenditure. Provisional fares may yield only separately labelled provisional expenditure. Any unavailable fare makes that fare-dependent amount unavailable; never substitute ₹0. Never combine verified and provisional amounts into a total labelled verified. Apply only a verified discount applicable to the specific fare rule and query date.

Current evidence limits: AMTS fare data is unavailable and must not be invented. Community GTFS BRTS fare rules remain partially verified and must not be upgraded to verified. Metro rules marked `REQUIRES_REVIEW` are not verified fare rules. Officially documented Metro CSC/NCMC discounts can be applied only when applicability to the specific journey/rule is established; BRTS has no verified per-ride smart-card percentage discount. The community GTFS underlying municipal data redistribution licence remains unresolved.

**Reference case:** One-way fares ₹10 and ₹15, with a verified 10% discount applicable only to the second leg, yield ₹23.50 one-way and ₹1,128.00 monthly at 24 commute days. The arithmetic example does not establish that any current operator fare input is verified.

P07-T03 accepts explicit fare components or adapts Phase 6 `FareCalculationResult` values; it aggregates already resolved fares and does not select fare products/rules or infer a route fare from its name. Amounts must be finite non-negative `Decimal` values in one currency; aggregation and commute multipliers preserve supplied precision without presentation rounding. `commuting_days_per_week` is required, `commuting_days_per_month` defaults to 24, and the round-trip multiplier is fixed at two. A caller may provide `query_date` to make components outside their effective dates render the entire journey total unavailable. An empty journey or any unavailable component also makes every fare-dependent total unavailable while retaining component metadata. A sum containing any provisional component is provisional. The Phase 6 adapter does not promote results lacking verified review status, trusted source origin, and source-record provenance. A discount is retained only with explicit eligibility and provenance; an applied discount requires a verified fare component. No discount is inferred by this aggregation API.

The fare inputs reflect existing evidence limits: AMTS has no fare data and remains unavailable; BRTS community GTFS amounts are provisional and 2 AJL trip-served stops lack stop-area mappings, so a rule matrix does not establish a fare for every trip; GMRC database rows marked `REQUIRES_REVIEW` remain provisional and do not receive the documented CSC/NCMC discount through Phase 6's fare calculator. Pass products and card fees are not treated as per-trip fares.

### Metric 6: Statistics and percentiles

Statistics operate on one-dimensional numeric observations with one measurement type and one unit. For `n > 1`, sample standard deviation uses `np.std(..., ddof=1)`; for `n = 1`, standard deviation is `0.0`. Percentiles use NumPy's linear convention, `method="linear"`, for the fixed default set P25, P50, P75, P90, and P95. Any future quantile set or method change requires a documented contract update.

Numeric handling is strict:

- `None` is a missing value, not a number and not NaN. Track missing values separately; never convert them to zero.
- NaN is a numeric observation that may be excluded from the statistic. Every result reports the number of excluded NaN observations.
- Positive and negative infinity are rejected.
- Invalid types (including booleans, strings, and arbitrary objects) are rejected.
- If filtering leaves no valid observations, return an explicitly unavailable result, not zero.
- Every numeric statistic returned must be finite. No output may contain NaN or infinity.

For percentage comparison, a zero reference mean makes the percentage delta unavailable (`None`), while the absolute delta may remain available if both means are available.

**Reference case:** `[30, 35, 40, 55]` minutes gives mean 40.00, median 37.50, sample standard deviation approximately 10.8012. Peak mean 44 and off-peak mean 40 give +4.00 minutes and +10.0%.

### Metric 7: Heuristic Journey Stability Indicator

Phase 7 reuses the Phase 6 implementation in `routify.engine.scoring`: `StabilityParameters`, `StabilityIndicator`, and `calculate_stability_indicator`. Do not implement a second stability formula. The function accepts a `JourneyPlan`, optional `Timetables` iterable, `query_date`, `day_type`, `period_type`, and optional `StabilityParameters`. The parameter fields are `reference_headway_min=10.0`, `fallback_headway_min=20.0`, `transfer_penalty=10.0`, `headway_penalty_per_min=1.0`, and `estimate_penalty=5.0`. `StabilityIndicator` exposes `score`, `transit_service_count`, `available_headway_count`, `effective_mean_headway_min`, `estimated_missing_fraction`, `stability_basis`, `classification`, `is_heuristic`, and the exact label. `JourneyScorer.rank` accepts candidate journeys and optional weights, timetables, query date, day type, and period type, returning ordered `JourneyRecommendation` values. Each recommendation exposes composite score, metric scores/availability, stability, ranking position, normalized weights, and explanation.

The existing defaults remain unchanged: `H_ref=10`, `H_fallback=20`, `alpha=10`, `beta=1`, `gamma=5`. Missing headways are excluded from the available-headway mean and included in the missing/estimated fraction; if all are unavailable, this heuristic uses its documented 20-minute fallback and flags its basis. This fallback is not a measured or scheduled headway and must not be reused by other calculations.

Always preserve the label: **Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)**. It is an assumption-based journey heuristic, not empirical service reliability and not a delay prediction. Scheduled timetable information describes planned service. Timetable anomalies indicate data-quality concerns; neither scheduled headways nor anomalies measure observed reliability.

The P07-T04 analytics API delegates `calculate_journey_stability` directly to this Phase 6 implementation and returns its immutable `StabilityIndicator` unchanged. `rank_journey_recommendations` delegates to `JourneyScorer`; it does not normalize or rank independently. `EmpiricalReliabilityResult` explicitly reports `UNAVAILABLE` with a `None` value because no approved observations exist. `validate_measurement_type` recognizes only `measured`, `scheduled`, `headway_estimated`, or `synthetic` as separate journey-series labels; it does not classify or merge segment duration bases or walking estimates.

Empirical reliability is unavailable until an approved observed-delay source, provenance/verification contract, schema, and sufficient observations exist. Do not derive it from schedules or create synthetic empirical reliability scores.

**Reference cases:** With one transfer, mean available headway 15, and no missing fraction, score is 85. With one transfer, all headways missing, fallback 20 and missing fraction 1, score is 75 and basis is `fallback_all_headways_missing`.

### Metric 8: Composite multi-criteria score

Phase 7 reuses Phase 6 `PreferenceWeights` and `JourneyScorer`. The scorer ranks supplied `JourneyPlan` candidates using duration, verified INR fare, walking distance (or configured walking duration), transfers, and the Phase 6 heuristic stability result; recommendations include metric availability and explanations. Only verified fares participate in fare comparison. Phase 7 may expose an analytics-friendly wrapper or summary if it delegates to this scorer. It must not duplicate normalization or composite scoring.

**Reference case:** Two candidates with duration `[30, 45]`, verified cost `[20, 10]`, equal walking/transfers/stability, and weights duration 0.6, cost 0.4, others zero yield scores 60 and 40 under the existing documented example. This remains a contract example for the Phase 6 scorer, not a second Phase 7 formula.

## 4. Peak and Off-Peak Comparison Contract

The initial windows below are configurable **analyst-defined comparison defaults**, not officially published or operator-verified AMTS, BRTS, or Metro peak periods:

| Period | Half-open service-day interval |
|---|---|
| Morning peak | `[07:00, 11:00)` |
| Off-peak | `[11:00, 17:00)` |
| Evening peak | `[17:00, 21:00)` |

Intervals are half-open so every boundary observation belongs to exactly one period: 11:00 is off-peak; 17:00 is evening peak; 21:00 is outside the defined windows. Any observation outside all three intervals is classified `OUTSIDE_DEFINED_WINDOWS`, never silently discarded. Preserve original service-day time, including GTFS times beyond `24:00:00`; do not wrap to an ordinary clock time before cohort assignment. Preserve provenance and measurement type within each cohort. Do not combine scheduled durations and headway-estimated waiting into one unexplained series.

Comparison output must state its aggregation level:

- **Stop-pair:** observations for the same ordered origin/destination stop pair.
- **Route-level:** route-specific observations; route identity and direction remain explicit.
- **Corridor-level:** routes grouped by a documented corridor mapping and aggregation rule.
- **Network-level:** must state weighting and coverage. Do not treat each trip record as an independent representative of passenger experience; report the unit being weighted (for example, route, service, or supplied passenger observations). No passenger-volume weighting is available unless independently sourced.

No operator-defined peak claim may be inferred from these analyst windows. Current GTFS has one uniform seven-day calendar and no weekday/weekend/holiday exceptions. The loaded database has only estimated `DAILY`/`ALL_DAY` bus headways and no Metro timetable rows; official Metro source records do not convert the analyst windows into a loaded or complete multimodal schedule.

The P07-T02 API accepts an explicit `stop_pair`, `route`, or `corridor` grain and requires each observation to carry its caller-supplied `group_id`; it does not infer direction, corridor membership, or route identity from timetable data. It produces separate statistics for every configured cohort, including `OUTSIDE_DEFINED_WINDOWS`, and compares morning/evening means to the named baseline (off-peak by default). Absolute delta is peak mean minus baseline mean; percentage delta is unavailable when the baseline mean is zero. Provenance labels and original service-day times remain attached to each cohort summary. Network-level aggregation is not provided until a population/weighting contract is defined.

## 5. Scenario Contracts

A deterministic what-if result is `SCENARIO`, not an observed measurement. Keep scenario output classification separate from the database's existing `JourneyAnalytics.measurement_type` values (`measured`, `scheduled`, `headway_estimated`, `synthetic`); this documentation does not authorize a schema change. Scenarios never mutate or overwrite transit ground truth.

Each scenario result records a stable deterministic scenario identifier; baseline journey/reference; changed and unchanged parameters; original input provenance; resulting assumptions; baseline comparability; and each metric's availability/status, including estimated or unavailable results. Preserve the original baseline so before/after comparison remains possible. Absolute deltas are emitted only when both values are available; percentage deltas remain unavailable for a zero baseline.

The `WhatIfSimulator` implements three deterministic scenarios. Headway reduction creates copied `Timetable` inputs and derives expected wait using the Phase 6 `H/2` calculator rule; source IDs and scheduled/estimated flags remain attached, and reductions that violate the model's minimum headway are rejected. Walking-radius changes affect eligible geographic candidates only; they do not alter stop coordinates, create graph edges, or create a verified pedestrian path. Missing origin coordinates remain unavailable. Preference presets delegate to the Phase 6 scorer (`FASTEST`, `LOW_COST`, `MIN_TRANSFER`, `BALANCED`) and do not alter journey plans. Each result has a stable hash-based scenario ID, baseline reference, changed/unchanged parameters, provenance, assumptions, per-metric availability, and comparability. No wall-clock timestamp is used, so identical inputs produce identical IDs.

## 6. Source Currency, Verification, and Licensing

The primary AMTS/AJL community GTFS snapshot is `mdb-3131-202610010020.zip`, with feed window 2026-09-30 through 2027-03-29. Its records remain `PARTIALLY_VERIFIED`; the repository's MIT software licence does not establish a licence for underlying municipal transit data, whose redistribution terms remain unresolved. These limitations and the relevant source snapshot/effective dates must remain visible in analytics provenance. Do not change verification status as part of analytics.

BRTS GTFS fare rules retain community provenance and provisional status. Metro fare records marked `REQUIRES_REVIEW` remain provisional/unavailable for fare totals. AMTS fares remain unavailable. Source provenance and effective-date information must be carried through fare and analytic results when present.

## 7. Phase 7 API-Level Invariants

Future Phase 7 APIs must:

- accept explicit units, measurement type, provenance, and applicable effective/query date;
- reject mixed measurement types in a statistical vector and never blend incompatible component bases without explicit, separate outputs;
- distinguish `None`, NaN, infinity, and invalid types as specified in Metric 6;
- report excluded NaN and missing observation counts separately where applicable;
- return unavailable status when no valid observations or required fare/headway/coordinate inputs exist;
- preserve fare status, source provenance, and effective dates;
- delegate stability and composite scoring to Phase 6;
- label scenarios separately without modifying ground truth or database measurement-type constraints;
- avoid describing scheduled data, community GTFS, or heuristic indicators as measured performance.

## 8. Phase 8 Visualizations

`routify.viz` provides headless Matplotlib generators for caller-supplied analytics results and explicitly classified component inputs. The module attaches the Agg canvas directly and does not load datasets, calculate fares, infer missing values, or reinterpret scheduled/headway-estimated values as observed performance. Install the pinned dependency with `python -m pip install -r requirements.txt` (`matplotlib==3.10.0`).

The chart functions are `plot_journey_breakdown`, `plot_cost_duration_tradeoff`, `plot_peak_offpeak_comparison`, `plot_monthly_expenditure`, and `plot_stability_distribution`. They preserve route/group labels, explicit measurement types, source provenance, analyst-defined peak-window framing, and fare status. Labels state minutes or INR. Missing duration or fare values are annotated as unavailable and are never replaced with zero. Fare totals continue to come from P07-T03 `ExpenditureResult` values; the chart does not infer smart-card discounts. Stability observations must be Phase 6 heuristic indicators and are labeled estimated, not empirical reliability or live-delay prediction.

The journey breakdown accepts explicit `Scheduled Ride`, `Headway-Estimated Wait`, and `Estimated Walk` components because the integrated journey plan does not retain enough per-service wait basis to reconstruct this breakdown safely. Callers must supply those component values and their classification; the chart does not derive them from aggregate journey duration. Likewise, cost-duration points are caller-resolved pairs with explicit fare status and measurement type.

Visualization contract tests use synthetic fixtures whose provenance is visibly marked `synthetic:test_visualizations`; those fixtures are not claims about actual Ahmedabad transit performance. Run them with `python -m unittest discover -s tests -p "test_visualizations.py" -v`. The tests render each chart to a non-empty PNG in a temporary directory.
