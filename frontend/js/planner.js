/**
 * Routify Phase 11 — Multimodal journey planner, history & favourites interactions.
 *
 * Strictly preserves:
 * - No fabricated stops, routes, fares, or pedestrian links.
 * - Unavailable fares remain explicitly "Unavailable" (never ₹0).
 * - Stability indicator stays labelled heuristic & estimated.
 * - Safe DOM construction (textContent only).
 */

import { apiDelete, apiGet, apiPost } from "./api.js";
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

function populateSelectOptions(select, stops, placeholder, doc) {
  select.replaceChildren(createEl("option", { value: "" }, placeholder, doc));
  for (const stop of stops) {
    const label = `${stop.stop_name} (${stop.mode_id} · ${stop.stop_id})`;
    select.appendChild(createEl("option", { value: stop.stop_id }, label, doc));
  }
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

export function formatSegmentDetail(seg = {}) {
  const modeText = seg.segment_type === "WALK"
    ? "Walk (estimated)"
    : `${seg.mode_id ?? "TRANSIT"} ${seg.route_code ?? seg.route_id ?? ""}`.trim();
  const parts = [
    `${modeText}: ${seg.from_stop_id} → ${seg.to_stop_id}`,
    formatDuration(seg.duration_min),
  ];
  if (seg.wait_min !== null && seg.wait_min !== undefined && Number(seg.wait_min) > 0) {
    parts.push(`Wait ${formatDuration(seg.wait_min)}`);
  }
  parts.push(formatDistance(seg.distance_m));
  parts.push(`Basis: ${seg.duration_basis ?? "unspecified"}`);
  return parts.join(" · ");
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

export function renderJourneyAlternatives(tbody, alternatives, doc = globalThis.document, handlers = {}) {
  tbody.replaceChildren();
  if (!Array.isArray(alternatives) || alternatives.length === 0) {
    const emptyRow = createEl("tr", {}, [
      createEl("td", { colspan: "8", class: "empty-cell" }, "No recorded journey alternatives matched these endpoints.", doc),
    ], doc);
    tbody.appendChild(emptyRow);
    return;
  }

  for (const option of alternatives) {
    const recCell = createEl("td", {}, [
      createEl("span", { class: "role-tag" }, option.recommendation ?? option.label ?? "Option", doc),
    ], doc);
    const routeSummary = formatRouteSummary(option);
    const transferNote = formatTransferNote(option);
    const routeCell = createEl("td", {}, [
      createEl("strong", {}, routeSummary, doc),
      transferNote ? createEl("div", { class: "route-meta" }, transferNote, doc) : null,
      createEl("div", { class: "inline-actions" }, [
        createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "toggle-segments" }, "Segments", doc),
        handlers.onSaveHistory
          ? createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "save-history" }, "Save history", doc)
          : null,
        handlers.onSaveFavourite
          ? createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "save-favourite" }, "Save favourite", doc)
          : null,
      ], doc),
    ], doc);

    const stabilityText =
      option.heuristic_stability_indicator !== undefined && option.heuristic_stability_indicator !== null
        ? `${Number(option.heuristic_stability_indicator).toFixed(1)} / 100 (Estimated)`
        : "Unavailable";

    const stabilityCell = createEl(
      "td",
      option.stability_label ? { title: String(option.stability_label) } : {},
      stabilityText,
      doc,
    );

    const row = createEl("tr", {}, [
      recCell,
      routeCell,
      createEl("td", {}, formatDuration(option.total_duration_min), doc),
      createEl("td", {}, formatDistance(option.total_walk_m), doc),
      createEl("td", {}, formatDuration(option.total_wait_min), doc),
      createEl("td", {}, option.transfer_count ?? "Unavailable", doc),
      createEl("td", {}, formatFareDisplay(option.total_fare_inr, option.fare_status), doc),
      stabilityCell,
    ], doc);

    const detailRow = createEl("tr", { hidden: true, class: "segment-row" }, [
      createEl("td", { colspan: "8" }, [
        renderSegmentList(option.segments, doc),
      ], doc),
    ], doc);

    const toggleBtn = row.querySelector('[data-action="toggle-segments"]');
    toggleBtn?.addEventListener("click", () => {
      const willShow = detailRow.hidden;
      detailRow.hidden = !willShow;
      toggleBtn.textContent = willShow ? "Hide segments" : "Segments";
    });
    row.querySelector('[data-action="save-history"]')?.addEventListener("click", () => handlers.onSaveHistory?.(option));
    row.querySelector('[data-action="save-favourite"]')?.addEventListener("click", () => handlers.onSaveFavourite?.(option));

    tbody.append(row, detailRow);
  }
}

export function initPlannerPage(doc = globalThis.document, api = { get: apiGet, post: apiPost }) {
  const form = doc.querySelector("main form.form-panel");
  const tbody = doc.querySelector("#results-title")?.closest("section")?.querySelector("tbody");
  if (!form || !tbody) return;

  form.setAttribute("novalidate", "novalidate");
  const statusRegion = ensureStatusRegion(form, "planner-status", doc);
  const originSelect = form.querySelector("#origin");
  const destSelect = form.querySelector("#destination");
  enableInteractiveSubmit(form, "Compare journeys");

  let loadedStops = [];

  // Add progressive autocomplete filter inputs above each stop select.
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

  // Load stop catalog only if Phase 12 API responds.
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
          title: "Stops loaded",
          message: `Loaded ${stops.length} recorded stop(s). Select two distinct stops to compare routes.`,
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
        origin_stop_id: originSelect?.value,
        destination_stop_id: destSelect?.value,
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
    const result = validatePlannerInput({
      origin: originSelect?.value,
      destination: destSelect?.value,
      period: form.querySelector("#period")?.value,
      uses_smart_card: form.querySelector("#smart-card")?.checked,
    });

    if (!result.valid) {
      applyFieldErrors(form, result.errors, doc);
      showStatusBanner(statusRegion, {
        kind: "error",
        title: "Check your journey selection",
        message: "Choose two distinct stops and a valid service period.",
      }, doc);
      return;
    }

    try {
      const response = await api.post("/api/journeys/plan", result.payload);
      const alternatives = Array.isArray(response) ? response : response?.alternatives ?? [];
      renderJourneyAlternatives(tbody, alternatives, doc, {
        onSaveHistory: saveHistory,
        onSaveFavourite: saveFavourite,
      });
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Journey options updated",
        message: `${alternatives.length} recorded option(s) returned.`,
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  });
}

export function initHistoryPage(doc = globalThis.document, api = { get: apiGet }) {
  const section = doc.querySelector("main .empty-state");
  if (!section) return;
  const statusRegion = ensureStatusRegion(doc.querySelector("main") ?? doc.body, "history-status", doc);

  (async () => {
    try {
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
