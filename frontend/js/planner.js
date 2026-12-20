/**
 * Routify — Location-based & stop-to-stop multimodal journey planner.
 *
 * Strictly preserves:
 * - No fabricated stops, routes, fares, walking paths, or pedestrian links.
 * - Unavailable fares remain explicitly "Unavailable" (never ₹0).
 * - Stability indicator stays labelled heuristic & estimated.
 * - Nominatim searches fire strictly on explicit button click (no keystroke autocomplete).
 * - Safe DOM construction (textContent / createEl only — zero innerHTML).
 */

import { apiDelete, apiGet, apiPost } from "./api.js";
import { renderJourneyTimeline, renderJourneyUnavailableState } from "./journey_view.js";
import {
  applyFieldErrors,
  clearFormErrors,
  confirmAction,
  createEl,
  enableInteractiveSubmit,
  ensureStatusRegion,
  formatBackendError,
  showStatusBanner,
} from "./ui.js";

const VALID_PERIODS = new Set(["PEAK", "OFF_PEAK"]);
const AHMEDABAD_CENTER = [23.03, 72.58];
const AHMEDABAD_ZOOM = 12;

export function validatePlannerInput(input = {}) {
  const errors = {};
  const origin = String(input.origin ?? "").trim();
  const destination = String(input.destination ?? "").trim();
  const period = String(input.period ?? "").trim().toUpperCase();

  if (!origin) {
    errors.origin = "Select an origin stop.";
  }
  if (!destination) {
    errors.destination = "Select a destination stop.";
  }
  if (origin && destination && origin === destination) {
    errors.destination = "Destination stop must be different from origin stop.";
  }
  if (!VALID_PERIODS.has(period)) {
    errors.period = "Select either PEAK or OFF_PEAK.";
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      origin_stop_id: origin,
      destination_stop_id: destination,
      period_type: period,
      uses_smart_card: Boolean(input.uses_smart_card),
    },
  };
}

function isFiniteCoord(value, min, max) {
  return typeof value === "number" && Number.isFinite(value) && value >= min && value <= max;
}

export function validateLocationPlannerInput(input = {}) {
  const errors = {};
  const origin = input.origin_location;
  const destination = input.destination_location;
  const period = String(input.period ?? "").trim().toUpperCase();
  const maxWalk = typeof input.max_walk_m === "boolean" || input.max_walk_m === "" || input.max_walk_m === null
    ? NaN
    : Number(input.max_walk_m ?? 1000);

  if (!origin || !isFiniteCoord(origin.latitude, -90, 90) || !isFiniteCoord(origin.longitude, -180, 180)) {
    errors.origin_location = "Select an origin location by search, map click, or current location.";
  }
  if (!destination || !isFiniteCoord(destination.latitude, -90, 90) || !isFiniteCoord(destination.longitude, -180, 180)) {
    errors.destination_location = "Select a destination location by search or map click.";
  }
  if (
    !errors.origin_location &&
    !errors.destination_location &&
    Math.abs(origin.latitude - destination.latitude) < 0.0001 &&
    Math.abs(origin.longitude - destination.longitude) < 0.0001
  ) {
    errors.destination_location = "Destination location must be distinct from origin location.";
  }
  if (!VALID_PERIODS.has(period)) {
    errors.period = "Select either PEAK or OFF_PEAK.";
  }
  if (!Number.isFinite(maxWalk) || maxWalk < 50 || maxWalk > 3000) {
    errors.max_walk_m = "Maximum walking distance must be between 50 m and 3000 m.";
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      origin_location: origin && !errors.origin_location
        ? {
            latitude: origin.latitude,
            longitude: origin.longitude,
            label: origin.label || null,
            provenance: origin.provenance || "user_selected_coordinates",
          }
        : null,
      destination_location: destination && !errors.destination_location
        ? {
            latitude: destination.latitude,
            longitude: destination.longitude,
            label: destination.label || null,
            provenance: destination.provenance || "user_selected_coordinates",
          }
        : null,
      max_walk_m: maxWalk,
      period_type: period,
      uses_smart_card: Boolean(input.uses_smart_card),
    },
  };
}

export function filterStopSuggestions(stops, query) {
  if (!Array.isArray(stops)) return [];
  const needle = String(query ?? "").trim().toLowerCase();
  if (!needle) return stops.slice();
  return stops.filter((stop) => {
    const id = String(stop.stop_id ?? "").toLowerCase();
    const name = String(stop.stop_name ?? "").toLowerCase();
    const mode = String(stop.mode_id ?? "").toLowerCase();
    return id.includes(needle) || name.includes(needle) || mode.includes(needle);
  });
}

export function formatDuration(minutes) {
  if (minutes === null || minutes === undefined || !Number.isFinite(Number(minutes))) {
    return "Unavailable";
  }
  return `${Number(minutes).toFixed(1)} min`;
}

export function formatDistance(metres) {
  if (metres === null || metres === undefined || !Number.isFinite(Number(metres))) {
    return "Unavailable";
  }
  return `${Math.round(Number(metres))} m`;
}

export function formatFareDisplay(amountInr, status = "UNAVAILABLE") {
  const normalizedStatus = String(status ?? "UNAVAILABLE").toUpperCase();
  if (
    amountInr === null ||
    amountInr === undefined ||
    amountInr === "" ||
    normalizedStatus === "UNAVAILABLE"
  ) {
    return "Unavailable";
  }
  const num = Number(amountInr);
  if (!Number.isFinite(num)) {
    return "Unavailable";
  }
  return `₹${num.toFixed(2)} (${normalizedStatus})`;
}

export function formatLocationDisplay(loc) {
  if (!loc || !Number.isFinite(Number(loc.latitude)) || !Number.isFinite(Number(loc.longitude))) {
    return "Not selected";
  }
  const coords = `${Number(loc.latitude).toFixed(5)}, ${Number(loc.longitude).toFixed(5)}`;
  return loc.label ? `${loc.label} (${coords})` : coords;
}

export function formatRouteSummary(option = {}) {
  const modeText = Array.isArray(option.modes) && option.modes.length > 0
    ? option.modes.join(" + ")
    : (option.route_summary ?? "Recorded path");
  const routeIds = Array.isArray(option.route_ids)
    ? option.route_ids.map((id) => String(id ?? "").trim()).filter(Boolean)
    : [];
  if (routeIds.length > 0) {
    return `${modeText} · ${routeIds.join(" → ")}`;
  }
  return modeText;
}

