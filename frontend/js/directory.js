/**
 * Routify Phase 11 — Stop directory, route/corridor filter & nearby candidate lookup.
 *
 * Preserves provenance strictly and labels nearby results as coordinate-based
 * candidates only (never verified pedestrian connections).
 */

import { apiGet } from "./api.js";
import {
  createEl,
  enableInteractiveSubmit,
  ensureStatusRegion,
  formatBackendError,
  showStatusBanner,
} from "./ui.js";

export function filterStops(stops, filters = {}) {
  if (!Array.isArray(stops)) return [];
  const mode = String(filters.mode ?? "").trim().toUpperCase();
  const q = String(filters.q ?? "").trim().toLowerCase();
  const origin = String(filters.data_origin ?? "").trim().toLowerCase();

  return stops.filter((stop) => {
    if (mode && String(stop.mode_id ?? "").toUpperCase() !== mode) return false;
    if (origin && String(stop.data_origin ?? "").toLowerCase() !== origin) return false;
    if (q) {
      const hay = `${stop.stop_id ?? ""} ${stop.stop_name ?? ""} ${stop.zone_code ?? ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export function filterRoutes(routes, filters = {}) {
  if (!Array.isArray(routes)) return [];
  const mode = String(filters.mode ?? "").trim().toUpperCase();
  const q = String(filters.q ?? "").trim().toLowerCase();
  const section = String(filters.operational_section ?? "").trim().toLowerCase();
  const origin = String(filters.data_origin ?? "").trim().toLowerCase();

  return routes.filter((route) => {
    if (mode && String(route.mode_id ?? "").toUpperCase() !== mode) return false;
    if (origin && String(route.data_origin ?? "").toLowerCase() !== origin) return false;
    if (section) {
      const secText = `${route.operational_section ?? ""} ${route.corridor_name ?? ""}`.toLowerCase();
      if (!secText.includes(section)) return false;
    }
    if (q) {
      const hay = `${route.route_id ?? ""} ${route.route_code ?? ""} ${route.route_name ?? ""} ${route.corridor_name ?? ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export function validateNearbyLookup(input = {}) {
  const stopId = String(input.stop_id ?? "").trim();
  const radius = Number(input.radius_m);
  if (!stopId) {
    return { valid: false, error: "Select a stop before looking up nearby candidates." };
  }
  if (!Number.isFinite(radius) || radius <= 0 || radius > 5000) {
    return { valid: false, error: "Radius must be greater than 0 and at most 5000 m." };
  }
  return { valid: true, error: null, params: { stop_id: stopId, radius_m: radius } };
}

function buildQuery(params) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      qs.set(k, String(v).trim());
    }
  }
  const str = qs.toString();
  return str ? `?${str}` : "";
}

function renderStopsTable(tbody, stops, doc, onFindNearby) {
  tbody.replaceChildren();
  if (!Array.isArray(stops) || stops.length === 0) {
    tbody.appendChild(createEl("tr", {}, [
      createEl("td", { colspan: "6", class: "empty-cell" }, "No stop records matched the current filters.", doc),
    ], doc));
    return;
  }
  for (const stop of stops) {
    const stopCell = createEl("td", {}, [
      createEl("strong", {}, stop.stop_name ?? stop.stop_id, doc),
      createEl("div", { class: "inline-actions" }, [
        createEl("span", { class: "form-note" }, stop.stop_id, doc),
        onFindNearby
          ? createEl("button", { type: "button", class: "button button-secondary button-small", "data-nearby": stop.stop_id }, "Nearby candidates", doc)
          : null,
      ], doc),
    ], doc);
    stopCell.querySelector("[data-nearby]")?.addEventListener("click", () => onFindNearby(stop.stop_id));

    tbody.appendChild(createEl("tr", {}, [
      stopCell,
      createEl("td", {}, stop.mode_id ?? "Unavailable", doc),
      createEl("td", {}, stop.zone_code ?? "Not recorded", doc),
      createEl("td", {}, stop.is_interchange ? "Yes (recorded)" : "No", doc),
      createEl("td", {}, stop.data_origin ?? "Unavailable", doc),
      createEl("td", {}, stop.source_record_id ?? "Unavailable", doc),
    ], doc));
  }
}

function renderRoutesTable(tbody, routes, doc) {
  tbody.replaceChildren();
  if (!Array.isArray(routes) || routes.length === 0) {
    tbody.appendChild(createEl("tr", {}, [
      createEl("td", { colspan: "7", class: "empty-cell" }, "No route records matched the current filters.", doc),
    ], doc));
    return;
  }
  for (const route of routes) {
    const effective = route.effective_to
      ? `${route.effective_from} to ${route.effective_to}`
      : route.effective_from ?? "Not recorded";
    tbody.appendChild(createEl("tr", {}, [
      createEl("td", {}, [
        createEl("strong", {}, `${route.route_code ?? ""} ${route.route_name ?? route.route_id}`.trim(), doc),
      ], doc),
      createEl("td", {}, `${route.mode_id ?? "Unavailable"} (${route.operator_id ?? "unknown"})`, doc),
      createEl("td", {}, route.corridor_name ?? "Not recorded", doc),
      createEl("td", {}, route.operational_section ?? "Not recorded", doc),
      createEl("td", {}, effective, doc),
      createEl("td", {}, route.data_origin ?? "Unavailable", doc),
      createEl("td", {}, route.source_record_id ?? "Unavailable", doc),
    ], doc));
  }
}

export function initDirectoryPage(doc = globalThis.document, api = { get: apiGet }) {
  const form = doc.querySelector("main form.filter-panel");
  const tbody = doc.querySelector("#stops-title")?.closest("section")?.querySelector("tbody");
  const nearbyBox = doc.querySelector("#nearby-title")?.closest("section")?.querySelector(".empty-state");
  if (!form || !tbody) return;

  const statusRegion = ensureStatusRegion(form, "directory-status", doc);
  enableInteractiveSubmit(form, "Apply filters");
  let cachedStops = [];

  const lookupNearby = async (stopId) => {
    if (!nearbyBox) return;
    const validation = validateNearbyLookup({ stop_id: stopId, radius_m: 800 });
    if (!validation.valid) {
      showStatusBanner(statusRegion, { kind: "error", title: "Invalid nearby lookup", message: validation.error }, doc);
      return;
    }
    try {
      const response = await api.get(`/api/stops/nearby${buildQuery(validation.params)}`);
      const candidates = Array.isArray(response) ? response : response?.candidates ?? [];
      nearbyBox.replaceChildren();
      nearbyBox.appendChild(createEl("p", { class: "form-note" }, "Coordinate-based candidates only (not verified pedestrian links).", doc));
      if (candidates.length === 0) {
        nearbyBox.appendChild(createEl("p", {}, `No nearby stop candidates recorded within 800 m of ${stopId}.`, doc));
        return;
      }
      const list = createEl("ul", { class: "segment-list" }, [], doc);
      for (const c of candidates) {
        list.appendChild(createEl("li", {}, `${c.stop_name ?? c.stop_id} (${c.mode_id}) · approx. ${Math.round(Number(c.distance_m ?? 0))} m straight-line`, doc));
      }
      nearbyBox.appendChild(list);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const filters = {
      mode: form.querySelector("#mode")?.value ?? "",
      q: form.querySelector("#stop-search")?.value ?? "",
      data_origin: form.querySelector("#data-origin")?.value ?? "",
    };
    if (cachedStops.length > 0) {
      renderStopsTable(tbody, filterStops(cachedStops, filters), doc, lookupNearby);
    }
    try {
      const response = await api.get(`/api/stops${buildQuery(filters)}`);
      const stops = Array.isArray(response) ? response : response?.stops ?? [];
      cachedStops = stops;
      renderStopsTable(tbody, stops, doc, lookupNearby);
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Filters applied",
        message: `${stops.length} stop record(s) returned.`,
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  });
}

export function initRoutesPage(doc = globalThis.document, api = { get: apiGet }) {
  const form = doc.querySelector("main form.filter-panel");
  const tbody = doc.querySelector("#route-records-title")?.closest("section")?.querySelector("tbody");
  if (!form || !tbody) return;

  const statusRegion = ensureStatusRegion(form, "routes-status", doc);
  enableInteractiveSubmit(form, "Apply filters");
  let cachedRoutes = [];

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const filters = {
      mode: form.querySelector("#mode")?.value ?? "",
      q: form.querySelector("#route-search")?.value ?? "",
      operational_section: form.querySelector("#section")?.value ?? "",
      data_origin: form.querySelector("#data-origin")?.value ?? "",
    };
    if (cachedRoutes.length > 0) {
      renderRoutesTable(tbody, filterRoutes(cachedRoutes, filters), doc);
    }
    try {
      const response = await api.get(`/api/routes${buildQuery(filters)}`);
      const routes = Array.isArray(response) ? response : response?.routes ?? [];
      cachedRoutes = routes;
      renderRoutesTable(tbody, routes, doc);
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Filters applied",
        message: `${routes.length} route record(s) returned.`,
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  });
}
