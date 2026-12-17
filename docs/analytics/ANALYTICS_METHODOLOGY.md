# Analytics & Modeling Methodology — Routify

**Modeling Paradigm:** Deterministic Transportation Analytics & Multi-Criteria Decision Scoring  
**Machine Learning Policy:** Routify does **not** use ML model training; no suitably labelled historical Ahmedabad ridership/GPS telemetry dataset exists, and inventing an unnecessary ML layer is explicitly avoided.

---

## 1. Strict Data-Type Separation Rules

Routify strictly separates four distinct time/data categories across database storage, NumPy calculations, and Matplotlib/Streamlit charts. **They must never be plotted on the same axis or aggregated into a single blended value without explicit series labels:**

1. **Actual Measured Travel Duration (`measured`):** Empirical observed travel times (only present if genuinely collected and verified in field/audit logs).
2. **Scheduled Duration (`scheduled`):** Published operator or GTFS timetable stop-to-stop travel times (`stop_times.txt` / official GMRC/AJL schedules).
3. **Headway-Derived Waiting Estimates (`headway_estimated`):** Deterministic waiting times derived mathematically from scheduled headways or documented fallback speeds when timetable deltas are absent (`is_estimated = true`).
4. **Synthetic Scenario Data (`synthetic`):** Reproducible simulated runs generated via fixed RNG seed (`seed=42`) in `data/synthetic/` for stress-testing and what-if exploration.

---

## 2. Pipeline Separation of Concerns

1. **Data Acquisition (Phase 1):** Source verification, GTFS/OSM extraction, official Metro/BRTS/AMTS transcription with `source_record_id`.
2. **Data Cleaning & Validation (Phase 2):** Deduplication, bounding-box filtering, sequence verification, strict separation of `processed/` vs `synthetic/`.
3. **Route Calculation (Phase 6):** Deterministic multimodal graph pathfinding and segment assembly.
4. **Numerical Processing & Statistical Analysis (Phase 7):** NumPy vectorized computation over explicitly tagged vectors.
5. **Visualization & Scenario Simulation (Phases 8–9):** Matplotlib figures and Streamlit interactive sensitivity experiments.

---

## 3. Metric Specifications (Definition, Inputs, Units, Missing-Data Rule, Classification & Reproducible Test Case)

### Metric 1: Segment & Total Walking Distance and Duration
- **Mathematical Definition:**
  $$D_{\text{walk}}(J) = \sum_{w \in S_{\text{walk}}} d_w, \qquad T_{\text{walk}}(J) = \sum_{w \in S_{\text{walk}}} \frac{d_w / 1000}{v_{\text{walk}}} \times 60$$
  where $d_w = d_{\text{OSM}}(w)$ if OSM/manual footway distance is present, else $d_w = c \cdot d_{\text{Haversine}}(w)$ with circuity factor $c = 1.25$ and default walk speed $v_{\text{walk}} = 4.5\text{ km/h}$.
- **Input Data Requirements:** Origin/destination stop coordinates (`lat`, `lon`) or verified OSM/manual `walk_distance_m`.
- **Units:** Distance in meters (`m`); duration in minutes (`min`).
- **Missing-Data Handling:** If OSM footway distance is missing, fall back to Haversine $\times 1.25$ and tag `distance_method = 'HAVERSINE_CIRCUITY'`. Reject `d_w < 0` or non-finite coordinates.
- **Classification:** **Estimated** (`walk_estimated` unless `MANUAL_MEASURED`).
- **Reproducible Test Case:** $d_w = 450\text{ m}$, $v_{\text{walk}} = 4.5\text{ km/h}$ $\Rightarrow$ $T_{\text{walk}} = (0.450 / 4.5) \times 60 = \mathbf{6.00\text{ min}}$.

### Metric 2: Headway-Derived Waiting Time
- **Mathematical Definition:**
  Under uniform random commuter arrival assumptions for scheduled headway $H_s$:
  $$T_{\text{wait}}(s) = \min\left(\frac{H_s}{2},\; T_{\text{wait,cap}}\right), \qquad T_{\text{wait,total}}(J) = \sum_{s \in S_{\text{transit}}} T_{\text{wait}}(s)$$
  (default $T_{\text{wait,cap}} = 30.0\text{ min}$).