export function formatTransferNote(option = {}) {
  const stops = Array.isArray(option.transfer_stops)
    ? option.transfer_stops.map((id) => String(id ?? "").trim()).filter(Boolean)
    : [];
  if (option.transfer_kind === "SAME_STOP" && stops.length > 0) {
    const basis = option.transfer_time_basis === "BOARDING_HEADWAY_WAIT_ONLY"
      ? " (boarding wait H/2 only)"
      : "";
    return `Same-stop transfer at ${stops.join(", ")}${basis}`;
  }
  if (option.transfer_kind === "DIRECT" || Number(option.transfer_count) === 0) {
    return "Direct (no transfer)";
  }
  return "";
}

export function formatWalkCellText(option = {}) {
  if (option.walk_status === "UNAVAILABLE") {
    return "Unavailable";
  }
  if (option.walk_status === "same_stop_no_walk") {
    return "0 m (same-stop)";
  }
  const distText = formatDistance(option.total_walk_m);
  if (option.total_walk_min !== null && option.total_walk_min !== undefined && Number.isFinite(Number(option.total_walk_min))) {
    return `${distText} (${formatDuration(option.total_walk_min)})`;
  }
  return distText;
}

export function formatRecommendationBadge(option = {}) {
  const primary = option.recommendation_label ?? option.recommendation ?? option.label ?? "Option";
  const extras = Array.isArray(option.also_qualifies_labels)
    ? option.also_qualifies_labels.map((x) => String(x ?? "").trim()).filter(Boolean)
    : [];
  return extras.length > 0 ? `${primary} · also ${extras.join(", ")}` : primary;
}

export function formatSegmentDetail(seg = {}) {
  const isWalk = seg.segment_type === "WALK";
  let labelPrefix = "";
  if (isWalk && seg.walk_kind === "ACCESS") {
    labelPrefix = "Access walk";
  } else if (isWalk && seg.walk_kind === "EGRESS") {
    labelPrefix = "Egress walk";
  } else if (isWalk) {
    labelPrefix = "Walk (estimated)";
  } else {
    labelPrefix = `${seg.mode_id ?? "TRANSIT"} ${seg.route_code ?? seg.route_id ?? ""}`.trim();
  }
  const parts = [
    `${labelPrefix}: ${seg.from_stop_id} → ${seg.to_stop_id}`,
    formatDuration(seg.duration_min),
  ];
  if (seg.wait_min !== null && seg.wait_min !== undefined && Number(seg.wait_min) > 0) {
    parts.push(`Wait ${formatDuration(seg.wait_min)}`);
  }
  parts.push(formatDistance(seg.distance_m));
  if (seg.walk_provenance) {
    parts.push(`Source: ${seg.walk_provenance}`);
  } else {
    parts.push(`Basis: ${seg.duration_basis ?? "unspecified"}`);
  }
  return parts.join(" · ");
}

function populateSelectOptions(select, stops, placeholder, doc) {
  select.replaceChildren(createEl("option", { value: "" }, placeholder, doc));
  for (const stop of stops) {
    const label = `${stop.stop_name} (${stop.mode_id} · ${stop.stop_id})`;
    select.appendChild(createEl("option", { value: stop.stop_id }, label, doc));
  }
}

function renderSegmentList(segments, doc) {
  if (!Array.isArray(segments) || segments.length === 0) {
    return createEl("p", { class: "form-note" }, "No segment breakdown was provided.", doc);
  }
  const list = createEl("ol", { class: "segment-list" }, [], doc);
  for (const seg of segments) {
    list.appendChild(createEl("li", {}, formatSegmentDetail(seg), doc));
  }
  return list;
}

const CATEGORY_DISPLAY_LABELS = {
  BEST_OVERALL: "Best overall",
  FASTEST: "Fastest",
  CHEAPEST: "Cheapest",
  FEWEST_TRANSFERS: "Fewest transfers",
};

const CATEGORY_CLASS_MAP = {
  BEST_OVERALL: "rec-cat-best",
  FASTEST: "rec-cat-fastest",
  CHEAPEST: "rec-cat-cheapest",
  FEWEST_TRANSFERS: "rec-cat-transfers",
};

export function buildRouteSequenceTokens(option = {}) {
  const legs = Array.isArray(option.legs) ? option.legs : [];
  const tokens = [];
  for (const leg of legs) {
    if (!leg || typeof leg !== "object") continue;
    if (leg.leg_type === "ACCESS_WALK" || leg.leg_type === "EGRESS_WALK") {
      if (leg.duration_status === "UNAVAILABLE") {
        tokens.push({ kind: "walk", label: "Walk unavailable" });
      } else {
        const mins = leg.duration_min !== null && leg.duration_min !== undefined && Number.isFinite(Number(leg.duration_min))
          ? `${Math.max(1, Math.round(Number(leg.duration_min)))} min`
          : "";
        tokens.push({ kind: "walk", label: mins ? `Walk ${mins}` : "Walk" });
      }
    } else if (leg.leg_type === "TRANSFER" && leg.is_walking_transfer) {
      tokens.push({ kind: "walk", label: "Walk transfer" });
    } else if (leg.leg_type === "RIDE") {
      const mode = String(leg.mode_id ?? "").toLowerCase();
      const label = leg.display_label || leg.mode_label || "Transit";
      tokens.push({ kind: mode || "transit", label });
    }
  }
  return tokens;
}

export function formatCommuterExplanation(option = {}) {
  const cat = String(option.recommendation_category ?? "").toUpperCase();
  const xfers = Number(option.transfer_count);
  if (cat === "BEST_OVERALL") {
    return "Best balance of travel time, walking, and transfers.";
  }
  if (cat === "FASTEST") {
    return "Shortest complete estimated journey time.";
  }
  if (cat === "CHEAPEST") {
    return "Lowest verified fare.";
  }
  if (cat === "FEWEST_TRANSFERS") {
    return Number.isFinite(xfers) && xfers === 0
      ? "Direct journey with no transfers."
      : "Requires the fewest transfers.";
  }
  return "Available route option based on recorded transit data.";
}

export function formatCommuterDuration(option = {}) {
  if (option.summary?.duration_label) {
    return option.summary.duration_label;
  }
  const dur = option.total_duration_min;
  if (dur === null || dur === undefined || !Number.isFinite(Number(dur))) {
    return "Timing unavailable";
  }
  return `${Math.round(Number(dur))} min (estimated)`;
}

export function formatCommuterWalk(option = {}) {
  if (option.summary?.walk_label) {
    return option.summary.walk_label;
  }
  if (option.walk_status === "UNAVAILABLE") {
    return "Walking route unavailable";
  }
  if (option.walk_status === "same_stop_no_walk") {
    return "No street walk";
  }
  if (option.total_walk_m === null || option.total_walk_m === undefined || !Number.isFinite(Number(option.total_walk_m))) {
    return "Walking route unavailable";
  }
  const m = Number(option.total_walk_m);
  const distText = m >= 1000 ? `${(m / 1000).toFixed(1)} km walk` : `${Math.round(m)} m walk`;
  return option.total_walk_min !== null && option.total_walk_min !== undefined && Number.isFinite(Number(option.total_walk_min))
    ? `${distText} (${Math.max(1, Math.round(Number(option.total_walk_min)))} min)`
    : distText;
}

