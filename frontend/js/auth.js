/**
 * Routify Phase 11 — Authentication, profile & preference validation module.
 *
 * Strictly enforces:
 * - Zero demographic fields (no commuter_type).
 * - Public registration never sends a role field.
 * - Passwords are never stored in localStorage or logged.
 * - Preference weights match database chk_pref_weights_sum (0.990–1.010).
 */

import { apiGet, apiPost, apiPut, clearCsrfToken } from "./api.js";
import {
  applyFieldErrors,
  clearFormErrors,
  confirmAction,
  createEl,
  enableInteractiveSubmit,
  enhancePasswordField,
  ensureStatusRegion,
  formatBackendError,
  showStatusBanner,
} from "./ui.js";

export const WEIGHT_FIELDS = [
  "weight_duration",
  "weight_cost",
  "weight_walking",
  "weight_transfers",
  "weight_stability",
];

export const WEIGHT_SUM_MIN = 0.99;
export const WEIGHT_SUM_MAX = 1.01;
export const MAX_WALK_LIMIT_M = 5000;

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function hasOwn(obj, key) {
  return Object.prototype.hasOwnProperty.call(obj, key);
}

function parseFiniteNumber(raw) {
  if (raw === "" || raw === null || raw === undefined) {
    return null;
  }
  const num = Number(raw);
  return Number.isFinite(num) ? num : NaN;
}

export function validateEmail(email) {
  const value = String(email ?? "").trim();
  if (!value) {
    return "Enter an email address.";
  }
  if (value.length > 255) {
    return "Email address must be 255 characters or fewer.";
  }
  if (!EMAIL_PATTERN.test(value)) {
    return "Enter a valid email address.";
  }
  return null;
}

export function validateFullName(name) {
  const value = String(name ?? "").trim();
  if (value.length < 2) {
    return "Full name must be at least 2 characters.";
  }
  if (value.length > 120) {
    return "Full name must be 120 characters or fewer.";
  }
  return null;
}

export function validatePassword(password, { isNew = false } = {}) {
  const value = String(password ?? "");
  if (!value) {
    return "Enter a password.";
  }
  if (isNew && value.length < 8) {
    return "Choose a password of at least 8 characters.";
  }
  return null;
}

export function validatePasswordMatch(password, confirmPassword) {
  if (!confirmPassword) {
    return "Confirm your password.";
  }
  if (String(password) !== String(confirmPassword)) {
    return "Password and confirmation do not match.";
  }
  return null;
}

export function validateLoginInput(input = {}) {
  const errors = {};
  const emailError = validateEmail(input.email);
  if (emailError) errors.email = emailError;
  const passwordError = validatePassword(input.password, { isNew: false });
  if (passwordError) errors.password = passwordError;
  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      email: String(input.email ?? "").trim(),
      password: String(input.password ?? ""),
    },
  };
}

export function validateRegistrationInput(input = {}) {
  const errors = {};
  if (hasOwn(input, "commuter_type")) {
    errors.commuter_type = "Demographic commuter categories are not supported.";
  }
  const nameError = validateFullName(input.full_name);
  if (nameError) errors.full_name = nameError;
  const emailError = validateEmail(input.email);
  if (emailError) errors.email = emailError;
  const passwordError = validatePassword(input.password, { isNew: true });
  if (passwordError) errors.password = passwordError;
  const matchError = validatePasswordMatch(input.password, input.confirm_password);
  if (matchError) errors.confirm_password = matchError;

  // Never forward any role or demographic field on public registration.
  return {
    valid: Object.keys(errors).length === 0,
    errors,
    payload: {
      full_name: String(input.full_name ?? "").trim(),
      email: String(input.email ?? "").trim(),
      password: String(input.password ?? ""),
    },
  };
}