- **Input Data Requirements:** Route `headway_minutes` for selected `day_type` and `period_type` (`PEAK`/`OFF_PEAK`).
- **Units:** Minutes (`min`).
- **Missing-Data Handling:** Never substitute `0.0` for missing headways. If a route lacks `PEAK`/`OFF_PEAK` split (e.g., `mdb-3131` single `calendar.txt`), derive headway from `stop_times.txt` trip intervals or use documented mode default and set `is_estimated = true`.
- **Classification:** **Estimated** (`headway_estimated`).
- **Reproducible Test Case:** Two transit segments with $H_1 = 8\text{ min}$ and $H_2 = 12\text{ min}$ $\Rightarrow$ $T_{\text{wait}} = (8/2) + (12/2) = 4.0 + 6.0 = \mathbf{10.00\text{ min}}$.

### Metric 3: Total Journey Duration
- **Mathematical Definition:**
  $$T_{\text{total}}(J) = \sum_{w \in S_{\text{walk}}} T_{\text{walk}}(w) + \sum_{s \in S_{\text{transit}}} \left(T_{\text{wait}}(s) + T_{\text{ride}}(s)\right)$$
  where $T_{\text{ride}}(s)$ is summed from `scheduled_segment_minutes`.
- **Input Data Requirements:** Walk segment durations, transit segment scheduled ride durations, and headway wait times.
- **Units:** Minutes (`min`).
- **Missing-Data Handling:** Missing segment ride times fall back to $(d_{\text{seg,km}} / v_{\text{fallback}}) \times 60$ and mark `is_estimated = true`.
- **Classification:** **Hybrid Scheduled + Estimated** (ride component `scheduled` when from timetable; wait/walk components `headway_estimated` / `walk_estimated` — itemized separately in UI and charts).
- **Reproducible Test Case:** Walk $= 6.0\text{ min}$, Wait $= 4.0\text{ min}$, Ride $= 22.5\text{ min}$ $\Rightarrow$ $T_{\text{total}} = \mathbf{32.50\text{ min}}$.

### Metric 4: Transfer Count & Transfer Penalty
- **Mathematical Definition:**
  $$\text{Transfers}(J) = \max(0, |S_{\text{transit}}| - 1), \qquad P_{\text{transfer}}(J) = \lambda_{\text{transfer}} \cdot \text{Transfers}(J)$$
  (default $\lambda_{\text{transfer}} = 5.0\text{ min/transfer}$).
- **Input Data Requirements:** Ordered `JourneySegments` list.
- **Units:** Integer count (`transfers`); penalty in perceived minutes (`min`).
- **Missing-Data Handling:** Empty transit segment list is rejected with validation error.
- **Classification:** **Measured/Exact structural count** (`Transfers`); **Estimated** (`P_transfer` behavioral penalty).
- **Reproducible Test Case:** `WALK -> AMTS -> WALK -> METRO` has $|S_{\text{transit}}| = 2$ $\Rightarrow$ $\text{Transfers} = \mathbf{1}$, $P_{\text{transfer}} = \mathbf{5.0\text{ min}}$.

### Metric 5: Transportation Expenses & Monthly Commuting Expenditure
- **Mathematical Definition:**
  $$C_{\text{trip}}(J) = \sum_{s \in S_{\text{transit}}} F(s) \cdot \left(1 - u_{\text{sc}} \cdot \frac{\delta_s}{100}\right), \qquad C_{\text{monthly}}(J) = C_{\text{trip}}(J) \times 2 \times D_{\text{month}}$$
  where $F(s)$ is looked up from active `FareRules`, $u_{\text{sc}} \in \{0, 1\}$ indicates Smart Card/NCMC usage, $\delta_s$ is verified `smart_card_discount_pct`, and $D_{\text{month}}$ is user-configured commute days/month (default `24`).
- **Input Data Requirements:** Active `FareRules` (`effective_from <= query_date <= effective_to`), `uses_smart_card`, `D_month`.
- **Units:** Indian Rupees (`₹ INR`).
- **Missing-Data Handling:** If an operator's fare rule for a distance/zone is unverified/missing, raise `MissingFareRuleError` or explicitly tag `fare_is_estimated = true` rather than silently reporting `₹0`.
- **Classification:** **Scheduled/Tariff-Exact** when matched to verified `FareRules`; **Estimated** if fallback slab used.
- **Reproducible Test Case:** Segment 1 fare `₹10`, Segment 2 fare `₹15` with `10%` discount on Segment 2 ($u_{\text{sc}} = 1$), $D_{\text{month}} = 24$ $\Rightarrow$ $C_{\text{trip}} = 10 + 13.50 = \mathbf{₹23.50}$, $C_{\text{monthly}} = 23.50 \times 2 \times 24 = \mathbf{₹1128.00}$.