export function formatCommuterFare(option = {}) {
  if (option.summary?.fare_label) {
    return option.summary.fare_label;
  }
  const status = String(option.fare_status ?? "UNAVAILABLE").toUpperCase();
  const amt = option.total_fare_inr;
  if (status === "UNAVAILABLE" || amt === null || amt === undefined || amt === "" || !Number.isFinite(Number(amt))) {
    return "Fare unavailable";
  }
  if (status === "VERIFIED") {
    return `₹${Number(amt).toFixed(2)} (verified)`;
  }
  if (status === "PROVISIONAL") {
    return `₹${Number(amt).toFixed(2)} (estimated fare)`;
  }
  return "Fare unavailable";
}

export function formatCommuterTransfers(option = {}) {
  if (option.summary?.transfer_label) {
    return option.summary.transfer_label;
  }
  const x = option.transfer_count;
  if (x === null || x === undefined || !Number.isFinite(Number(x))) {
    return "Transfers unavailable";
  }
  const n = Number(x);
  return n === 0 ? "Direct" : (n === 1 ? "1 transfer" : `${n} transfers`);
}

export function selectJourneyFromResponse(currentResponse, planId, optionIndex) {
  if (!currentResponse || typeof currentResponse !== "object") {
    return null;
  }
  if (!planId || currentResponse.plan_id !== planId) {
    return null;
  }
  const recs = Array.isArray(currentResponse.recommendations) ? currentResponse.recommendations : [];
  const match = recs.find((rec) => rec.plan_id === planId && rec.option_index === optionIndex);
  if (!match || !Array.isArray(match.legs) || match.legs.length === 0) {
    return null;
  }
  return match;
}

function dedupeRecommendationList(items) {
  const seen = new Set();
  const out = [];
  for (const item of items) {
    if (!item || typeof item !== "object") continue;
    const key = [
      (Array.isArray(item.route_ids) ? item.route_ids : []).join(","),
      (Array.isArray(item.modes) ? item.modes : []).join(","),
      (Array.isArray(item.transfer_stops) ? item.transfer_stops : []).join(","),
    ].join("|");
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(item);
    if (out.length >= 4) break;
  }
  return out;
}

export function renderOmittedCategories(container, omitted, doc = globalThis.document) {
  if (!container) return;
  if (!Array.isArray(omitted) || omitted.length === 0) {
    container.hidden = true;
    container.replaceChildren();
    return;
  }
  const heading = createEl("strong", {}, "Why some categories are not shown:", doc);
  const list = createEl("ul", {}, [], doc);
  for (const item of omitted) {
    const label = CATEGORY_DISPLAY_LABELS[item.category] ?? item.category ?? "Category";
    list.appendChild(
      createEl("li", {}, `${label}: ${item.reason ?? "Not enough verified data for this journey."}`, doc),
    );
  }
  container.replaceChildren(heading, list);
  container.hidden = false;
}

export function renderRecommendationCards(container, recommendations, doc = globalThis.document, handlers = {}) {
  container.replaceChildren();
  const unique = dedupeRecommendationList(Array.isArray(recommendations) ? recommendations : []);
  if (unique.length === 0) {
    container.appendChild(
      createEl("div", { class: "rec-empty" }, "No suitable journeys matched your selection.", doc),
    );
    return;
  }

  for (const option of unique) {
    const primaryCat = String(option.recommendation_category ?? "").toUpperCase();
    const isBest = primaryCat === "BEST_OVERALL";
    const card = createEl(
      "article",
      {
        class: isBest ? "rec-card rec-card-featured" : "rec-card",
        role: "listitem",
        "data-category": primaryCat || "OPTION",
      },
      [],
      doc,
    );

    // 1. Badges + Duration header
    const badgesWrap = createEl("div", { class: "rec-badges" }, [], doc);
    const primaryLabel = CATEGORY_DISPLAY_LABELS[primaryCat] ?? option.recommendation_label ?? "Recommended option";
    const primaryClass = CATEGORY_CLASS_MAP[primaryCat] ?? "";
    badgesWrap.appendChild(createEl("span", { class: `rec-cat-badge ${primaryClass}`.trim() }, primaryLabel, doc));

    const extraCats = Array.isArray(option.also_qualifies_for) ? option.also_qualifies_for : [];
    for (const ec of extraCats) {
      const code = String(ec ?? "").toUpperCase();
      const ecLabel = CATEGORY_DISPLAY_LABELS[code];
      if (ecLabel) {
        badgesWrap.appendChild(
          createEl("span", { class: `rec-cat-badge ${CATEGORY_CLASS_MAP[code] ?? ""}`.trim() }, ecLabel, doc),
        );
      }
    }

    const durLabel = formatCommuterDuration(option);
    const timingStatus = String(option.summary?.timing_status ?? (option.total_duration_min !== null && option.total_duration_min !== undefined ? "ESTIMATED" : "UNAVAILABLE")).toUpperCase();
    const durSub = timingStatus === "SCHEDULED"
      ? "Scheduled estimate"
      : (timingStatus === "ESTIMATED" ? "Estimated journey duration" : "Live timing unavailable");

    const header = createEl("div", { class: "rec-card-header" }, [
      badgesWrap,
      createEl("div", {}, [
        createEl("p", { class: "rec-duration" }, durLabel, doc),
        createEl("span", { class: "rec-duration-sub" }, durSub, doc),
      ], doc),
    ], doc);
    card.appendChild(header);

    // 2. Compact visual sequence preview from backend legs[] only
    const tokens = buildRouteSequenceTokens(option);
    if (tokens.length > 0) {
      const seq = createEl("div", { class: "rec-sequence", "aria-label": "Journey sequence preview" }, [], doc);
      tokens.forEach((tok, idx) => {
        const badgeCls =
          tok.kind === "walk"
            ? "mode-badge mode-badge-walk"
            : (tok.kind === "amts"
              ? "mode-badge mode-badge-amts"
              : (tok.kind === "brts"
                ? "mode-badge mode-badge-brts"
                : (tok.kind === "metro" ? "mode-badge mode-badge-metro" : "mode-badge")));
        const badge = createEl("span", { class: badgeCls }, tok.label, doc);
        if (idx === 0) {
          seq.appendChild(badge);
        } else {
          seq.appendChild(createEl("span", { class: "rec-seq-step" }, [
            createEl("span", { class: "rec-arrow", "aria-hidden": "true" }, "→", doc),
            badge,
          ], doc));
        }
      });
      card.appendChild(seq);
    }

    // 3. Key commuter metadata (walk, transfers, fare & confidence)
    const fareStatus = String(option.fare_status ?? "UNAVAILABLE").toUpperCase();
    const fareCls =
      fareStatus === "VERIFIED"
        ? "fare-chip fare-chip-verified"
        : (fareStatus === "PROVISIONAL" ? "fare-chip fare-chip-provisional" : "fare-chip fare-chip-unavailable");
    const meta = createEl("p", { class: "rec-meta" }, [
      createEl("span", { class: "rec-meta-item" }, formatCommuterWalk(option), doc),
      createEl("span", { class: "rec-meta-item" }, formatCommuterTransfers(option), doc),
      createEl("span", { class: fareCls }, formatCommuterFare(option), doc),
    ], doc);
    card.appendChild(meta);

    // 4. Plain-English explanation (+ concise schedule honesty note)
    card.appendChild(createEl("p", { class: "rec-reason" }, formatCommuterExplanation(option), doc));
    if (option.summary?.schedule_note) {
      card.appendChild(createEl("p", { class: "rec-schedule-note" }, option.summary.schedule_note, doc));
    }

    // 5. Actions: View journey details (Slice 4 contract) + optional Save / Favourite
    const viewBtn = createEl(
      "button",
      {
        type: "button",
        class: isBest ? "button button-small button-primary-action" : "button button-secondary button-small button-primary-action",
        "data-action": "view-details",
      },
      "View journey details",
      doc,
    );
    viewBtn.addEventListener("click", () => handlers.onSelectJourney?.(option));

    const actions = createEl("div", { class: "rec-actions" }, [
      viewBtn,
      handlers.onSaveHistory
        ? createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "save-history" }, "Save", doc)
        : null,
      handlers.onSaveFavourite
        ? createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "save-favourite" }, "Favourite", doc)
        : null,
    ], doc);
    actions.querySelector('[data-action="save-history"]')?.addEventListener("click", () => handlers.onSaveHistory?.(option));
    actions.querySelector('[data-action="save-favourite"]')?.addEventListener("click", () => handlers.onSaveFavourite?.(option));
    card.appendChild(actions);

    container.appendChild(card);
  }
}