export function validatePreferences(input = {}) {
  const errors = {};
  const weights = {};
  let sum = 0;

  if (hasOwn(input, "commuter_type")) {
    errors.commuter_type = "Demographic commuter categories are not supported.";
  }

  for (const field of WEIGHT_FIELDS) {
    const num = parseFiniteNumber(input[field]);
    if (num === null) {
      errors[field] = "Enter a weight between 0 and 1.";
    } else if (Number.isNaN(num) || num < 0 || num > 1) {
      errors[field] = "Weight must be a number from 0 to 1.";
    } else {
      weights[field] = num;
      sum += num;
    }
  }

  const allWeightsValid = WEIGHT_FIELDS.every((f) => !errors[f]);
  if (allWeightsValid && (sum < WEIGHT_SUM_MIN || sum > WEIGHT_SUM_MAX)) {
    errors.weight_duration = `Preference weights must sum between ${WEIGHT_SUM_MIN.toFixed(3)} and ${WEIGHT_SUM_MAX.toFixed(3)} (currently ${sum.toFixed(3)}).`;
  }

  const walkLimit = parseFiniteNumber(input.max_walk_distance_m);
  if (walkLimit === null) {
    errors.max_walk_distance_m = "Enter a maximum walking distance in metres.";
  } else if (Number.isNaN(walkLimit) || walkLimit <= 0 || walkLimit > MAX_WALK_LIMIT_M) {
    errors.max_walk_distance_m = `Maximum walking distance must be greater than 0 and at most ${MAX_WALK_LIMIT_M} m.`;
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
    weightSum: allWeightsValid ? Number(sum.toFixed(3)) : null,
    payload: {
      ...weights,
      max_walk_distance_m: walkLimit,
      uses_smart_card: Boolean(input.uses_smart_card),
    },
  };
}

export function validateProfileAndPreferences(input = {}) {
  const errors = {};
  const nameError = validateFullName(input.full_name);
  if (nameError) errors.full_name = nameError;
  const emailError = validateEmail(input.email);
  if (emailError) errors.email = emailError;
  const prefs = validatePreferences(input);
  Object.assign(errors, prefs.errors);
  return {
    valid: Object.keys(errors).length === 0,
    errors,
    weightSum: prefs.weightSum,
    profilePayload: {
      full_name: String(input.full_name ?? "").trim(),
      email: String(input.email ?? "").trim(),
    },
    preferencesPayload: prefs.payload,
  };
}

function readFormObject(form) {
  const data = {};
  const fd = new FormData(form);
  for (const [k, v] of fd.entries()) {
    data[k] = typeof v === "string" ? v : "";
  }
  const smartCard = form.querySelector('[name="uses_smart_card"]');
  if (smartCard) {
    data.uses_smart_card = Boolean(smartCard.checked);
  }
  return data;
}

export function initLoginPage(doc = globalThis.document, api = { post: apiPost }) {
  const form = doc.querySelector("main form.form-panel");
  if (!form) return;
  form.setAttribute("novalidate", "novalidate");
  const statusRegion = ensureStatusRegion(form, "login-status", doc);
  const passwordInput = form.querySelector('[name="password"]');
  enhancePasswordField(passwordInput, doc);
  enableInteractiveSubmit(form, "Sign in");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFormErrors(form);
    const result = validateLoginInput(readFormObject(form));
    if (!result.valid) {
      applyFieldErrors(form, result.errors, doc);
      showStatusBanner(statusRegion, {
        kind: "error",
        title: "Check your sign-in details",
        message: "Fix the highlighted fields and try again.",
      }, doc);
      return;
    }

    try {
      await api.post("/api/auth/login", result.payload);
      if (passwordInput) passwordInput.value = "";
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Signed in",
        message: "Your session is active.",
      }, doc);
      await initAuthNav(doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  });
}

export function initRegisterPage(doc = globalThis.document, api = { post: apiPost }) {
  const form = doc.querySelector("main form.form-panel");
  if (!form) return;
  form.setAttribute("novalidate", "novalidate");
  const statusRegion = ensureStatusRegion(form, "register-status", doc);
  const passwordInput = form.querySelector('[name="password"]');
  const confirmInput = form.querySelector('[name="confirm_password"]');
  enhancePasswordField(passwordInput, doc);
  enhancePasswordField(confirmInput, doc);
  enableInteractiveSubmit(form, "Create commuter account");

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFormErrors(form);
    const result = validateRegistrationInput(readFormObject(form));
    if (!result.valid) {
      applyFieldErrors(form, result.errors, doc);
      showStatusBanner(statusRegion, {
        kind: "error",
        title: "Check your account details",
        message: "Fix the highlighted fields before creating your account.",
      }, doc);
      return;
    }

    try {
      await api.post("/api/auth/register", result.payload);
      if (passwordInput) passwordInput.value = "";
      if (confirmInput) confirmInput.value = "";
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Commuter account created",
        message: "You can now sign in with your new account.",
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  });
}

