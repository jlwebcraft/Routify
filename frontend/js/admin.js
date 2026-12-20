/**
 * Routify Phase 11 — Administrator CRUD form validation & confirmation module.
 *
 * Mirrors database/01_schema.sql constraints on the client for fast feedback.
 * Client-side checks NEVER replace Phase 12 server-side RBAC or audit logging.
 */

import { apiPost } from "./api.js";
import {
  applyFieldErrors,
  clearFormErrors,
  confirmAction,
  enableInteractiveSubmit,
  ensureStatusRegion,
  formatBackendError,
  showStatusBanner,
} from "./ui.js";

export const VALID_MODES = new Set(["AMTS", "BRTS", "METRO"]);
export const VALID_ORIGINS = new Set(["official", "gtfs_community", "openstreetmap", "manual_verified", "synthetic"]);
export const VALID_NON_OSM_ORIGINS = new Set(["official", "gtfs_community", "manual_verified", "synthetic"]);
export const VALID_DAY_TYPES = new Set(["WEEKDAY", "WEEKEND", "HOLIDAY", "DAILY"]);
export const VALID_PERIOD_TYPES = new Set(["PEAK", "OFF_PEAK", "ALL_DAY"]);
export const VALID_FARE_METRICS = new Set(["FLAT", "DISTANCE_KM", "ZONE_PAIR", "STATION_COUNT"]);
export const VALID_RIDER_CATEGORIES = new Set(["ADULT", "CHILD", "LUGGAGE", "STANDARD"]);
export const VALID_REVIEW_STATUSES = new Set(["VERIFIED", "PARTIALLY_VERIFIED", "REQUIRES_REVIEW"]);

const OPERATOR_ID_RE = /^OP_[A-Z0-9_]+$/;
const SERVICE_TIME_RE = /^(\d{2,3}):([0-5]\d):([0-5]\d)$/;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

const LAT_MIN = 22.8;
const LAT_MAX = 23.36;
const LON_MIN = 72.24;
const LON_MAX = 72.88;

function trimStr(value) {
  return String(value ?? "").trim();
}

function parseOptionalNumber(raw) {
  const s = trimStr(raw);
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : NaN;
}

/**
 * Parse GTFS service-day time without wrapping hours modulo 24.
 */
export function serviceTimeToSeconds(value) {
  const s = trimStr(value);
  const match = SERVICE_TIME_RE.exec(s);
  if (!match) return null;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  const seconds = Number(match[3]);
  return hours * 3600 + minutes * 60 + seconds;
}

export function validateDateRange(effectiveFrom, effectiveTo, errors = {}) {
  const from = trimStr(effectiveFrom);
  const to = trimStr(effectiveTo);
  if (!DATE_RE.test(from)) {
    errors.effective_from = "Enter an effective-from date (YYYY-MM-DD).";
  }
  if (to) {
    if (!DATE_RE.test(to)) {
      errors.effective_to = "Enter a valid effective-to date (YYYY-MM-DD).";
    } else if (DATE_RE.test(from) && to < from) {
      errors.effective_to = "Effective-to date cannot be earlier than effective-from date.";
    }
  }
  return errors;
}