export function renderJourneyAlternatives(container, alternatives, doc = globalThis.document, handlers = {}) {
  return renderRecommendationCards(container, alternatives, doc, handlers);
}

export function initPlannerPage(doc = globalThis.document, api = { get: apiGet, post: apiPost }) {
  const form = doc.querySelector("main form.form-panel");
  const resultsList = doc.querySelector("#recommendations-list");
  if (!form || !resultsList) return;

  form.setAttribute("novalidate", "novalidate");
  const statusRegion = ensureStatusRegion(form, "planner-status", doc);
  const originSelect = form.querySelector("#origin");
  const destSelect = form.querySelector("#destination");
  const locationFieldset = form.querySelector("#location-fieldset");
  const stopFieldset = form.querySelector("#stop-fieldset");
  const maxWalkField = form.querySelector("#max-walk-field");
  const modeLocationBtn = form.querySelector("#mode-location-btn");
  const modeStopsBtn = form.querySelector("#mode-stops-btn");
  const swapBtn = form.querySelector("#swap-endpoints-btn");
  const resultsContext = doc.querySelector("#results-context");
  const walkSummaryNote = doc.querySelector("#walk-summary-note");
  const selectedNotice = doc.querySelector("#selected-journey-notice");
  const omittedBox = doc.querySelector("#omitted-categories-box");
  const overviewSection = doc.querySelector("#planner-overview");
  const detailView = doc.querySelector("#journey-detail-view");
  const win = doc.defaultView ?? globalThis.window;

  const originSearchInput = form.querySelector("#origin-location-search");
  const originSearchBtn = form.querySelector("#origin-search-btn");
  const originResultsList = form.querySelector("#origin-search-results");
  const originDisplay = form.querySelector("#origin-selected-display");
  const originPickBtn = form.querySelector("#origin-pick-map-btn");
  const originGeoBtn = form.querySelector("#origin-geolocate-btn");
  const originClearBtn = form.querySelector("#origin-clear-btn");

  const destSearchInput = form.querySelector("#destination-location-search");
  const destSearchBtn = form.querySelector("#destination-search-btn");
  const destResultsList = form.querySelector("#destination-search-results");
  const destDisplay = form.querySelector("#destination-selected-display");
  const destPickBtn = form.querySelector("#destination-pick-map-btn");
  const destClearBtn = form.querySelector("#destination-clear-btn");

  const mapEl = form.querySelector("#planner-map");

  const submitBtn = form.querySelector('button[type="submit"]');
  enableInteractiveSubmit(form, "Compare journeys");

  let inputMode = locationFieldset ? "LOCATION" : "STOPS";
  let loadedStops = [];
  let originLocation = null;
  let destinationLocation = null;
  let activeMapTarget = "origin";
  let mapInstance = null;
  let originMarker = null;
  let destMarker = null;
  let isPlanning = false;
  let currentPlanResponse = null;
  let selectedJourney = null;

  const getActiveEndpointLabels = () => ({
    originLabel: inputMode === "LOCATION"
      ? (originLocation?.label || "")
      : (originSelect?.selectedOptions?.[0]?.textContent?.replace(/\s*\([^)]*\)\s*$/, "") || ""),
    destinationLabel: inputMode === "LOCATION"
      ? (destinationLocation?.label || "")
      : (destSelect?.selectedOptions?.[0]?.textContent?.replace(/\s*\([^)]*\)\s*$/, "") || ""),
  });

  const showOverview = ({ focusReturn = false } = {}) => {
    if (detailView) {
      detailView.hidden = true;
      detailView.replaceChildren();
    }
    if (overviewSection) {
      overviewSection.hidden = false;
    }
    if (focusReturn) {
      const resultsHeading = doc.querySelector("#results-title");
      resultsHeading?.scrollIntoView?.({ block: "start" });
    }
    // Keep Leaflet map sized properly after toggling visibility.
    if (mapInstance && typeof mapInstance.invalidateSize === "function") {
      globalThis.setTimeout?.(() => mapInstance.invalidateSize(), 50);
    }
  };

  const handleBackFromDetails = () => {
    if (win?.history?.state?.routifyView === "journey-detail" && typeof win.history.back === "function") {
      win.history.back();
      return;
    }
    if (win?.location?.hash === "#journey-details" && typeof win.history?.replaceState === "function") {
      win.history.replaceState(null, "", `${win.location.pathname}${win.location.search}`);
    }
    showOverview({ focusReturn: true });
  };

  const showDetailUnavailable = (title, message) => {
    if (!detailView) return;
    if (overviewSection) overviewSection.hidden = true;
    detailView.hidden = false;
    renderJourneyUnavailableState(
      detailView,
      {
        title,
        message,
        backLabel: "Back to journey planner",
        onBack: handleBackFromDetails,
      },
      doc,
    );
    doc.querySelector("#journey-detail-heading")?.focus?.();
    win?.scrollTo?.(0, 0);
  };

  const openDetailView = (validatedJourney, { pushHistory = true } = {}) => {
    if (!detailView) return;
    const labels = getActiveEndpointLabels();
    if (overviewSection) overviewSection.hidden = true;
    detailView.hidden = false;
    const rendered = renderJourneyTimeline(detailView, validatedJourney, doc, {
      onBack: handleBackFromDetails,
      onSaveHistory: saveHistory,
      onSaveFavourite: saveFavourite,
      originLabel: labels.originLabel,
      destinationLabel: labels.destinationLabel,
    });
    if (pushHistory && rendered && typeof win?.history?.pushState === "function") {
      // Store only lookup pointers — never full journey objects or untrusted data in URL/state.
      win.history.pushState(
        {
          routifyView: "journey-detail",
          planId: validatedJourney.plan_id,
          optionIndex: validatedJourney.option_index,
        },
        "",
        "#journey-details",
      );
    }
    doc.querySelector("#journey-detail-heading")?.focus?.();
    win?.scrollTo?.(0, 0);
  };

  if (detailView && typeof doc.addEventListener === "function") {
    doc.addEventListener("routify:journey-selected", (event) => {
      const candidate = event?.detail?.journey;
      const validated = selectJourneyFromResponse(
        currentPlanResponse,
        candidate?.plan_id,
        candidate?.option_index,
      );
      if (!validated) {
        showDetailUnavailable(
          "Journey details unavailable",
          "This journey is no longer current. Please plan your journey again to view step-by-step details.",
        );
        return;
      }
      openDetailView(validated, { pushHistory: true });
    });
  }

  if (detailView && typeof win?.addEventListener === "function") {
    win.addEventListener("popstate", (event) => {
      const state = event?.state;
      const wantsDetail = state?.routifyView === "journey-detail" || win.location?.hash === "#journey-details";
      if (!wantsDetail) {
        showOverview({ focusReturn: true });
        return;
      }
      const validated = selectJourneyFromResponse(
        currentPlanResponse,
        state?.planId,
        state?.optionIndex,
      );
      if (!validated) {
        showDetailUnavailable(
          "Journey details unavailable",
          "This journey selection is missing or expired. Please plan your journey again to view step-by-step details.",
        );
        return;
      }
      openDetailView(validated, { pushHistory: false });
    });

    // Direct navigation to planner.html#journey-details never trusts URL data or shows a blank screen.
    if (win.location?.hash === "#journey-details") {
      showDetailUnavailable(
        "Journey details unavailable",
        "No active journey was selected. Please enter your origin and destination to plan a journey first.",
      );
    }
  }

  const clearRenderedResults = (message = "Endpoints changed. Click Compare journeys to update recommendations.") => {
    currentPlanResponse = null;
    selectedJourney = null;
    if (detailView && !detailView.hidden) {
      showOverview();
    }
    resultsList.replaceChildren(
      createEl("div", { class: "rec-empty" }, message, doc),
    );
    if (resultsContext) {
      resultsContext.hidden = true;
      resultsContext.replaceChildren();
    }
    if (selectedNotice) {
      selectedNotice.hidden = true;
      selectedNotice.textContent = "";
    }
    if (walkSummaryNote) {
      walkSummaryNote.hidden = true;
      walkSummaryNote.textContent = "";
    }
    if (omittedBox) {
      omittedBox.hidden = true;
      omittedBox.replaceChildren();
    }
  };

  const updateMapButtons = () => {
    if (originPickBtn) {
      originPickBtn.setAttribute("aria-pressed", String(activeMapTarget === "origin"));
      originPickBtn.classList.toggle("button-secondary", activeMapTarget !== "origin");
    }
    if (destPickBtn) {
      destPickBtn.setAttribute("aria-pressed", String(activeMapTarget === "destination"));
      destPickBtn.classList.toggle("button-secondary", activeMapTarget !== "destination");
    }
  };

  const syncLocationUI = () => {
    if (originDisplay) {
      originDisplay.textContent = originLocation
        ? `Origin: ${formatLocationDisplay(originLocation)}`
        : "No origin location selected.";
    }
    if (destDisplay) {
      destDisplay.textContent = destinationLocation
        ? `Destination: ${formatLocationDisplay(destinationLocation)}`
        : "No destination location selected.";
    }
    if (mapInstance && globalThis.L) {
      if (originLocation) {
        if (!originMarker) {
          originMarker = globalThis.L.marker([originLocation.latitude, originLocation.longitude], { draggable: true })
            .addTo(mapInstance)
            .bindPopup("Origin");
          originMarker.on("dragend", (ev) => {
            const pos = ev.target.getLatLng();
            originLocation = { latitude: pos.lat, longitude: pos.lng, label: "Map-selected origin", provenance: "map_selected" };
            syncLocationUI();
            clearRenderedResults();
          });
        } else {
          originMarker.setLatLng([originLocation.latitude, originLocation.longitude]);
        }
      } else if (originMarker) {
        originMarker.remove();
        originMarker = null;
      }

      if (destinationLocation) {
        if (!destMarker) {
          destMarker = globalThis.L.marker([destinationLocation.latitude, destinationLocation.longitude], { draggable: true })
            .addTo(mapInstance)
            .bindPopup("Destination");
          destMarker.on("dragend", (ev) => {
            const pos = ev.target.getLatLng();
            destinationLocation = { latitude: pos.lat, longitude: pos.lng, label: "Map-selected destination", provenance: "map_selected" };
            syncLocationUI();
            clearRenderedResults();
          });
        } else {
          destMarker.setLatLng([destinationLocation.latitude, destinationLocation.longitude]);
        }
      } else if (destMarker) {
        destMarker.remove();
        destMarker = null;
      }
    }
  };

  const setInputMode = (nextMode) => {
    inputMode = nextMode;
    const isLoc = inputMode === "LOCATION";
    if (locationFieldset) locationFieldset.hidden = !isLoc;
    if (stopFieldset) stopFieldset.hidden = isLoc;
    if (maxWalkField) maxWalkField.hidden = !isLoc;
    if (modeLocationBtn) {
      modeLocationBtn.setAttribute("aria-pressed", String(isLoc));
      modeLocationBtn.classList.toggle("button-secondary", !isLoc);
    }
    if (modeStopsBtn) {
      modeStopsBtn.setAttribute("aria-pressed", String(!isLoc));
      modeStopsBtn.classList.toggle("button-secondary", isLoc);
    }
    if (isLoc && mapInstance) {
      globalThis.setTimeout?.(() => mapInstance.invalidateSize(), 50);
    }
    clearRenderedResults("Input mode changed. Click Compare journeys to calculate recommendations.");
  };

  modeLocationBtn?.addEventListener("click", () => setInputMode("LOCATION"));
  modeStopsBtn?.addEventListener("click", () => setInputMode("STOPS"));
  originPickBtn?.addEventListener("click", () => {
    activeMapTarget = "origin";
    updateMapButtons();
  });
  destPickBtn?.addEventListener("click", () => {
    activeMapTarget = "destination";
    updateMapButtons();
  });
  originClearBtn?.addEventListener("click", () => {
    originLocation = null;
    if (originSearchInput) originSearchInput.value = "";
    if (originResultsList) originResultsList.replaceChildren();
    syncLocationUI();
    clearRenderedResults("Origin cleared. Select a new origin and click Compare journeys.");
  });
  destClearBtn?.addEventListener("click", () => {
    destinationLocation = null;
    if (destSearchInput) destSearchInput.value = "";
    if (destResultsList) destResultsList.replaceChildren();
    syncLocationUI();
    clearRenderedResults("Destination cleared. Select a new destination and click Compare journeys.");
  });
  swapBtn?.addEventListener("click", () => {
    if (inputMode === "LOCATION") {
      const tmp = originLocation;
      originLocation = destinationLocation;
      destinationLocation = tmp;
      syncLocationUI();
    } else if (originSelect && destSelect) {
      const tmpVal = originSelect.value;
      originSelect.value = destSelect.value;
      destSelect.value = tmpVal;
    }
    clearRenderedResults("Origin and destination swapped. Click Compare journeys to recalculate.");
  });

  // Explicit user-initiated geocoding search (NO keystroke autocomplete).
  const runLocationSearch = async (target, inputEl, listEl, buttonEl) => {
    const query = String(inputEl?.value ?? "").trim();
    if (query.length < 2) {
      showStatusBanner(statusRegion, {
        kind: "warning",
        title: "Enter at least 2 characters",
        message: "Type an Ahmedabad place or address and click Search.",
      }, doc);
      return;
    }
    if (listEl) listEl.replaceChildren();
    const prevLabel = buttonEl?.textContent ?? "Search";
    if (buttonEl) {
      buttonEl.disabled = true;
      buttonEl.textContent = "Searching...";
    }
    try {
      const response = await api.get(`/api/locations/search?q=${encodeURIComponent(query)}&limit=5`);
      const items = Array.isArray(response?.locations) ? response.locations : [];
      if (items.length === 0) {
        showStatusBanner(statusRegion, {
          kind: "info",
          title: "No matching places found",
          message: "Try a broader Ahmedabad place name or click directly on the map.",
        }, doc);
        return;
      }
      for (const place of items) {
        const pickBtn = createEl("button", { type: "button", class: "button button-secondary button-small" }, "Select", doc);
        const li = createEl("li", {}, [
          createEl("span", {}, `${place.display_name} (${Number(place.latitude).toFixed(4)}, ${Number(place.longitude).toFixed(4)})`, doc),
          pickBtn,
        ], doc);
        pickBtn.addEventListener("click", () => {
          const selected = {
            latitude: place.latitude,
            longitude: place.longitude,
            label: place.display_name,
            provenance: place.provenance || "osm_nominatim_geocoded",
          };
          if (target === "origin") {
            originLocation = selected;
            activeMapTarget = "destination";
          } else {
            destinationLocation = selected;
          }
          if (listEl) listEl.replaceChildren();
          updateMapButtons();
          syncLocationUI();
          clearRenderedResults();
          mapInstance?.setView([selected.latitude, selected.longitude], 14);
        });
        listEl?.appendChild(li);
      }
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    } finally {
      if (buttonEl) {
        buttonEl.disabled = false;
        buttonEl.textContent = prevLabel;
      }
    }
  };

  originSearchInput?.addEventListener("input", () => originResultsList?.replaceChildren());
  destSearchInput?.addEventListener("input", () => destResultsList?.replaceChildren());
  originSearchInput?.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      runLocationSearch("origin", originSearchInput, originResultsList, originSearchBtn);
    }
  });
  destSearchInput?.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      runLocationSearch("destination", destSearchInput, destResultsList, destSearchBtn);
    }
  });
  originSearchBtn?.addEventListener("click", () => runLocationSearch("origin", originSearchInput, originResultsList, originSearchBtn));
  destSearchBtn?.addEventListener("click", () => runLocationSearch("destination", destSearchInput, destResultsList, destSearchBtn));

  originGeoBtn?.addEventListener("click", () => {
    const geo = globalThis.navigator?.geolocation;
    if (!geo || typeof geo.getCurrentPosition !== "function") {
      showStatusBanner(statusRegion, {
        kind: "warning",
        title: "Geolocation unavailable",
        message: "This browser does not provide location access. Search for a place or click on the map.",
      }, doc);
      return;
    }
    geo.getCurrentPosition(
      (position) => {
        originLocation = {
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          label: "Current device location",
          provenance: "browser_geolocation",
        };
        activeMapTarget = "destination";
        updateMapButtons();
        syncLocationUI();
        clearRenderedResults();
        mapInstance?.setView([originLocation.latitude, originLocation.longitude], 14);
        showStatusBanner(statusRegion, {
          kind: "info",
          title: "Current location set",
          message: "Coordinates stay in your browser until you click Compare journeys.",
        }, doc);
      },
      (geoErr) => {
        const msg = geoErr?.code === 1
          ? "Location permission was denied. Search for a place or pick on the map instead."
          : "Unable to determine your current location right now.";
        showStatusBanner(statusRegion, { kind: "warning", title: "Location not used", message: msg }, doc);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  });

  // Initialize Leaflet 1.9.4 map if loaded from CDN.
  if (mapEl && globalThis.L && typeof globalThis.L.map === "function") {
    try {
      mapInstance = globalThis.L.map(mapEl).setView(AHMEDABAD_CENTER, AHMEDABAD_ZOOM);
      globalThis.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "© OpenStreetMap contributors, ODbL v1.0",
      }).addTo(mapInstance);
      mapInstance.on("click", (ev) => {
        const lat = ev.latlng.lat;
        const lng = ev.latlng.lng;
        if (activeMapTarget === "origin") {
          originLocation = { latitude: lat, longitude: lng, label: "Map-selected origin", provenance: "map_selected" };
          activeMapTarget = "destination";
        } else {
          destinationLocation = { latitude: lat, longitude: lng, label: "Map-selected destination", provenance: "map_selected" };
        }
        updateMapButtons();
        syncLocationUI();
        clearRenderedResults();
      });
    } catch {
      mapEl.appendChild(createEl("p", { class: "form-note" }, "Interactive map could not be initialized. Use location search or stop-to-stop mode.", doc));
    }
  } else if (mapEl) {
    mapEl.appendChild(createEl("p", { class: "form-note" }, "Interactive map library unavailable (offline or blocked). Use location search or switch to Stop-to-stop mode.", doc));
  }

  // Progressive autocomplete filter inputs above stop selects (Stop-to-stop mode).
  const attachAutocomplete = (select, filterId, labelText) => {
    if (!select || form.querySelector(`#${filterId}`)) return null;
    const field = select.closest(".field");
    if (!field) return null;
    const search = createEl("input", {
      id: filterId,
      type: "search",
      class: "stop-filter-input",
      placeholder: "Filter stops after data loads",
      "aria-label": labelText,
      autocomplete: "off",
    }, [], doc);
    field.insertBefore(search, select);
    search.addEventListener("input", () => {
      if (loadedStops.length === 0) return;
      const currentValue = select.value;
      const matches = filterStopSuggestions(loadedStops, search.value);
      populateSelectOptions(
        select,
        matches,
        matches.length > 0 ? "Select a matching stop" : "No matching stops",
        doc,
      );
      if (matches.some((s) => s.stop_id === currentValue)) {
        select.value = currentValue;
      }
    });
    return search;
  };

  attachAutocomplete(originSelect, "origin-filter", "Filter origin stops");
  attachAutocomplete(destSelect, "destination-filter", "Filter destination stops");

  // Load stop catalog for stop-to-stop mode.
  (async () => {
    try {
      const response = await api.get("/api/stops");
      const stops = Array.isArray(response) ? response : response?.stops ?? [];
      if (stops.length > 0) {
        loadedStops = stops;
        populateSelectOptions(originSelect, stops, "Choose an origin stop", doc);
        populateSelectOptions(destSelect, stops, "Choose a destination stop", doc);
        showStatusBanner(statusRegion, {
          kind: "info",
          title: "Ready to plan",
          message: `Search/pick locations on the map, or switch to Stop-to-stop (${stops.length} recorded stops loaded).`,
        }, doc);
      } else {
        showStatusBanner(statusRegion, {
          kind: "warning",
          title: "No stops available",
          message: "The backend API responded, but no stop records were returned from PostgreSQL.",
        }, doc);
      }
    } catch (err) {
      const formatted = formatBackendError(err);
      if (err?.isBackendUnavailable) {
        formatted.title = "Stop data unavailable (backend not connected)";
      }
      showStatusBanner(statusRegion, formatted, doc);
    }
  })();

  const saveHistory = async (option) => {
    try {
      const payload =
        option.plan_id !== undefined && option.option_index !== undefined
          ? { plan_id: option.plan_id, option_index: option.option_index }
          : { journey_id: option.journey_id };
      await api.post("/api/history", payload);
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Saved to history",
        message: "This journey was saved to your account history.",
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  };

  const saveFavourite = async (option) => {
    const label = String(globalThis.prompt?.("Enter a short label for this favourite route:", "Daily commute") ?? "").trim();
    if (!label) return;
    try {
      await api.post("/api/favourites", {
        origin_stop_id: option.boarding_stop_id ?? originSelect?.value,
        destination_stop_id: option.alighting_stop_id ?? destSelect?.value,
        route_id: option.primary_route_id ?? null,
        label_name: label,
      });
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Saved to favourites",
        message: `Saved "${label}" to your account favourites.`,
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFormErrors(form);
    if (walkSummaryNote) {
      walkSummaryNote.hidden = true;
      walkSummaryNote.textContent = "";
    }

    const period = form.querySelector("#period")?.value;
    const usesSmartCard = form.querySelector("#smart-card")?.checked;
    let payload;

    if (inputMode === "LOCATION") {
      const locResult = validateLocationPlannerInput({
        origin_location: originLocation,
        destination_location: destinationLocation,
        max_walk_m: form.querySelector("#max-walk-m")?.value,
        period,
        uses_smart_card: usesSmartCard,
      });
      if (!locResult.valid) {
        clearRenderedResults("Fix the location selection before comparing journeys.");
        const firstErr = Object.values(locResult.errors)[0];
        showStatusBanner(statusRegion, {
          kind: "error",
          title: "Select origin and destination locations",
          message: String(firstErr),
        }, doc);
        return;
      }
      payload = locResult.payload;
    } else {
      const stopResult = validatePlannerInput({
        origin: originSelect?.value,
        destination: destSelect?.value,
        period,
        uses_smart_card: usesSmartCard,
      });
      if (!stopResult.valid) {
        clearRenderedResults("Fix the stop selection before comparing journeys.");
        applyFieldErrors(form, stopResult.errors, doc);
        showStatusBanner(statusRegion, {
          kind: "error",
          title: "Check your journey selection",
          message: "Choose two distinct stops and a valid service period.",
        }, doc);
        return;
      }
      payload = stopResult.payload;
    }

    if (isPlanning) return;
    isPlanning = true;
    const prevSubmitText = submitBtn?.textContent ?? "Compare journeys";
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "Planning...";
    }
    try {
      const response = await api.post("/api/journeys/plan", payload);
      currentPlanResponse = response;
      selectedJourney = null;
      const recs = Array.isArray(response?.recommendations)
        ? response.recommendations
        : (Array.isArray(response?.alternatives) ? response.alternatives.slice(0, 4) : []);

      const handleSelectJourney = (option) => {
        const validated = selectJourneyFromResponse(currentPlanResponse, option.plan_id, option.option_index);
        if (!validated) {
          showStatusBanner(statusRegion, {
            kind: "warning",
            title: "Journey unavailable",
            message: "This journey is no longer current. Please run Compare journeys again.",
          }, doc);
          return;
        }
        selectedJourney = validated;
        if (selectedNotice) {
          const routeLabel = buildRouteSequenceTokens(validated).filter((t) => t.kind !== "walk").map((t) => t.label).join(" → ") || "Selected journey";
          selectedNotice.textContent = `Opened journey details for ${routeLabel} (${formatCommuterDuration(validated)}).`;
          selectedNotice.hidden = false;
        }
        if (typeof doc.dispatchEvent === "function" && typeof globalThis.CustomEvent === "function") {
          doc.dispatchEvent(new globalThis.CustomEvent("routify:journey-selected", { detail: { journey: validated } }));
        } else if (detailView) {
          openDetailView(validated, { pushHistory: true });
        }
      };

      renderRecommendationCards(resultsList, recs, doc, {
        onSelectJourney: handleSelectJourney,
        onSaveHistory: saveHistory,
        onSaveFavourite: saveFavourite,
      });
      renderOmittedCategories(omittedBox, response?.omitted_categories, doc);

      if (resultsContext) {
        const origText = inputMode === "LOCATION"
          ? (originLocation?.label || "Selected origin")
          : (originSelect?.selectedOptions?.[0]?.textContent?.replace(/\s*\([^)]*\)\s*$/, "") || "Origin");
        const destText = inputMode === "LOCATION"
          ? (destinationLocation?.label || "Selected destination")
          : (destSelect?.selectedOptions?.[0]?.textContent?.replace(/\s*\([^)]*\)\s*$/, "") || "Destination");
        const periodLabel = period === "PEAK" ? "Peak" : "Off-peak";
        const countLabel = recs.length === 1 ? "1 recommended option" : `${recs.length} recommended options`;
        resultsContext.replaceChildren(
          createEl("strong", {}, `${origText} → ${destText}`, doc),
          createEl("span", {}, `${periodLabel} · ${countLabel}`, doc),
        );
        resultsContext.hidden = false;
      }

      if (walkSummaryNote) {
        walkSummaryNote.hidden = true;
        walkSummaryNote.textContent = "";
      }

      showStatusBanner(statusRegion, {
        kind: recs.length > 0 ? "success" : "warning",
        title: recs.length > 0 ? "Recommendations ready" : "No suitable journeys found",
        message: recs.length > 0
          ? `Showing ${recs.length} distinct recommendation(s). Select any card to view details.`
          : "No valid journey matched your selection within the chosen walking distance. Try adjusting your location or walking limit.",
      }, doc);
    } catch (err) {
      clearRenderedResults("Journey planning failed. Previous results were cleared.");
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    } finally {
      isPlanning = false;
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = prevSubmitText;
      }
    }
  });
}