### Metric 6: Statistical Duration Aggregates (Mean, Median, Standard Deviation, Peak Delta)
- **Mathematical Definition (NumPy over homogeneous vector $\mathbf{x} = [x_1, \dots, x_n]$):**
  $$\bar{x} = \frac{1}{n}\sum_{i=1}^n x_i \text{ (`np.mean`)}, \qquad \tilde{x} = \text{`np.median`}(\mathbf{x}), \qquad s = \sqrt{\frac{1}{n-1}\sum_{i=1}^n (x_i - \bar{x})^2} \text{ (`np.std(ddof=1)` if } n>1 \text{ else } 0)$$
  $$\Delta_{\text{peak}} = \bar{T}_{\text{peak}} - \bar{T}_{\text{off-peak}}, \qquad \Delta_{\text{peak}}\% = \frac{\Delta_{\text{peak}}}{\bar{T}_{\text{off-peak}}} \times 100$$
- **Input Data Requirements:** Non-empty 1D numeric array of uniform `measurement_type` (never mixing `measured`, `scheduled`, and `synthetic` in one vector).
- **Units:** Minutes (`min`) or percentage (`%`).
- **Missing-Data Handling:** Filter/reject `NaN` prior to aggregation and report excluded count; return `0.0` std-dev when $n = 1$ (avoiding `ddof=1` division-by-zero `NaN`); if $\bar{T}_{\text{off-peak}} = 0$, return `None` for percentage delta.
- **Classification:** Derived summary matching the input vector's `measurement_type`.
- **Reproducible Test Case:** $\mathbf{x} = [30.0, 35.0, 40.0, 55.0]\text{ min}$ $\Rightarrow$ `mean = 40.00 min`, `median = 37.50 min`, `std(ddof=1) = 10.8012 min`. With $\bar{T}_{\text{peak}} = 44.0$, $\bar{T}_{\text{off-peak}} = 40.0$ $\Rightarrow$ $\Delta_{\text{peak}} = +4.00\text{ min}$ (`+10.0%`).

### Metric 7: Heuristic Journey Stability Indicator ($H_{\text{stab}} \in [0, 100]$)
- **Important Methodological Rule:** Routify does **not** assign arbitrary static reliability scores asserting that Metro is inherently more reliable than BRTS or AMTS, and **does not** claim that this indicator predicts actual delays or real-world on-time performance.
- **Distinction from Empirical Reliability:** Because historical observed vehicle delay data is unavailable in Phase 0/1, this metric is a **Heuristic Journey Stability Indicator** computed from configurable design assumptions ($\alpha, \beta, \gamma, H_{\text{ref}}, H_{\text{fallback}}$)—**not** an empirically calibrated or statistically validated reliability measurement. Future empirical reliability analysis (Case B) remains separate and conditional on acquiring verified observed delay datasets.
- **Mathematical Definition:**
  - Let $S_{\text{known}} = \{s \in S_{\text{transit}} \mid H_s \text{ is present}\}$ and $p_{\text{est}}(J) = \frac{|S_{\text{transit}}| - |S_{\text{known}}|}{|S_{\text{transit}}|}$ be the fraction of transit segments with missing or fallback-estimated headways.
  - Define effective mean scheduled headway $\bar{H}_{\text{eff}}(J)$ strictly over **mean scheduled headway** (not variance/dispersion):
    $$\bar{H}_{\text{eff}}(J) = \begin{cases} \dfrac{1}{|S_{\text{known}}|}\displaystyle\sum_{s \in S_{\text{known}}} H_s, & \text{if } |S_{\text{known}}| > 0 \\[8pt] H_{\text{fallback}}, & \text{if } |S_{\text{known}}| = 0 \text{ (all segment headways unavailable)} \end{cases}$$
  - Compute the **Heuristic Journey Stability Indicator**:
    $$H_{\text{stab}}(J) = \text{clip}\left(100 - \alpha \cdot \text{Transfers}(J) - \beta \cdot \max\left(0,\; \bar{H}_{\text{eff}}(J) - H_{\text{ref}}\right) - \gamma \cdot p_{\text{est}}(J),\; 0,\; 100\right)$$
    with configurable design-assumption defaults: $H_{\text{ref}} = 10.0\text{ min}$, $H_{\text{fallback}} = 20.0\text{ min}$, $\alpha = 10.0$ per transfer, $\beta = 1.0$ per minute above $H_{\text{ref}}$, and $\gamma = 5.0$.
  - *Separate Future Empirical Reliability (Conditional on Observed Data):* Only if verified historical delay observations are later obtained, compute $R_{\text{emp}} = 100 \times (1 - \min(1, s_{\text{obs}} / \bar{T}_{\text{obs}}))$ in a separate `measured` column—never blended with $H_{\text{stab}}$.