export function validateStopPayload(data = {}) {
  const errors = {};
  const stopId = trimStr(data.stop_id);
  const stopName = trimStr(data.stop_name);
  const modeId = trimStr(data.mode_id).toUpperCase();
  const origin = trimStr(data.data_origin).toLowerCase();
  const sourceId = trimStr(data.source_record_id);
  const lat = parseOptionalNumber(data.latitude);
  const lon = parseOptionalNumber(data.longitude);

  if (!stopId) errors.stop_id = "Stop identifier is required.";
  if (!stopName) errors.stop_name = "Stop name is required.";
  if (!VALID_MODES.has(modeId)) errors.mode_id = "Select AMTS, BRTS, or METRO.";
  if (!VALID_ORIGINS.has(origin)) errors.data_origin = "Select a valid recorded data origin.";
  if (!sourceId) errors.source_record_id = "Source record identifier is required.";

  const hasLat = lat !== null;
  const hasLon = lon !== null;
  if (hasLat !== hasLon) {
    errors.latitude = "Provide both latitude and longitude, or leave both blank.";
    errors.longitude = "Provide both latitude and longitude, or leave both blank.";
  } else if (hasLat && hasLon) {
    if (Number.isNaN(lat) || lat < LAT_MIN || lat > LAT_MAX) {
      errors.latitude = `Latitude must be within Ahmedabad bounds (${LAT_MIN} to ${LAT_MAX}).`;
    }
    if (Number.isNaN(lon) || lon < LON_MIN || lon > LON_MAX) {
      errors.longitude = `Longitude must be within Ahmedabad bounds (${LON_MIN} to ${LON_MAX}).`;
    }
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      stop_id: stopId,
      stop_name: stopName,
      mode_id: modeId,
      data_origin: origin,
      source_record_id: sourceId,
      zone_code: trimStr(data.zone_code) || null,
      latitude: lat,
      longitude: lon,
      is_interchange: Boolean(data.is_interchange),
    },
  };
}

export function validateRoutePayload(data = {}) {
  const errors = {};
  const routeId = trimStr(data.route_id);
  const operatorId = trimStr(data.operator_id).toUpperCase();
  const modeId = trimStr(data.mode_id).toUpperCase();
  const routeCode = trimStr(data.route_code);
  const routeName = trimStr(data.route_name);
  const originStop = trimStr(data.origin_stop_id);
  const destStop = trimStr(data.destination_stop_id);
  const origin = trimStr(data.data_origin).toLowerCase();
  const sourceId = trimStr(data.source_record_id);

  if (!routeId) errors.route_id = "Route identifier is required.";
  if (!OPERATOR_ID_RE.test(operatorId)) errors.operator_id = "Operator ID must match OP_[A-Z0-9_]+.";
  if (!VALID_MODES.has(modeId)) errors.mode_id = "Select AMTS, BRTS, or METRO.";
  if (!routeCode) errors.route_code = "Route code is required.";
  if (!routeName) errors.route_name = "Route name is required.";
  if (!originStop) errors.origin_stop_id = "Origin stop identifier is required.";
  if (!destStop) errors.destination_stop_id = "Destination stop identifier is required.";
  if (!VALID_NON_OSM_ORIGINS.has(origin)) errors.data_origin = "Select a valid route data origin.";
  if (!sourceId) errors.source_record_id = "Source record identifier is required.";
  validateDateRange(data.effective_from, data.effective_to, errors);

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      route_id: routeId,
      operator_id: operatorId,
      mode_id: modeId,
      route_code: routeCode,
      route_name: routeName,
      corridor_name: trimStr(data.corridor_name) || null,
      operational_section: trimStr(data.operational_section) || null,
      origin_stop_id: originStop,
      destination_stop_id: destStop,
      data_origin: origin,
      source_record_id: sourceId,
      effective_from: trimStr(data.effective_from),
      effective_to: trimStr(data.effective_to) || null,
      is_active: Boolean(data.is_active),
    },
  };
}

