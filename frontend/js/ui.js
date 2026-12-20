/**
 * Routify Phase 11 — Safe DOM, accessible feedback, dialog, and UI helpers.
 *
 * Uses textContent / createElement / setAttribute exclusively (zero innerHTML).
 */

/**
 * Create an element safely with textContent children and explicit attributes.
 */
export function createEl(tag, attrs = {}, children = [], doc = globalThis.document) {
  const el = doc.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) {
      continue;
    }
    if (value === true) {
      el.setAttribute(key, "");
    } else {
      el.setAttribute(key, String(value));
    }
  }
  const items = Array.isArray(children) ? children : [children];
  for (const child of items) {
    if (child === undefined || child === null || child === false) {
      continue;
    }
    if (typeof child === "string" || typeof child === "number") {
      el.appendChild(doc.createTextNode(String(child)));
    } else {
      el.appendChild(child);
    }
  }
  return el;
}

/**
 * Ensure a container has a live status banner region.
 */
export function ensureStatusRegion(container, id = "", doc = globalThis.document) {
  const selector = id ? `#${id}` : "[data-status-region]";
  let region = container.querySelector(selector);
  if (!region) {
    region = createEl(
      "div",
      {
        id: id || undefined,
        class: "status-region",
        "data-status-region": "true",
        "aria-live": "polite",
      },
      [],
      doc,
    );
    container.prepend(region);
  }
  return region;
}

/**
 * Display an accessible feedback banner using safe text nodes.
 */
export function showStatusBanner(region, { kind = "info", title, message, details = [] }, doc = globalThis.document) {
  if (!region) {
    return;
  }
  const role = kind === "error" || kind === "warning" ? "alert" : "status";
  const banner = createEl(
    "div",
    {
      class: `status-banner status-${kind}`,
      role,
    },
    [],
    doc,
  );
  if (title) {
    banner.appendChild(createEl("strong", { class: "status-title" }, title, doc));
  }
  if (message) {
    banner.appendChild(createEl("p", { class: "status-message" }, message, doc));
  }
  if (Array.isArray(details) && details.length > 0) {
    const list = createEl("ul", { class: "status-details" }, [], doc);
    for (const item of details) {
      list.appendChild(createEl("li", {}, String(item), doc));
    }
    banner.appendChild(list);
  }
  region.replaceChildren(banner);
}

export function clearStatusBanner(region) {
  if (region) {
    region.replaceChildren();
  }
}

export function setFieldError(input, message, doc = globalThis.document) {
  if (!input) {
    return;
  }
  const wrapper = input.closest(".field") ?? input.parentElement;
  if (!wrapper) {
    return;
  }
  const errorId = `${input.id || input.name || "field"}-error`;
  let errorEl = wrapper.querySelector(`#${errorId}`);
  if (!errorEl) {
    errorEl = createEl("p", { id: errorId, class: "field-error", role: "alert" }, [], doc);
    wrapper.appendChild(errorEl);
  }
  errorEl.textContent = message;
  input.setAttribute("aria-invalid", "true");
  const describedBy = new Set(
    String(input.getAttribute("aria-describedby") ?? "")
      .split(/\s+/)
      .filter(Boolean),
  );
  describedBy.add(errorId);
  input.setAttribute("aria-describedby", Array.from(describedBy).join(" "));
}

export function clearFieldError(input) {
  if (!input) {
    return;
  }
  const wrapper = input.closest(".field") ?? input.parentElement;
  const errorId = `${input.id || input.name || "field"}-error`;
  const errorEl = wrapper?.querySelector(`#${errorId}`);
  if (errorEl) {
    errorEl.remove();
  }
  input.removeAttribute("aria-invalid");
  const remaining = String(input.getAttribute("aria-describedby") ?? "")
    .split(/\s+/)
    .filter((token) => token && token !== errorId);
  if (remaining.length > 0) {
    input.setAttribute("aria-describedby", remaining.join(" "));
  } else {
    input.removeAttribute("aria-describedby");
  }
}

export function clearFormErrors(form) {
  if (!form) {
    return;
  }
  for (const el of form.querySelectorAll(".field-error")) {
    el.remove();
  }
  for (const input of form.querySelectorAll("[aria-invalid='true']")) {
    input.removeAttribute("aria-invalid");
  }
}

export function applyFieldErrors(form, fieldErrors, doc = globalThis.document) {
  let firstInvalid = null;
  for (const [name, message] of Object.entries(fieldErrors)) {
    const input = form.querySelector(`[name="${name}"]`);
    if (input) {
      setFieldError(input, message, doc);
      if (!firstInvalid) {
        firstInvalid = input;
      }
    }
  }
  if (firstInvalid && typeof firstInvalid.focus === "function") {
    firstInvalid.focus();
  }
}

/**
 * Enable submit buttons that are disabled strictly while JS is absent.
 */
