# Routify Frontend Guide — Phase 10

## Scope

The `frontend/` directory contains the Phase 10 static HTML5 and CSS3 presentation layer. Each page uses the Bootstrap 5.3.3 stylesheet from jsDelivr plus the local responsive overrides in `css/styles.css`. No JavaScript, backend framework, transport fixture or client-side business calculation is included.

The forms and navigation show the approved interface and data fields. Submit controls are disabled until the later localhost API integration. The role labels are visual context only; they do not authenticate a person or authorize an operation. The Phase 12 backend must enforce account ownership and administrator access.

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

## Data and methodology boundaries

- Empty states are used until records are returned by the backend; the interface contains no sample transit/account records.
- Fare forms require source identifiers and an evidence-based review status. Missing fares remain unavailable; a missing value is never represented as zero.
- Timetable first/last departure fields are text, so extended GTFS service-day values such as `25:30:00` can be represented.
- Nearby-stop results are candidates based on recorded coordinates, not verified pedestrian links.
- The journey stability label identifies the indicator as heuristic and estimated, not live or empirical reliability.
- Admin forms collect provenance fields. They are disabled until an authorized backend validates and audits changes.
- No demographic account field such as `commuter_type` is present.

## Local preview

From the repository root, start a standard-library static server bound to loopback:

```powershell
python -m http.server 8766 --bind 127.0.0.1 --directory frontend
```

Open `http://127.0.0.1:8766/`. Stop the process with Ctrl+C after review. This preview does not provide authentication or save form data. Bootstrap styling requires access to jsDelivr; the local stylesheet supplies the Routify layout and responsive fallback styling.

Run the static template checks with:

```powershell
python -m unittest tests.test_frontend_templates -v
```

## Verification status

- Automated structural, label, schema-field, responsive CSS, and prohibited-feature checks live in `tests/test_frontend_templates.py`.
- The user manually opened `http://127.0.0.1:8766/` and confirmed the pages load correctly.
- Automated Chrome DevTools inspection was unavailable in the agent environment (missing `DevToolsActivePort`), so browser console logs, individual network requests (including jsDelivr CDN loading), and interactive mobile viewport checks were not independently verified.

## Integration boundary

The Phase 10 pages do not call API endpoints. Phase 11 owns browser-side JavaScript behavior, and Phase 12 owns the localhost-only Python API, authentication, validation, database operations and server-side role checks. This frontend must not be exposed as a public production service.