export function initHistoryPage(doc = globalThis.document, api = { get: apiGet }) {
  const section = doc.querySelector("main .empty-state");
  if (!section) return;
  const statusRegion = ensureStatusRegion(doc.querySelector("main") ?? doc.body, "history-status", doc);

  (async () => {
    try {
      const sessionState = await api.get("/api/auth/session");
      if (!sessionState?.authenticated) return;
      const response = await api.get("/api/history");
      const items = Array.isArray(response) ? response : response?.history ?? [];
      if (items.length === 0) return;

      const wrap = createEl("div", { class: "table-wrap" }, [], doc);
      const table = createEl("table", {}, [
        createEl("caption", {}, "Saved journey history", doc),
        createEl("thead", {}, [
          createEl("tr", {}, [
            createEl("th", { scope: "col" }, "Origin → Destination", doc),
            createEl("th", { scope: "col" }, "Period", doc),
            createEl("th", { scope: "col" }, "Duration", doc),
            createEl("th", { scope: "col" }, "Fare and status", doc),
            createEl("th", { scope: "col" }, "Data origin", doc),
          ], doc),
        ], doc),
      ], doc);
      const tbody = createEl("tbody", {}, [], doc);
      for (const item of items) {
        tbody.appendChild(createEl("tr", {}, [
          createEl("td", {}, `${item.origin_stop_id} → ${item.destination_stop_id}`, doc),
          createEl("td", {}, item.period_type ?? "Unavailable", doc),
          createEl("td", {}, formatDuration(item.total_duration_min), doc),
          createEl("td", {}, formatFareDisplay(item.total_fare_inr, item.fare_status), doc),
          createEl("td", {}, item.data_origin ?? "Unavailable", doc),
        ], doc));
      }
      table.appendChild(tbody);
      wrap.appendChild(table);
      section.replaceWith(wrap);
    } catch (err) {
      if (!err?.isBackendUnavailable && err?.status !== 401) {
        showStatusBanner(statusRegion, formatBackendError(err), doc);
      }
    }
  })();
}