export function validateTimetablePayload(data = {}) {
  const errors = {};
  const timetableId = trimStr(data.timetable_id);
  const routeId = trimStr(data.route_id);
  const dayType = trimStr(data.day_type).toUpperCase();
  const periodType = trimStr(data.period_type).toUpperCase();
  const firstRaw = trimStr(data.first_departure);
  const lastRaw = trimStr(data.last_departure);
  const headway = parseOptionalNumber(data.headway_minutes);
  const origin = trimStr(data.data_origin).toLowerCase();
  const sourceId = trimStr(data.source_record_id);

  if (!timetableId) errors.timetable_id = "Timetable identifier is required.";
  if (!routeId) errors.route_id = "Recorded route identifier is required.";
  if (!VALID_DAY_TYPES.has(dayType)) errors.day_type = "Select WEEKDAY, WEEKEND, HOLIDAY, or DAILY.";
  if (!VALID_PERIOD_TYPES.has(periodType)) errors.period_type = "Select PEAK, OFF_PEAK, or ALL_DAY.";

  const firstSec = firstRaw ? serviceTimeToSeconds(firstRaw) : null;
  const lastSec = lastRaw ? serviceTimeToSeconds(lastRaw) : null;
  if (firstRaw && firstSec === null) {
    errors.first_departure = "Use HH:MM:SS format (extended hours such as 25:30:00 are allowed).";
  }
  if (lastRaw && lastSec === null) {
    errors.last_departure = "Use HH:MM:SS format (extended hours such as 25:30:00 are allowed).";
  }
  if (firstSec !== null && lastSec !== null && lastSec < firstSec) {
    errors.last_departure = "Last departure cannot precede first departure on the same service day.";
  }

  if (headway !== null && (Number.isNaN(headway) || headway < 1 || headway > 360)) {
    errors.headway_minutes = "Headway must be between 1 and 360 minutes.";
  }
  if (!VALID_NON_OSM_ORIGINS.has(origin)) errors.data_origin = "Select a valid timetable data origin.";
  if (!sourceId) errors.source_record_id = "Source record identifier is required.";
  validateDateRange(data.effective_from, data.effective_to, errors);

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      timetable_id: timetableId,
      route_id: routeId,
      day_type: dayType,
      period_type: periodType,
      first_departure: firstRaw || null,
      last_departure: lastRaw || null,
      headway_minutes: headway,
      effective_from: trimStr(data.effective_from),
      effective_to: trimStr(data.effective_to) || null,
      data_origin: origin,
      source_record_id: sourceId,
      is_estimated: Boolean(data.is_estimated),
    },
  };
}

export function validateFareRulePayload(data = {}) {
  const errors = {};
  const fareRuleId = trimStr(data.fare_rule_id);
  const modeId = trimStr(data.mode_id).toUpperCase();
  const metricType = trimStr(data.metric_type).toUpperCase();
  const fromZone = trimStr(data.from_zone);
  const toZone = trimStr(data.to_zone);
  const minVal = parseOptionalNumber(data.min_value);
  const maxVal = parseOptionalNumber(data.max_value);
  const baseFare = parseOptionalNumber(data.base_fare_inr);
  const riderCategory = trimStr(data.rider_category).toUpperCase();
  const origin = trimStr(data.data_origin).toLowerCase();
  const sourceId = trimStr(data.source_record_id);
  const reviewStatus = trimStr(data.review_status).toUpperCase();
  const discount = parseOptionalNumber(data.smart_card_discount_pct);

  if (!fareRuleId) errors.fare_rule_id = "Fare rule identifier is required.";
  if (!VALID_MODES.has(modeId)) errors.mode_id = "Select AMTS, BRTS, or METRO.";
  if (!VALID_FARE_METRICS.has(metricType)) errors.metric_type = "Select FLAT, DISTANCE_KM, ZONE_PAIR, or STATION_COUNT.";
  if (metricType === "ZONE_PAIR") {
    if (!fromZone) errors.from_zone = "From zone is required for ZONE_PAIR fares.";
    if (!toZone) errors.to_zone = "To zone is required for ZONE_PAIR fares.";
  }
  if (minVal !== null && (Number.isNaN(minVal) || minVal < 0)) errors.min_value = "Minimum slab value cannot be negative.";
  if (maxVal !== null && (Number.isNaN(maxVal) || maxVal < 0)) errors.max_value = "Maximum slab value cannot be negative.";
  if (minVal !== null && maxVal !== null && !Number.isNaN(minVal) && !Number.isNaN(maxVal) && maxVal < minVal) {
    errors.max_value = "Maximum slab value cannot be less than minimum value.";
  }
  if (baseFare === null || Number.isNaN(baseFare) || baseFare < 0) {
    errors.base_fare_inr = "Enter a non-negative base fare in INR.";
  }
  if (!VALID_RIDER_CATEGORIES.has(riderCategory)) errors.rider_category = "Select ADULT, CHILD, LUGGAGE, or STANDARD.";
  if (!VALID_NON_OSM_ORIGINS.has(origin)) errors.data_origin = "Fare origin cannot be openstreetmap; select a valid fare source origin.";
  if (!sourceId) errors.source_record_id = "Source record identifier is required.";
  if (!VALID_REVIEW_STATUSES.has(reviewStatus)) errors.review_status = "Select VERIFIED, PARTIALLY_VERIFIED, or REQUIRES_REVIEW.";
  if (discount !== null && (Number.isNaN(discount) || discount < 0 || discount > 100)) {
    errors.smart_card_discount_pct = "Discount must be between 0 and 100 percent.";
  }
  validateDateRange(data.effective_from, data.effective_to, errors);

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      fare_rule_id: fareRuleId,
      mode_id: modeId,
      metric_type: metricType,
      from_zone: fromZone || null,
      to_zone: toZone || null,
      min_value: minVal,
      max_value: maxVal,
      base_fare_inr: baseFare,
      rider_category: riderCategory,
      data_origin: origin,
      source_record_id: sourceId,
      review_status: reviewStatus,
      smart_card_discount_pct: discount ?? 0,
      effective_from: trimStr(data.effective_from),
      effective_to: trimStr(data.effective_to) || null,
    },
  };
}

