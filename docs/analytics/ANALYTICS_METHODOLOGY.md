# Analytics & Modeling Methodology — Routify

**Modeling Paradigm:** Deterministic Transportation Analytics & Multi-Criteria Decision Scoring  
**Machine Learning Policy:** Routify does **not** use ML model training; no suitably labelled historical Ahmedabad ridership/GPS telemetry dataset exists, and inventing an unnecessary ML layer is explicitly avoided.

---

## 1. Pipeline Separation of Concerns

1. **Data Acquisition (Phase 1):** Source verification, GTFS/OSM extraction, official Metro/BRTS transcription.
2. **Data Cleaning & Validation (Phase 2):** Deduplication, bounding-box filtering, contiguous sequence verification, strict separation of `processed/` vs `synthetic/`.
3. **Route Calculation (Phase 6):** Deterministic multimodal graph pathfinding and segment assembly (in-vehicle + walk + wait + transfer + fare).
4. **Numerical Processing & Statistical Analysis (Phase 7):** NumPy vectorized aggregation across route alternatives, modes, and time windows.
5. **Visualization & Scenario Simulation (Phases 8–9):** Matplotlib figures and Streamlit interactive "what-if" parameter perturbations.

> **Disclosure Rule:** All travel times, waiting times, and reliability indices are **deterministic schedule/headway-derived estimates**, never real-time arrival predictions.

---

## 2. Core Mathematical & Deterministic Calculations

### A. Segment & Journey Duration
For a candidate journey $J$ consisting of transit segments $s \in S_{\text{transit}}$ and walking segments $w \in S_{\text{walk}}$:

- **Walking duration (minutes):**
  $$T_{\text{walk}}(w) = \frac{d_{\text{walk}}(w)}{v_{\text{walk}}} \times 60$$
  where $d_{\text{walk}}$ is in km (default circuity factor `1.25` applied to Haversine distance when full pedestrian graph is absent) and $v_{\text{walk}} = 4.5\text{ km/h}$ (configurable).
- **Expected waiting duration (minutes):**
  Under uniform random commuter arrival assumptions for deterministic headway $H_s$ (in minutes):
  $$T_{\text{wait}}(s) = \min\left(\frac{H_s}{2},\; T_{\text{wait,cap}}\right)$$
  where $H_s$ differs between `PEAK` and `OFF_PEAK` timetables.
- **In-vehicle duration (minutes):**
  Sum of scheduled segment travel times $\sum t_{\text{seg}}$ (or $\frac{d_{\text{seg}}}{v_{\text{mode}}} \times 60$ when only distance is available, flagged `is_estimated = true`).
- **Total Journey Duration:**
  $$T_{\text{total}}(J) = \sum_{w \in S_{\text{walk}}} T_{\text{walk}}(w) + \sum_{s \in S_{\text{transit}}} \left(T_{\text{wait}}(s) + T_{\text{ride}}(s)\right)$$

### B. Transfer Count & Transfer Penalty
- $\text{Transfers}(J) = \max(0, |S_{\text{transit}}| - 1)$.
- Transfer penalty (effective perceived minutes) adds a configurable friction term $\lambda_{\text{transfer}} \times \text{Transfers}(J)$ (default $\lambda_{\text{transfer}} = 5.0\text{ min/transfer}$) to reflect interchange uncertainty.

### C. Transportation Expenses & Monthly Expenditure
- **Single-journey fare:** Evaluated per transit segment using `FareRules` (`STATION_COUNT` slabs for Metro, `DISTANCE_KM` / zone slabs for BRTS and AMTS), applying `smart_card_discount_pct` when the user enables Smart Card / NCMC.
- **Monthly commuting expenditure:**
  $$C_{\text{monthly}}(J) = C_{\text{trip}}(J) \times 2 \times D_{\text{month}}$$
  where $D_{\text{month}}$ is the user's monthly commute days (default `24` days for students/professionals, configurable in scenario simulator).

### D. Statistical Metrics (NumPy)
Given a NumPy vector $\mathbf{x} = [x_1, x_2, \dots, x_n]$ of simulated or evaluated journey durations / wait times across scenarios or routes:
- **Mean:** `np.mean(x)`
- **Median:** `np.median(x)`
- **Standard Deviation:** `np.std(x, ddof=1)` (for sample $n > 1$, `ddof=0` when $n = 1$)
- **Peak vs. Off-Peak Delta:** $\Delta_{\text{peak}} = \bar{T}_{\text{peak}} - \bar{T}_{\text{off-peak}}$ and percentage overhead $\frac{\Delta_{\text{peak}}}{\bar{T}_{\text{off-peak}}} \times 100$.

### E. Deterministic Route Reliability Index ($R \in [0, 100]$)
Combined from mode baseline reliability $B_m$ (`METRO > BRTS > AMTS` due to dedicated right-of-way vs. mixed traffic), headway dispersion penalty, and transfer risk:
$$R(J) = \text{clip}\left(\bar{B}(J) - \alpha \cdot \text{Transfers}(J) - \beta \cdot \max\left(0, \bar{H}(J) - 10\right),\; 0,\; 100\right)$$
where $\alpha, \beta$ are transparent documented coefficients.

### F. Configurable Multi-Criteria Route Scoring
Across candidate routes $J_1, \dots, J_k$ for the same origin–destination pair, each criterion is min-max normalized onto $[0, 1]$ (lower is better for duration, fare, walking, transfers; higher is better for reliability):
$$\text{Score}(J_i) = w_T \tilde{T}_i + w_C \tilde{C}_i + w_W \tilde{W}_i + w_X \tilde{X}_i + w_R (1 - \tilde{R}_i)$$
with user-configurable non-negative weights normalized so $w_T + w_C + w_W + w_X + w_R = 1$. Lower total penalty score = higher recommended rank (or inverted $100 \times (1 - \text{Score})$ for a 0–100 Route Performance Index).

---

## 3. Handling Missing or Estimated Values

- Missing off-peak headways or segment durations are **never** silently zeroed out (`0` wait time would falsely make slow routes look instant).
- Instead, documented mode defaults are substituted (flagged `is_estimated = True`) and surfaced in both the UI and Streamlit dashboard with clear provenance badges.

---

## 4. Scenario Simulation Design (Phase 9)

The Streamlit dashboard will execute deterministic sensitivity analyses over the NumPy engine without altering database ground truth:
1. **Headway Improvement Scenario:** What happens to total journey time and reliability if AMTS/BRTS peak headway drops by $20\%$?
2. **Smart Card / Pass Adoption Scenario:** Monthly savings across Metro/BRTS/AMTS for 22–26 commute days.
3. **Preference Weight Shift Scenario:** How optimal route ranking changes between "Budget Student" ($w_C = 0.50$) vs. "Time-Sensitive Professional" ($w_T = 0.50$).
4. **Walking Threshold Scenario:** Effect of expanding max interchange walk radius from `300 m` to `600 m` on multimodal connectivity.