export function initFavouritesPage(doc = globalThis.document, api = { get: apiGet, del: apiDelete }) {
  const section = doc.querySelector("main .empty-state");
  if (!section) return;
  const statusRegion = ensureStatusRegion(doc.querySelector("main") ?? doc.body, "favourites-status", doc);

  (async () => {
    try {
      const sessionState = await api.get("/api/auth/session");
      if (!sessionState?.authenticated) return;
      const response = await api.get("/api/favourites");
      const items = Array.isArray(response) ? response : response?.favourites ?? [];
      if (items.length === 0) return;

      const wrap = createEl("div", { class: "table-wrap" }, [], doc);
      const table = createEl("table", {}, [
        createEl("caption", {}, "Saved favourite routes", doc),
        createEl("thead", {}, [
          createEl("tr", {}, [
            createEl("th", { scope: "col" }, "Label", doc),
            createEl("th", { scope: "col" }, "Origin → Destination", doc),
            createEl("th", { scope: "col" }, "Route", doc),
            createEl("th", { scope: "col" }, "Actions", doc),
          ], doc),
        ], doc),
      ], doc);
      const tbody = createEl("tbody", {}, [], doc);
      for (const fav of items) {
        const removeBtn = createEl("button", { type: "button", class: "button button-secondary button-small" }, "Remove", doc);
        const row = createEl("tr", {}, [
          createEl("td", {}, fav.label_name ?? "Saved route", doc),
          createEl("td", {}, `${fav.origin_stop_id} → ${fav.destination_stop_id}`, doc),
          createEl("td", {}, fav.route_id ?? "Any recorded route", doc),
          createEl("td", {}, [removeBtn], doc),
        ], doc);
        removeBtn.addEventListener("click", async () => {
          const ok = await confirmAction(`Remove favourite "${fav.label_name}"?`, "Remove favourite", doc);
          if (!ok) return;
          try {
            await api.del(`/api/favourites/${encodeURIComponent(String(fav.favourite_id))}`);
            row.remove();
            showStatusBanner(statusRegion, {
              kind: "success",
              title: "Favourite removed",
              message: `Removed "${fav.label_name}".`,
            }, doc);
          } catch (err) {
            showStatusBanner(statusRegion, formatBackendError(err), doc);
          }
        });
        tbody.appendChild(row);
      }
      table.appendChild(tbody);
      wrap.appendChild(table);
      section.replaceWith(wrap);
    } catch (err) {
      if (!err?.isBackendUnavailable && err?.status !== 401) {
        showStatusBanner(statusRegion, formatBackendError(err), doc);
      }
    }
  })();
}