export function initProfilePage(doc = globalThis.document, api = { get: apiGet, put: apiPut }) {
  const form = doc.querySelector("main form.form-panel");
  if (!form) return;
  form.setAttribute("novalidate", "novalidate");
  const statusRegion = ensureStatusRegion(form, "profile-status", doc);
  enableInteractiveSubmit(form, "Save preferences");

  let weightSummary = form.querySelector("#weight-sum-indicator");
  if (!weightSummary) {
    weightSummary = doc.createElement("p");
    weightSummary.id = "weight-sum-indicator";
    weightSummary.className = "weight-summary";
    weightSummary.setAttribute("role", "status");
    const lastFieldset = form.querySelectorAll("fieldset")[1] ?? form;
    lastFieldset.appendChild(weightSummary);
  }

  const updateWeightSummary = () => {
    let sum = 0;
    let entered = 0;
    for (const field of WEIGHT_FIELDS) {
      const input = form.querySelector(`[name="${field}"]`);
      const num = parseFiniteNumber(input?.value);
      if (num !== null && !Number.isNaN(num)) {
        sum += num;
        entered += 1;
      }
    }
    if (entered === 0) {
      weightSummary.textContent = "Preference weight sum: not entered yet (target 0.990–1.010).";
      weightSummary.dataset.state = "empty";
    } else if (entered < WEIGHT_FIELDS.length) {
      weightSummary.textContent = `Preference weight sum so far: ${sum.toFixed(3)} (${entered}/${WEIGHT_FIELDS.length} weights entered).`;
      weightSummary.dataset.state = "partial";
    } else if (sum >= WEIGHT_SUM_MIN && sum <= WEIGHT_SUM_MAX) {
      weightSummary.textContent = `Preference weight sum: ${sum.toFixed(3)} (valid).`;
      weightSummary.dataset.state = "valid";
    } else {
      weightSummary.textContent = `Preference weight sum: ${sum.toFixed(3)} (must be between ${WEIGHT_SUM_MIN.toFixed(3)} and ${WEIGHT_SUM_MAX.toFixed(3)}).`;
      weightSummary.dataset.state = "invalid";
    }
  };

  for (const field of WEIGHT_FIELDS) {
    form.querySelector(`[name="${field}"]`)?.addEventListener("input", updateWeightSummary);
  }
  updateWeightSummary();

  // Check session state cleanly first so signed-out visitors don't trigger expected 401 console errors.
  (async () => {
    try {
      const sessionState = await api.get("/api/auth/session");
      if (!sessionState?.authenticated) {
        return;
      }
      const [profile, prefs] = await Promise.all([
        api.get("/api/profile"),
        api.get("/api/preferences"),
      ]);
      if (profile && typeof profile === "object") {
        const nameEl = form.querySelector('[name="full_name"]');
        const emailEl = form.querySelector('[name="email"]');
        if (nameEl && typeof profile.full_name === "string") nameEl.value = profile.full_name;
        if (emailEl && typeof profile.email === "string") emailEl.value = profile.email;
      }
      if (prefs && typeof prefs === "object") {
        for (const field of [...WEIGHT_FIELDS, "max_walk_distance_m"]) {
          const el = form.querySelector(`[name="${field}"]`);
          if (el && prefs[field] !== undefined && prefs[field] !== null) {
            el.value = String(prefs[field]);
          }
        }
        const smartCard = form.querySelector('[name="uses_smart_card"]');
        if (smartCard) smartCard.checked = Boolean(prefs.uses_smart_card);
        updateWeightSummary();
      }
    } catch (err) {
      if (!err?.isBackendUnavailable && err?.status !== 401) {
        showStatusBanner(statusRegion, formatBackendError(err), doc);
      }
    }
  })();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFormErrors(form);
    const result = validateProfileAndPreferences(readFormObject(form));
    if (!result.valid) {
      applyFieldErrors(form, result.errors, doc);
      showStatusBanner(statusRegion, {
        kind: "error",
        title: "Check your profile and preferences",
        message: "Weights must sum between 0.990 and 1.010, and walk limit must be positive.",
      }, doc);
      return;
    }

    try {
      await api.put("/api/profile", result.profilePayload);
      await api.put("/api/preferences", result.preferencesPayload);
      showStatusBanner(statusRegion, {
        kind: "success",
        title: "Preferences saved",
        message: `Saved account details and preferences (weight sum ${result.weightSum.toFixed(3)}).`,
      }, doc);
    } catch (err) {
      showStatusBanner(statusRegion, formatBackendError(err), doc);
    }
  });
}