- **Input Data Requirements:** Segment scheduled headways $H_s$ (when available), `Transfers(J)`, and `is_estimated` flags.
- **Units:** Dimensionless index `[0, 100]`.
- **Missing-Data Handling:** Partial missing headways exclude missing segments from $\bar{H}_{\text{eff}}(J)$ while increasing $p_{\text{est}}(J)$. When **all** segment headways are unavailable ($|S_{\text{known}}| = 0$), $\bar{H}_{\text{eff}}(J)$ uses the conservative $H_{\text{fallback}} = 20.0\text{ min}$, $p_{\text{est}}(J) = 1.0$, and the output is flagged `stability_basis = 'fallback_all_headways_missing'`.
- **Classification & UI Labeling:** **Heuristic / Estimated** — UI and dashboard labels must display `Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)`.
- **Reproducible Test Cases:**
  - *Case 1 (All headways available):* 1 transfer, $\bar{H}_{\text{eff}} = 15.0\text{ min}$, $p_{\text{est}} = 0$ $\Rightarrow$ $H_{\text{stab}} = 100 - 10(1) - 1(15 - 10) - 0 = \mathbf{85.00}$.
  - *Case 2 (All segment headways unavailable):* 1 transfer, $|S_{\text{known}}| = 0$, $H_{\text{fallback}} = 20.0\text{ min}$, $p_{\text{est}} = 1.0$ $\Rightarrow$ $H_{\text{stab}} = 100 - 10(1) - 1(20 - 10) - 5(1.0) = \mathbf{75.00}$ (flagged `fallback_all_headways_missing`).

### Metric 8: Composite Multi-Criteria Route Performance Score ($S_{\text{perf}} \in [0, 100]$)
- **Mathematical Definition:**
  Across candidate routes $J_1, \dots, J_k$ for an origin–destination query, each metric $M \in \{T_{\text{total}}, C_{\text{trip}}, D_{\text{walk}}, \text{Transfers}, H_{\text{stab}}\}$ is min-max normalized across the candidate set (handling $\max = \min$ cleanly as `0.0` normalized penalty):
  $$\tilde{M}_i = \frac{M_i - \min_j M_j}{\max_j M_j - \min_j M_j} \quad (\text{cost criteria}), \qquad \tilde{H}_{S,i} = \frac{\max_j H_{\text{stab},j} - H_{\text{stab},i}}{\max_j H_{\text{stab},j} - \min_j H_{\text{stab},j}} \quad (\text{stability penalty})$$
  $$\text{Penalty}(J_i) = w_T \tilde{T}_i + w_C \tilde{C}_i + w_W \tilde{D}_{W,i} + w_X \tilde{X}_i + w_S \tilde{H}_{S,i}, \qquad S_{\text{perf}}(J_i) = 100 \cdot \left(1 - \text{Penalty}(J_i)\right)$$
  with non-negative user preference weights normalized so $w_T + w_C + w_W + w_X + w_S = 1$.
- **Input Data Requirements:** Candidate route metrics + user preference weights.
- **Units:** Dimensionless score `[0, 100]` (higher = better match to user preferences).
- **Missing-Data Handling:** If candidate set size $k = 1$, normalized penalty is `0.0` and $S_{\text{perf}} = 100.0$.
- **Classification:** **Estimated / Decision-Support Index**.
- **Reproducible Test Case:** Two routes with $T = [30, 45]$, $C = [20, 10]$, equal walk/transfers/stability, and weights $w_T = 0.6, w_C = 0.4, w_W=w_X=w_S=0$:
  - Route 1: $\tilde{T}_1 = 0, \tilde{C}_1 = 1 \Rightarrow \text{Penalty}_1 = 0.4 \Rightarrow S_{\text{perf}} = \mathbf{60.0}$.
  - Route 2: $\tilde{T}_2 = 1, \tilde{C}_2 = 0 \Rightarrow \text{Penalty}_2 = 0.6 \Rightarrow S_{\text{perf}} = \mathbf{40.0}$.

---

## 4. Scenario Simulation Design (Phase 9)

All scenario comparisons use **preference-preset or operational-parameter perturbations** (never demographic user categories like `student`/`professional`):
1. **Headway Sensitivity Scenario:** Perturb headway by $\pm \Delta\%$ and measure effect on $T_{\text{total}}$ and $H_{\text{stab}}$.
2. **Smart Card / Tariff Scenario:** Compare standard cash vs. Smart Card/NCMC expenditure across configurable monthly trip counts (`10`–`30` days).
3. **Preference Preset Comparison:** Compare ranking shifts across presets (`FASTEST`, `LOW_COST`, `MIN_TRANSFER`, `BALANCED`).
4. **Transfer Walk Radius Scenario:** Compare reachable multimodal connections under walk radii (`300 m`, `500 m`, `800 m`)—strictly journey walking distance only.