function readAdminForm(form) {
  const obj = {};
  for (const el of form.querySelectorAll("input, select")) {
    if (!el.name) continue;
    obj[el.name] = el.type === "checkbox" ? Boolean(el.checked) : el.value;
  }
  return obj;
}

const ADMIN_FORMS = [
  { headingId: "stop-form-title", label: "stop", endpoint: "/api/admin/stops", validator: validateStopPayload },
  { headingId: "route-form-title", label: "route", endpoint: "/api/admin/routes", validator: validateRoutePayload },
  { headingId: "timetable-form-title", label: "timetable", endpoint: "/api/admin/timetables", validator: validateTimetablePayload },
  { headingId: "fare-form-title", label: "fare rule", endpoint: "/api/admin/fares", validator: validateFareRulePayload },
];

export function initAdminPage(doc = globalThis.document, api = { post: apiPost }) {
  for (const spec of ADMIN_FORMS) {
    const section = doc.querySelector(`#${spec.headingId}`)?.closest("section");
    const form = section?.querySelector("form.admin-form");
    if (!form) continue;

    form.setAttribute("novalidate", "novalidate");
    const statusRegion = ensureStatusRegion(form, `${spec.label.replace(/\s+/g, "-")}-status`, doc);
    enableInteractiveSubmit(form, `Validate & save ${spec.label}`);

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearFormErrors(form);
      const result = spec.validator(readAdminForm(form));
      if (!result.valid) {
        applyFieldErrors(form, result.errors, doc);
        showStatusBanner(statusRegion, {
          kind: "error",
          title: `Cannot submit ${spec.label}`,
          message: "Correct the highlighted schema-validation errors before submitting.",
        }, doc);
        return;
      }

      const confirmed = await confirmAction(
        `Submit this ${spec.label} change to the administrator endpoint? Changes require server-side admin authorization and audit logging.`,
        `Confirm ${spec.label} submission`,
        doc,
      );
      if (!confirmed) return;

      try {
        await api.post(spec.endpoint, result.payload);
        showStatusBanner(statusRegion, {
          kind: "success",
          title: `${spec.label} recorded`,
          message: "The backend accepted the record and should record it in the audit trail.",
        }, doc);
      } catch (err) {
        const formatted = formatBackendError(err);
        if (err?.isBackendUnavailable) {
          formatted.message =
            "Client-side schema checks passed, but no Phase 12 administrator API is connected. No database or audit records were changed.";
        }
        showStatusBanner(statusRegion, formatted, doc);
      }
    });
  }
}