export function renderAccountNav(container, sessionState, doc = globalThis.document, { isAdminPage = false } = {}) {
  if (!container) return;
  const roleLabel = isAdminPage ? "Administrator view" : "Commuter view";
  const nodes = [createEl("span", { class: "role-tag" }, roleLabel, doc)];

  if (sessionState?.authenticated && sessionState.user) {
    const displayName = String(sessionState.user.full_name || sessionState.user.email || "Account").trim();
    nodes.push(createEl("a", { href: "profile.html", class: "account-user" }, displayName, doc));
    nodes.push(createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "logout" }, "Sign out", doc));
    container.dataset.authState = "authenticated";
  } else if (sessionState?.error) {
    nodes.push(createEl("a", { href: "login.html" }, "Sign in", doc));
    if (!isAdminPage) {
      nodes.push(createEl("a", { class: "button button-small", href: "register.html" }, "Register", doc));
    }
    container.dataset.authState = "error";
  } else {
    nodes.push(createEl("a", { href: "login.html" }, "Sign in", doc));
    if (!isAdminPage) {
      nodes.push(createEl("a", { class: "button button-small", href: "register.html" }, "Register", doc));
    }
    container.dataset.authState = "anonymous";
  }
  container.replaceChildren(...nodes);
}

export async function initAuthNav(doc = globalThis.document, api = { get: apiGet, post: apiPost }) {
  const container = doc.querySelector("header .account-links");
  if (!container) return;
  const isAdminPage = doc.body?.dataset?.page === "admin";
  try {
    const state = await api.get("/api/auth/session");
    renderAccountNav(container, state, doc, { isAdminPage });
    initLogoutControls(container, api);
  } catch {
    // Keep network/outage state distinct from a genuinely signed-out session.
    renderAccountNav(container, { authenticated: false, error: true }, doc, { isAdminPage });
  }
}

export function initLogoutControls(root = globalThis.document, api = { post: apiPost }) {
  const ownerDoc = root?.ownerDocument ?? root ?? globalThis.document;
  for (const button of root.querySelectorAll('[data-action="logout"]')) {
    if (button.dataset.logoutBound === "true") continue;
    button.dataset.logoutBound = "true";
    button.addEventListener("click", async () => {
      const confirmed = await confirmAction("Sign out of your current Routify session?", "Sign out", ownerDoc);
      if (!confirmed) return;
      const statusRegion = ensureStatusRegion(ownerDoc.querySelector("main") ?? ownerDoc.body, "session-status", ownerDoc);
      try {
        await api.post("/api/auth/logout");
        clearCsrfToken();
        showStatusBanner(statusRegion, {
          kind: "success",
          title: "Signed out",
          message: "Your session has been ended.",
        }, ownerDoc);
        const navContainer = ownerDoc.querySelector("header .account-links");
        if (navContainer) {
          renderAccountNav(navContainer, { authenticated: false, user: null }, ownerDoc, {
            isAdminPage: ownerDoc.body?.dataset?.page === "admin",
          });
        }
      } catch (err) {
        showStatusBanner(statusRegion, formatBackendError(err), ownerDoc);
      }
    });
  }
}
