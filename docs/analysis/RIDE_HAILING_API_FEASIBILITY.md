# Ride-Hailing Provider API Feasibility Audit — Routify

**Audit date:** 2026-12-20  
**Scope:** Official documentation, developer portals, terms of service, and written access requirements for **Uber**, **Ola**, **Rapido**, and **Bharat Taxi** for potential integration into Routify (Ahmedabad).  
**Integrity rule:** No private API reverse-engineering, no scraping, no invented fares, no simulated ETAs, and no unauthorized comparative-fare displays.

---

## 1. Summary Decision Matrix

| Provider | Official Public API? | Partner Approval Required? | Fare Estimates? | Pickup ETA? | Ahmedabad Support? | Terms Permit Comparison? | Official Deep Link? | **Routify Decision** |
|---|---|---|---|---|---|---|---|---|
| **Uber** | Restricted developer platform | Yes (BD / compliance approval for sensitive endpoints) | Restricted (`GET /v1.2/estimates/price`) | Restricted | Service operates in Ahmedabad | **NO — explicitly prohibited (§ II B)** | Yes (`https://m.uber.com/` Universal Link & `uber://riderequest`) | **DO NOT INTEGRATE FARE COMPARISON.** Deep link possible later only if approved `client_id` obtained and terms satisfied. |
| **Ola Cabs** | Invite-only (`affiliates@olacabs.com`) | Yes (case-by-case corporate partnership) | Only for approved partners | Only for approved partners | Service operates in Ahmedabad | Unverified (requires written partner agreement) | Partner-approved deep linking only | **NO-GO (no credentials / invite-only).** Exclude from live comparisons. |
| **Rapido** | **No** official public third-party API | Private business agreement only | Not publicly available | Not publicly available | Service operates in Ahmedabad | N/A | Not officially published for web | **NO-GO (no official public API).** Do not scrape or reverse-engineer. |
| **Bharat Taxi** | **No** self-serve public consumer API (ONDC/Beckn-aligned cooperative platform) | Ecosystem/network participation required | Not publicly documented for third-party web apps | Not publicly documented | Launched in Gujarat incl. Ahmedabad | Depends on ONDC network participant terms | Not officially published for web | **DEFER / NO-GO for current prototype.** Monitor official ONDC mobility buyer-app documentation. |

---

## 2. Provider-by-Provider Evidence

### 2.1 Uber
- **Official references:**
  - Price Estimates endpoint (`GET /v1.2/estimates/price`) — `https://developer.uber.com/`
  - API Terms of Use (§ II B — anti-competition / comparison restriction)
  - Ride Request Deep Links / Universal Links (`https://m.uber.com/looking`, `uber://riderequest`) — `https://developer.uber.com/docs/riders/ride-requests/tutorials/deep-links/introduction`
- **Key findings:**
  - Uber explicitly states in its Price Estimates API documentation that **using the Uber API to offer price comparisons with competitive third-party services violates § II B of the API Terms of Use** and risks immediate revocation of API access.
  - Sensitive API endpoints require formal Uber Business Development / compliance approval.
  - Deep linking via `https://m.uber.com/` is officially documented, passing `client_id`, `action=setPickup`, `pickup[latitude]`, `pickup[longitude]`, `dropoff[latitude]`, `dropoff[longitude]`, and `dropoff[formatted_address]`.
- **Decision:** **Do NOT implement Uber fare/ETA comparison** in Routify. No production credentials are present, and comparative fare display violates Uber's written Terms of Use.

### 2.2 Ola Cabs
- **Official references:**
  - Ola Developer / Affiliates portal (`affiliates@olacabs.com`) — invite-only onboarding documentation.
- **Key findings:**
  - Full API integration and developer onboarding are **invite-only / restricted** to approved corporate partners.
  - Manual email requests require app/website profile, store download metrics, proposed use case, and estimated monthly ride volume. Approval is not guaranteed for an academic prototype.
  - Both full API integration and deep linking are governed by partner approval.
- **Decision:** **NO-GO.** No credentials or written approval exist. Do not simulate Ola fares or ETAs.

### 2.3 Rapido
- **Official references:**
  - No official public third-party developer portal found.
- **Key findings:**
  - Rapido does not offer a self-serve public API for external developers.
  - Community scrapers and unofficial reverse-engineered endpoint lists exist on third-party sites (e.g., GitHub/Apify), which are **expressly excluded** under Routify's compliance and data-integrity rules.
- **Decision:** **NO-GO.** Do not scrape, reverse-engineer, or mock Rapido data.

### 2.4 Bharat Taxi
- **Official references:**
  - Ministry of Cooperation / Press Information Bureau announcements & `https://bharattaxiapp.com/` (Sahakar Taxi Cooperative Limited, registered under the Multi-State Cooperative Societies Act, 2002).
  - Gujarat / Ahmedabad launch announced via Chief Minister's Office Gujarat and PIB.
- **Key findings:**
  - Bharat Taxi is a zero-commission cooperative-owned mobility platform aligned with open public digital infrastructure (**ONDC / Beckn protocol**, DigiLocker, NPCI).
  - Vehicle categories include two-wheelers, auto-rickshaws, and four-wheeler cabs.
  - However, Bharat Taxi does **not** publish a self-serve consumer REST API portal with direct API keys for independent student/academic prototypes. Integration would require formal onboarding as an ONDC mobility Buyer App participant under network governance rules.
- **Decision:** **DEFER / NO-GO for direct integration now.** Most promising future open-protocol candidate for Ahmedabad if Routify later pursues formal ONDC Buyer App participation; excluded from live comparisons today because no credentials or sandbox endpoint are available.

---

## 3. Architectural & Security Outcome

- **Zero ride-hailing adapters, mock fares, or fake ETAs were added** to Routify.
- **Zero credentials or API keys** are required or stored in the repository.
- Future authorized provider integrations (if credentials and written terms approval are obtained) must:
  1. Keep all keys strictly in environment variables (never version-controlled).
  2. Never violate provider anti-comparison clauses.
  3. Preserve source provenance and separate live third-party quotes from public transport data.
