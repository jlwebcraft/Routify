"""Phase 11 verification tests for Vanilla ES6 frontend modules."""
from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "frontend" / "js"
EXPECTED_MODULES = {
    "api.js",
    "ui.js",
    "auth.js",
    "planner.js",
    "directory.js",
    "admin.js",
    "main.js",
}
PROHIBITED_FRAMEWORKS = (
    "react",
    "next.js",
    "vue",
    "angular",
    "jquery",
    "express",
    "node_modules",
    "require(",
)
UNSAFE_SINKS = (
    "innerhtml",
    "outerhtml",
    "insertadjacenthtml",
    "document.write",
    "eval(",
    "new function",
    "localstorage",
    "sessionstorage",
    "console.log",
    "console.debug",
)

NODE_BEHAVIOR_SCRIPT = r"""
import assert from "node:assert/strict";
import {
  ApiError,
  apiDelete,
  apiGet,
  apiPost,
  clearCsrfToken,
  getCsrfToken,
  setCsrfToken,
} from "./frontend/js/api.js";
import {
  renderAccountNav,
  validateLoginInput,
  validatePreferences,
  validateRegistrationInput,
} from "./frontend/js/auth.js";
import {
  filterStopSuggestions,
  formatDistance,
  formatDuration,
  formatFareDisplay,
  formatLocationDisplay,
  formatRecommendationBadge,
  formatRouteSummary,
  formatSegmentDetail,
  formatTransferNote,
  formatWalkCellText,
  validateLocationPlannerInput,
  validatePlannerInput,
} from "./frontend/js/planner.js";
import {
  filterRoutes,
  filterStops,
  validateNearbyLookup,
} from "./frontend/js/directory.js";
import {
  serviceTimeToSeconds,
  validateFareRulePayload,
  validateRoutePayload,
  validateStopPayload,
  validateTimetablePayload,
} from "./frontend/js/admin.js";

function makeResponse({ status = 200, body = null, headers = {} } = {}) {
  const map = new Map(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
  return {
    status,
    ok: status >= 200 && status < 300,
    headers: { get: (k) => map.get(String(k).toLowerCase()) ?? null },
    text: async () => (body === null ? "" : typeof body === "string" ? body : JSON.stringify(body)),
  };
}

// --- api.js ---
clearCsrfToken();
await assert.rejects(() => apiGet("https://evil.example/api/stops"), (e) => e instanceof ApiError && e.code === "INVALID_API_PATH");
await assert.rejects(() => apiGet("//evil.example/api/stops"), (e) => e instanceof ApiError && e.code === "INVALID_API_PATH");

let captured = [];
const mockFetch = async (url, init) => {
  captured.push({ url, init });
  if (url === "/api/auth/login") {
    return makeResponse({
      status: 200,
      headers: { "Content-Type": "application/json", "X-CSRF-Token": "tok-123" },
      body: { ok: true },
    });
  }
  if (url === "/api/missing") {
    return makeResponse({ status: 404, headers: { "Content-Type": "text/html" }, body: "<h1>Not Found</h1>" });
  }
  if (url === "/api/forbidden") {
    return makeResponse({ status: 403, headers: { "Content-Type": "application/json" }, body: { code: "FORBIDDEN", message: "Admin only" } });
  }
  if (url === "/api/empty") {
    return makeResponse({ status: 204 });
  }
  if (url === "/api/badjson") {
    return makeResponse({ status: 200, headers: { "Content-Type": "application/json" }, body: "{not-json" });
  }
  return makeResponse({ status: 200, headers: { "Content-Type": "application/json" }, body: { ok: true } });
};

await apiGet("/api/stops", { fetchImpl: mockFetch });
assert.equal(captured[0].init.credentials, "same-origin");
assert.equal(captured[0].init.headers.get("X-CSRF-Token"), null);

await apiPost("/api/auth/login", { email: "a@b.com", password: "secretvalue" }, { fetchImpl: mockFetch });
assert.equal(getCsrfToken(), "tok-123");

await apiDelete("/api/favourites/1", { fetchImpl: mockFetch });
assert.equal(captured[2].init.headers.get("X-CSRF-Token"), "tok-123");
assert.equal(captured[2].init.credentials, "same-origin");

await assert.rejects(() => apiGet("/api/missing", { fetchImpl: mockFetch }), (e) => e.isBackendUnavailable === true && e.status === 404);
await assert.rejects(() => apiGet("/api/forbidden", { fetchImpl: mockFetch }), (e) => e.status === 403 && e.code === "FORBIDDEN" && !e.isBackendUnavailable);
assert.equal(await apiGet("/api/empty", { fetchImpl: mockFetch }), null);
await assert.rejects(() => apiGet("/api/badjson", { fetchImpl: mockFetch }), (e) => e.code === "INVALID_JSON");
setCsrfToken("");
assert.equal(getCsrfToken(), null);

// --- auth.js ---
assert.equal(validateLoginInput({ email: "bad", password: "" }).valid, false);
assert.equal(validateLoginInput({ email: "commuter@example.com", password: "pw" }).valid, true);

const regBad = validateRegistrationInput({
  full_name: "A",
  email: "not-email",
  password: "short",
  confirm_password: "diff",
  role: "admin",
  commuter_type: "student",
});
assert.equal(regBad.valid, false);
assert.ok(regBad.errors.full_name && regBad.errors.email && regBad.errors.password && regBad.errors.confirm_password && regBad.errors.commuter_type);
assert.equal("role" in regBad.payload, false);

const regGood = validateRegistrationInput({
  full_name: "Test User",
  email: "user@example.com",
  password: "valid-password",
  confirm_password: "valid-password",
  role: "admin",
});
assert.equal(regGood.valid, true);
assert.equal("role" in regGood.payload, false);

const prefGood = validatePreferences({
  weight_duration: 0.3,
  weight_cost: 0.25,
  weight_walking: 0.15,
  weight_transfers: 0.15,
  weight_stability: 0.15,
  max_walk_distance_m: 800,
  uses_smart_card: true,
});
assert.equal(prefGood.valid, true);
assert.equal(prefGood.weightSum, 1);

const prefBadSum = validatePreferences({
  weight_duration: 0.5,
  weight_cost: 0.5,
  weight_walking: 0.2,
  weight_transfers: 0,
  weight_stability: 0,
  max_walk_distance_m: 0,
});
assert.equal(prefBadSum.valid, false);
assert.ok(prefBadSum.errors.weight_duration && prefBadSum.errors.max_walk_distance_m);
assert.equal(validatePreferences({ weight_duration: 1, weight_cost: 0, weight_walking: 0, weight_transfers: 0, weight_stability: 0, max_walk_distance_m: 100, commuter_type: "senior" }).valid, false);

// renderAccountNav states (authenticated / anonymous / error)
function makeMockDoc() {
  return {
    createElement(tag) {
      return {
        tag,
        attrs: {},
        children: [],
        dataset: {},
        setAttribute(k, v) { this.attrs[k] = v; },
        appendChild(c) { this.children.push(c); },
        replaceChildren(...items) { this.children = items; },
      };
    },
    createTextNode(text) { return { text }; },
  };
}
const mockDoc = makeMockDoc();
const navAuth = mockDoc.createElement("div");
renderAccountNav(navAuth, { authenticated: true, user: { full_name: "Asha Patel", role: "commuter" } }, mockDoc);
assert.equal(navAuth.dataset.authState, "authenticated");
assert.equal(navAuth.children[1].children[0].text, "Asha Patel");
assert.equal(navAuth.children[2].attrs["data-action"], "logout");

const navAnon = mockDoc.createElement("div");
renderAccountNav(navAnon, { authenticated: false, user: null }, mockDoc);
assert.equal(navAnon.dataset.authState, "anonymous");
assert.equal(navAnon.children[1].attrs.href, "login.html");
assert.equal(navAnon.children[2].attrs.href, "register.html");

const navErr = mockDoc.createElement("div");
renderAccountNav(navErr, { authenticated: false, error: true }, mockDoc);
assert.equal(navErr.dataset.authState, "error");

// --- planner.js ---
assert.equal(validatePlannerInput({ origin: "", destination: "", period: "PEAK" }).valid, false);
assert.equal(validatePlannerInput({ origin: "S1", destination: "S1", period: "PEAK" }).valid, false);
assert.equal(validatePlannerInput({ origin: "S1", destination: "S2", period: "MIDNIGHT" }).valid, false);
assert.equal(validatePlannerInput({ origin: "S1", destination: "S2", period: "OFF_PEAK", uses_smart_card: true }).valid, true);

assert.equal(formatFareDisplay(null, "UNAVAILABLE"), "Unavailable");
assert.equal(formatFareDisplay(0, "UNAVAILABLE"), "Unavailable");
assert.equal(formatFareDisplay(15, "PROVISIONAL"), "₹15.00 (PROVISIONAL)");
assert.equal(formatFareDisplay(20, "VERIFIED"), "₹20.00 (VERIFIED)");
assert.equal(formatDuration(null), "Unavailable");
assert.equal(formatDistance(undefined), "Unavailable");
assert.equal(
  formatRouteSummary({ modes: ["AMTS", "BRTS"], route_ids: ["151/2-1", "3E-MO"] }),
  "AMTS + BRTS · 151/2-1 → 3E-MO",
);
assert.equal(
  formatRouteSummary({ modes: ["BRTS"], route_ids: [] }),
  "BRTS",
);
assert.equal(
  formatTransferNote({
    transfer_kind: "SAME_STOP",
    transfer_stops: ["AMC_317"],
    transfer_time_basis: "BOARDING_HEADWAY_WAIT_ONLY",
  }),
  "Same-stop transfer at AMC_317 (boarding wait H/2 only)",
);
assert.equal(
  formatTransferNote({ transfer_kind: "DIRECT", transfer_count: 0, transfer_stops: [] }),
  "Direct (no transfer)",
);
const segNoWait = formatSegmentDetail({
  segment_type: "TRANSIT",
  mode_id: "BRTS",
  route_id: "12U-RO",
  from_stop_id: "AMC_186",
  to_stop_id: "AMC_7",
  duration_min: 18.5,
  wait_min: 0,
  distance_m: 6200,
  duration_basis: "scheduled",
});
assert.equal(segNoWait.includes("Wait "), false);
assert.ok(segNoWait.includes("BRTS 12U-RO: AMC_186 → AMC_7"));
const segWithWait = formatSegmentDetail({
  segment_type: "TRANSIT",
  mode_id: "BRTS",
  route_id: "12U-RO",
  from_stop_id: "AMC_186",
  to_stop_id: "AMC_7",
  duration_min: 18.5,
  wait_min: 4.5,
  distance_m: 6200,
  duration_basis: "scheduled",
});
assert.ok(segWithWait.includes("Wait 4.5 min"));

assert.equal(validateLocationPlannerInput({ origin_location: null, destination_location: null, period: "PEAK" }).valid, false);
assert.equal(validateLocationPlannerInput({
  origin_location: { latitude: 23.0124, longitude: 72.5637 },
  destination_location: { latitude: 23.0124, longitude: 72.5637 },
  period: "PEAK",
}).valid, false);
assert.equal(validateLocationPlannerInput({
  origin_location: { latitude: 23.0124, longitude: 72.5637, label: "Paldi" },
  destination_location: { latitude: 23.0381, longitude: 72.5467, label: "GU" },
  max_walk_m: 1000,
  period: "PEAK",
}).valid, true);
assert.equal(validateLocationPlannerInput({
  origin_location: { latitude: "", longitude: 72.5637 },
  destination_location: { latitude: 23.0381, longitude: 72.5467 },
  period: "PEAK",
}).valid, false);
assert.equal(validateLocationPlannerInput({
  origin_location: { latitude: true, longitude: 72.5637 },
  destination_location: { latitude: 23.0381, longitude: 72.5467 },
  period: "PEAK",
}).valid, false);
assert.equal(validateLocationPlannerInput({
  origin_location: { latitude: 95, longitude: 72.5637 },
  destination_location: { latitude: 23.0381, longitude: 72.5467 },
  period: "PEAK",
}).valid, false);
assert.equal(formatLocationDisplay({ latitude: 23.0124, longitude: 72.5637, label: "Paldi" }), "Paldi (23.01240, 72.56370)");
assert.equal(formatWalkCellText({ walk_status: "UNAVAILABLE" }), "Unavailable");
assert.equal(formatWalkCellText({ walk_status: "same_stop_no_walk" }), "0 m (same-stop)");
assert.equal(formatWalkCellText({ walk_status: "AVAILABLE", total_walk_m: 450, total_walk_min: 6.0 }), "450 m (6.0 min)");
assert.equal(formatRecommendationBadge({ recommendation_label: "Best overall", also_qualifies_labels: ["Fewest transfers"] }), "Best overall · also Fewest transfers");
const accessSeg = formatSegmentDetail({
  segment_type: "WALK",
  walk_kind: "ACCESS",
  from_stop_id: "Paldi",
  to_stop_id: "AMC_186",
  duration_min: 4.0,
  distance_m: 300,
  walk_provenance: "osm_valhalla_pedestrian",
});
assert.ok(accessSeg.startsWith("Access walk: Paldi → AMC_186"));
assert.ok(accessSeg.includes("osm_valhalla_pedestrian"));

const sampleStops = [
  { stop_id: "ST-1", stop_name: "Alpha Gate", mode_id: "BRTS", zone_code: "Z1", data_origin: "gtfs_community" },
  { stop_id: "ST-2", stop_name: "Beta Station", mode_id: "METRO", zone_code: "Z2", data_origin: "official" },
];
assert.equal(filterStopSuggestions(sampleStops, "beta").length, 1);
assert.equal(filterStopSuggestions(sampleStops, "missing").length, 0);

// --- directory.js ---
assert.equal(filterStops(sampleStops, { mode: "BRTS" }).length, 1);
assert.equal(filterStops(sampleStops, { data_origin: "official" }).length, 1);
const sampleRoutes = [
  { route_id: "R1", route_code: "EW", route_name: "East West", corridor_name: "EW Corridor", operational_section: "Sec A", mode_id: "METRO", data_origin: "official" },
  { route_id: "R2", route_code: "B1", route_name: "Ring", corridor_name: "C2", operational_section: "", mode_id: "BRTS", data_origin: "gtfs_community" },
];
assert.equal(filterRoutes(sampleRoutes, { operational_section: "sec a" }).length, 1);
assert.equal(validateNearbyLookup({ stop_id: "", radius_m: 500 }).valid, false);
assert.equal(validateNearbyLookup({ stop_id: "ST-1", radius_m: 6000 }).valid, false);
assert.equal(validateNearbyLookup({ stop_id: "ST-1", radius_m: 800 }).valid, true);

// --- admin.js ---
assert.equal(serviceTimeToSeconds("25:30:00"), 25 * 3600 + 30 * 60);
assert.equal(serviceTimeToSeconds("06:65:00"), null);
assert.equal(serviceTimeToSeconds("bad"), null);

assert.equal(validateStopPayload({ stop_id: "S1", stop_name: "One", mode_id: "BRTS", data_origin: "official", source_record_id: "SR-1", latitude: "23.02", longitude: "" }).valid, false);
assert.equal(validateStopPayload({ stop_id: "S1", stop_name: "One", mode_id: "BRTS", data_origin: "official", source_record_id: "SR-1", latitude: "19.0", longitude: "72.5" }).valid, false);
assert.equal(validateStopPayload({ stop_id: "S1", stop_name: "One", mode_id: "BRTS", data_origin: "official", source_record_id: "SR-1", latitude: "23.02", longitude: "72.57" }).valid, true);

assert.equal(validateRoutePayload({ route_id: "R1", operator_id: "bad", mode_id: "BRTS", route_code: "1", route_name: "Test", origin_stop_id: "S1", destination_stop_id: "S2", data_origin: "official", source_record_id: "SR-1", effective_from: "2025-05-01", effective_to: "2025-04-01" }).valid, false);
assert.equal(validateRoutePayload({ route_id: "R1", operator_id: "OP_BRTS", mode_id: "BRTS", route_code: "1", route_name: "Test", origin_stop_id: "S1", destination_stop_id: "S2", data_origin: "official", source_record_id: "SR-1", effective_from: "2025-05-01", is_active: true }).valid, true);

assert.equal(validateTimetablePayload({ timetable_id: "T1", route_id: "R1", day_type: "DAILY", period_type: "ALL_DAY", first_departure: "25:00:00", last_departure: "24:00:00", headway_minutes: "10", effective_from: "2025-01-01", data_origin: "official", source_record_id: "SR-1" }).valid, false);
assert.equal(validateTimetablePayload({ timetable_id: "T1", route_id: "R1", day_type: "DAILY", period_type: "ALL_DAY", first_departure: "06:00:00", last_departure: "25:30:00", headway_minutes: "500", effective_from: "2025-01-01", data_origin: "official", source_record_id: "SR-1" }).valid, false);
assert.equal(validateTimetablePayload({ timetable_id: "T1", route_id: "R1", day_type: "DAILY", period_type: "ALL_DAY", first_departure: "06:00:00", last_departure: "25:30:00", headway_minutes: "12", effective_from: "2025-01-01", data_origin: "official", source_record_id: "SR-1", is_estimated: true }).valid, true);

assert.equal(validateFareRulePayload({ fare_rule_id: "F1", mode_id: "METRO", metric_type: "ZONE_PAIR", base_fare_inr: "10", rider_category: "ADULT", data_origin: "openstreetmap", source_record_id: "SR-1", review_status: "REQUIRES_REVIEW", effective_from: "2025-01-01" }).valid, false);
assert.equal(validateFareRulePayload({ fare_rule_id: "F1", mode_id: "METRO", metric_type: "FLAT", base_fare_inr: "10", rider_category: "ADULT", data_origin: "official", source_record_id: "SR-1", review_status: "VERIFIED", smart_card_discount_pct: "10", effective_from: "2025-01-01" }).valid, true);

console.log(JSON.stringify({ ok: true }));
"""


class FrontendJsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.modules = {path.name: path for path in JS_DIR.glob("*.js")}
        cls.combined = "\n".join(path.read_text(encoding="utf-8") for path in cls.modules.values())
        cls.node = shutil.which("node")

    def test_expected_es6_modules_exist_without_node_project_artifacts(self) -> None:
        self.assertEqual(set(self.modules), EXPECTED_MODULES)
        self.assertFalse((ROOT / "package.json").exists())
        self.assertFalse((ROOT / "node_modules").exists())
        self.assertFalse((ROOT / "frontend" / "package.json").exists())

    def test_no_prohibited_frameworks_or_unsafe_dom_sinks(self) -> None:
        code_only = re.sub(r"/\*.*?\*/", "", self.combined, flags=re.S)
        code_only = re.sub(r"(?<!['\"])//[^\n]*", "", code_only)
        lowered = code_only.lower()
        for term in PROHIBITED_FRAMEWORKS:
            with self.subTest(framework=term):
                self.assertNotIn(term, lowered)
        for sink in UNSAFE_SINKS:
            with self.subTest(sink=sink):
                self.assertNotIn(sink, lowered)

    def test_relative_es6_imports_resolve_and_no_external_urls(self) -> None:
        import_re = re.compile(r'from\s+["\']([^"\']+)["\']')
        for name, path in self.modules.items():
            text = path.read_text(encoding="utf-8")
            for target in import_re.findall(text):
                with self.subTest(module=name, target=target):
                    self.assertTrue(target.startswith("./"), f"Non-relative import {target} in {name}")
                    self.assertTrue((path.parent / target).is_file(), f"Missing module {target} from {name}")

    def test_no_secrets_or_fabricated_stop_tables_in_js(self) -> None:
        self.assertIsNone(re.search(r"(password\s*[:=]\s*['\"][^'\"]+['\"]|postgresql://|secret_key)", self.combined, re.I))
        self.assertNotIn("23.02", self.combined)

    def test_js_syntax_check_with_node(self) -> None:
        if not self.node:
            self.skipTest("node binary not available for JS syntax check")
        for name, path in sorted(self.modules.items()):
            with self.subTest(module=name):
                proc = subprocess.run(
                    [self.node, "--check", str(path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"node --check failed for {name}: {proc.stderr}")

    def test_es6_module_behavior_via_node(self) -> None:
        if not self.node:
            self.skipTest("node binary not available for ES6 behavior checks")
        proc = subprocess.run(
            [self.node, "--input-type=module", "-e", NODE_BEHAVIOR_SCRIPT],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Node ES6 behavior tests failed:\nSTDOUT:{proc.stdout}\nSTDERR:{proc.stderr}")
        payload = json.loads(proc.stdout.strip())
        self.assertTrue(payload.get("ok"))


if __name__ == "__main__":
    unittest.main()