export function enableInteractiveSubmit(form, label = "") {
  if (!form) {
    return;
  }
  const button = form.querySelector('button[type="submit"]');
  if (!button) {
    return;
  }
  button.disabled = false;
  if (label) {
    button.textContent = label;
  }
}

/**
 * Add an accessible Show/Hide toggle next to a password input.
 */
export function enhancePasswordField(input, doc = globalThis.document) {
  if (!input || input.dataset?.passwordEnhanced === "true") {
    return;
  }
  const wrap = createEl("div", { class: "password-wrap" }, [], doc);
  input.parentNode.insertBefore(wrap, input);
  wrap.appendChild(input);

  const toggle = createEl(
    "button",
    {
      type: "button",
      class: "password-toggle",
      "aria-pressed": "false",
      "aria-label": `Show ${input.labels?.[0]?.textContent?.trim() || "password"}`,
    },
    "Show",
    doc,
  );
  toggle.addEventListener("click", () => {
    const reveal = input.type === "password";
    input.type = reveal ? "text" : "password";
    toggle.setAttribute("aria-pressed", reveal ? "true" : "false");
    toggle.textContent = reveal ? "Hide" : "Show";
    toggle.setAttribute(
      "aria-label",
      `${reveal ? "Hide" : "Show"} ${input.labels?.[0]?.textContent?.trim() || "password"}`,
    );
  });
  wrap.appendChild(toggle);
  if (input.dataset) {
    input.dataset.passwordEnhanced = "true";
  }
}

/**
 * Accessible confirmation dialog using native <dialog> with window.confirm fallback.
 */
export function confirmAction(message, title = "Confirm action", doc = globalThis.document) {
  const supportsDialog =
    doc &&
    typeof doc.createElement === "function" &&
    typeof globalThis.HTMLDialogElement === "function" &&
    typeof globalThis.HTMLDialogElement.prototype.showModal === "function";

  if (!supportsDialog) {
    if (typeof globalThis.confirm === "function") {
      return Promise.resolve(Boolean(globalThis.confirm(`${title}\n\n${message}`)));
    }
    return Promise.resolve(false);
  }

  return new Promise((resolve) => {
    const dialog = createEl("dialog", { class: "confirm-dialog", "aria-labelledby": "routify-confirm-title" }, [], doc);
    const heading = createEl("h2", { id: "routify-confirm-title" }, title, doc);
    const body = createEl("p", {}, message, doc);
    const actions = createEl("div", { class: "confirm-actions" }, [], doc);
    const cancelBtn = createEl("button", { type: "button", class: "button button-secondary" }, "Cancel", doc);
    const okBtn = createEl("button", { type: "button", class: "button" }, "Confirm", doc);

    let settled = false;
    const finish = (accepted) => {
      if (settled) {
        return;
      }
      settled = true;
      if (typeof dialog.close === "function" && dialog.open) {
        dialog.close();
      }
      dialog.remove();
      resolve(accepted);
    };

    cancelBtn.addEventListener("click", () => finish(false));
    okBtn.addEventListener("click", () => finish(true));
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      finish(false);
    });

    actions.append(cancelBtn, okBtn);
    dialog.append(heading, body, actions);
    doc.body.appendChild(dialog);
    dialog.showModal();
    cancelBtn.focus();
  });
}

/**
 * Format an API error into honest, user-safe copy without exposing stack traces.
 */
export function formatBackendError(err) {
  if (err?.isBackendUnavailable) {
    return {
      kind: "warning",
      title: "Backend API not connected",
      message:
        "No Phase 12 localhost API responded on this origin. Start python -m routify.api.server (with PYTHONPATH=src) and open http://127.0.0.1:8000/. Nothing was saved, modified, or authenticated.",
    };
  }
  if (err?.status === 401) {
    return {
      kind: "error",
      title: "Sign-in required",
      message: err.message || "Your session is missing or expired. Please sign in again.",
    };
  }
  if (err?.status === 403) {
    return {
      kind: "error",
      title: "Access denied",
      message: err.message || "You do not have server-side permission for this action.",
    };
  }
  if (err?.status === 413) {
    return {
      kind: "error",
      title: "Request too large",
      message: "The submitted data exceeded the backend size limit.",
    };
  }
  if (err?.status === 400 || err?.status === 422) {
    const details = Array.isArray(err.details)
      ? err.details.map(String)
      : err.details && typeof err.details === "object"
        ? Object.entries(err.details).map(([k, v]) => `${k}: ${v}`)
        : [];
    return {
      kind: "error",
      title: "Validation rejected by service",
      message: err.message || "Please review the highlighted fields.",
      details,
    };
  }
  return {
    kind: "error",
    title: "Service request failed",
    message: err?.message || "An unexpected error occurred. No changes were confirmed.",
  };
}
