# Routify Frontend Guide — Phases 10 & 11

## Scope

The `frontend/` directory contains the Phase 10 static HTML5/CSS3/Bootstrap 5 presentation layer and the Phase 11 Vanilla JavaScript ES6 client modules (`frontend/js/`). Each page loads Bootstrap 5.3.3 CSS from jsDelivr, local responsive overrides in `css/styles.css`, and the single ES6 module entry point `<script type="module" src="js/main.js"></script>`. No third-party JS framework, Node.js runtime dependency, transport fixture, or duplicated backend scoring logic is included.

When JavaScript is unavailable, form submit buttons remain disabled. When ES6 modules load, client-side validation and confirmation dialogs become interactive, and requests target same-origin `/api/*` endpoints. Until the Phase 12 localhost Python API is connected, the UI displays honest warnings confirming that nothing was saved, modified, or authenticated. Role labels are visual context only; server-side authorization belongs to Phase 12.

## Pages

| File | Purpose |
|---|---|
| `index.html` | Portal landing page and navigation |
| `login.html` | Email and password sign-in form |
| `register.html` | Public commuter account form; no role or demographic selector |
| `profile.html` | Account details and five preference weights, walk limit and smart-card preference |
| `planner.html` | Origin/destination, peak period and smart-card controls with comparison table |
| `directory.html` | Mode, stop-name and provenance filters; stop and nearby-candidate empty states |
| `routes.html` | Route, corridor, operational-section and provenance filters |
| `history.html` | Commuter journey-history empty state |
| `favourites.html` | Saved-route empty state |
| `admin.html` | Stop, route, timetable and fare-rule forms |

## JavaScript modules (Phase 11)

| Module | Responsibility |
|---|---|
| `js/api.js` | Same-origin ES6 `fetch` wrapper with structured `ApiError`, `credentials: 'same-origin'`, in-memory `X-CSRF-Token` header support, timeout handling, and backend-unavailable detection |
| `js/ui.js` | Safe DOM helpers (`createElement`/`textContent` only), accessible live status banners, field errors (`aria-invalid`/`aria-describedby`), password visibility toggles, and `<dialog>` confirmation modal with `window.confirm` fallback |
| `js/auth.js` | Login, registration (password confirmation, zero `role`/`commuter_type` forwarded), logout, profile loading, and live preference-weight sum checks (`0.990–1.010`, walk limit `(0, 5000]`) |
| `js/planner.js` | Progressive stop autocomplete filters, `origin != destination` validation, route-alternative table rendering with expandable segment breakdowns, fare status formatting (`VERIFIED`/`PROVISIONAL`/`UNAVAILABLE`), and history/favourites actions |
| `js/directory.js` | AMTS/BRTS/Metro stop and route filtering, corridor/operational-section rendering, and coordinate-based nearby candidate lookup (explicitly not verified pedestrian links) |
| `js/admin.js` | Schema-aligned stop, route, timetable (preserving GTFS extended service times `> 24:00:00`), and fare-rule validation with confirmation dialogs and audit-friendly error messages |
| `js/main.js` | Page bootstrapper reading `document.body.dataset.page` and initializing only the matching module |

## Data and methodology boundaries

- Empty states are used until records are returned by the backend; the interface contains no sample transit/account records.
- Fare forms require source identifiers and an evidence-based review status. Missing fares remain unavailable; a missing value is never represented as zero.
- Timetable first/last departure fields are text, so extended GTFS service-day values such as `25:30:00` can be represented.
- Nearby-stop results are candidates based on recorded coordinates, not verified pedestrian links.
- The journey stability label identifies the indicator as heuristic and estimated, not live or empirical reliability.
- Admin forms collect provenance fields. Without JS their submit controls remain disabled; with Phase 11 JS they validate locally and require Phase 12 server-side authorization and audit logging before any record changes.
- No demographic account field such as `commuter_type` is present.

## Local preview

From the repository root, start a standard-library static server bound to loopback:

```powershell
python -m http.server 8766 --bind 127.0.0.1 --directory frontend
```

Open `http://127.0.0.1:8766/`. Stop the process with Ctrl+C after review. This preview does not provide authentication or save form data. Bootstrap styling requires access to jsDelivr; the local stylesheet supplies the Routify layout and responsive fallback styling.

Run the frontend template and ES6 module checks with:

```powershell
python -m unittest tests.test_frontend_templates tests.test_frontend_js -v
```

`tests/test_frontend_js.py` uses an already-installed local `node` binary solely as an optional dev-time syntax/behavior runner (`node --check` and ESM assertions). The repository contains zero `package.json`, `node_modules`, or Node.js runtime dependencies.

## Verification status

- Automated structural, label, schema-field, responsive CSS, and prohibited-feature checks live in `tests/test_frontend_templates.py`.
- Automated ES6 module syntax, security (no unsafe DOM sinks, no `localStorage` credential storage, zero third-party JS frameworks), and validation behavior checks live in `tests/test_frontend_js.py`.
- Phase 10 base page loading at `http://127.0.0.1:8766/` was manually confirmed by the user.
- Automated Chrome DevTools inspection was unavailable in the agent environment (missing `DevToolsActivePort`), so live browser console logs, individual network requests (including jsDelivr CDN loading), and interactive Phase 11 mobile viewport flows were not independently verified via DevTools.

## Integration boundary

Phase 11 provides client-side ES6 logic and CSRF-aware `fetch` integration targeting `/api/*`. Phase 12 connects those endpoints via the localhost-only Python `http.server` bridge (`python -m routify.api.server`, default `http://127.0.0.1:8000/`). See [API_REFERENCE.md](API_REFERENCE.md) for endpoint contracts, auth/CSRF rules, and security boundaries. This prototype must not be exposed as a public production service.
