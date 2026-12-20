/**
 * Routify Phase 11 — CSRF-aware ES6 fetch wrapper.
 *
 * Strictly uses native Fetch API with same-origin credentials and in-memory
 * CSRF token storage (never stores passwords or tokens in localStorage).
 */

const STATE_CHANGING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const BACKEND_UNAVAILABLE_STATUSES = new Set([404, 405, 501]);

let csrfToken = null;

export class ApiError extends Error {
  /**
   * @param {string} message
   * @param {{
   *   status?: number,
   *   code?: string,
   *   details?: unknown,
   *   isBackendUnavailable?: boolean,
   * }} [options]
   */
  constructor(message, options = {}) {
    super(message);
    this.name = "ApiError";
    this.status = options.status ?? 0;
    this.code = options.code ?? "API_ERROR";
    this.details = options.details ?? null;
    this.isBackendUnavailable = Boolean(options.isBackendUnavailable);
  }
}

export function getCsrfToken() {
  return csrfToken;
}

export function setCsrfToken(token) {
  if (typeof token === "string" && token.trim().length > 0) {
    csrfToken = token.trim();
  } else {
    csrfToken = null;
  }
  return csrfToken;
}

export function clearCsrfToken() {
  csrfToken = null;
}

export function initCsrfFromMeta(doc = globalThis.document) {
  if (!doc || typeof doc.querySelector !== "function") {
    return null;
  }
  const meta = doc.querySelector('meta[name="csrf-token"]');
  const content = meta?.getAttribute("content");
  if (content && content.trim().length > 0) {
    return setCsrfToken(content);
  }
  return csrfToken;
}

function isSameOriginApiPath(path) {
  if (typeof path !== "string" || path.length === 0) {
    return false;
  }
  if (path.startsWith("/api/")) {
    return !path.startsWith("//");
  }
  return false;
}

function extractErrorPayload(data, status) {
  if (data && typeof data === "object") {
    const code =
      typeof data.code === "string"
        ? data.code
        : typeof data.error_code === "string"
          ? data.error_code
          : `HTTP_${status}`;
    const message =
      typeof data.message === "string"
        ? data.message
        : typeof data.error === "string"
          ? data.error
          : `Request failed with status ${status}.`;
    return {
      code,
      message,
      details: data.details ?? data.errors ?? null,
    };
  }
  return {
    code: `HTTP_${status}`,
    message: `Request failed with status ${status}.`,
    details: null,
  };
}

/**
 * Perform a same-origin JSON API request.
 *
 * @param {string} path Relative path starting with "/api/".
 * @param {{
 *   method?: string,
 *   body?: unknown,
 *   headers?: Record<string, string>,
 *   timeoutMs?: number,
 *   fetchImpl?: typeof fetch,
 * }} [options]
 */
export async function apiRequest(path, options = {}) {
  if (!isSameOriginApiPath(path)) {
    throw new ApiError("API requests must target a same-origin /api/ path.", {
      status: 0,
      code: "INVALID_API_PATH",
    });
  }

  const fetchImpl = options.fetchImpl ?? globalThis.fetch;
  if (typeof fetchImpl !== "function") {
    throw new ApiError("Fetch API is unavailable in this environment.", {
      status: 0,
      code: "FETCH_UNAVAILABLE",
      isBackendUnavailable: true,
    });
  }

  const method = String(options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers ?? {});
  headers.set("Accept", "application/json");

  if (STATE_CHANGING_METHODS.has(method) && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }

  const init = {
    method,
    headers,
    credentials: "same-origin",
  };

  if (options.body !== undefined) {
    if (!headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    init.body =
      typeof options.body === "string"
        ? options.body
        : JSON.stringify(options.body);
  }

  const timeoutMs = options.timeoutMs ?? 15000;
  let controller = null;
  let timerId = null;
  if (typeof AbortController === "function" && timeoutMs > 0) {
    controller = new AbortController();
    init.signal = controller.signal;
    timerId = setTimeout(() => controller.abort(), timeoutMs);
  }

  let response;
  try {
    response = await fetchImpl(path, init);
  } catch (err) {
    const isAbort = err && err.name === "AbortError";
    throw new ApiError(
      isAbort
        ? "The request timed out before the backend service responded."
        : "Unable to reach the backend service. Ensure the Phase 12 localhost API is running.",
      {
        status: 0,
        code: isAbort ? "REQUEST_TIMEOUT" : "NETWORK_ERROR",
        isBackendUnavailable: !isAbort,
      },
    );
  } finally {
    if (timerId !== null) {
      clearTimeout(timerId);
    }
  }

  const responseCsrf = response.headers?.get?.("X-CSRF-Token");
  if (responseCsrf) {
    setCsrfToken(responseCsrf);
  }

  if (response.status === 204) {
    return null;
  }

  const contentType = String(response.headers?.get?.("Content-Type") ?? "").toLowerCase();
  const rawText = await response.text();
  const expectsJson = contentType.includes("application/json");

  let data = null;
  if (rawText.length > 0 && expectsJson) {
    try {
      data = JSON.parse(rawText);
    } catch {
      throw new ApiError("The backend returned malformed JSON.", {
        status: response.status,
        code: "INVALID_JSON",
      });
    }
  }

  if (!response.ok) {
    const isUnavailable =
      BACKEND_UNAVAILABLE_STATUSES.has(response.status) || !expectsJson;
    if (isUnavailable && BACKEND_UNAVAILABLE_STATUSES.has(response.status)) {
      throw new ApiError(
        "No backend API endpoint is connected yet (Phase 12). Nothing was saved or authenticated.",
        {
          status: response.status,
          code: "BACKEND_UNAVAILABLE",
          isBackendUnavailable: true,
        },
      );
    }
    const parsed = extractErrorPayload(data, response.status);
    throw new ApiError(parsed.message, {
      status: response.status,
      code: parsed.code,
      details: parsed.details,
      isBackendUnavailable: isUnavailable,
    });
  }

  if (!expectsJson) {
    throw new ApiError(
      "Expected a JSON response from the backend API. No Phase 12 API server appears to be connected.",
      {
        status: response.status,
        code: "UNEXPECTED_CONTENT_TYPE",
        isBackendUnavailable: true,
      },
    );
  }

  if (data && typeof data === "object" && typeof data.csrf_token === "string") {
    setCsrfToken(data.csrf_token);
  }

  return data;
}

export function apiGet(path, options = {}) {
  return apiRequest(path, { ...options, method: "GET" });
}

export function apiPost(path, body, options = {}) {
  return apiRequest(path, { ...options, method: "POST", body });
}

export function apiPut(path, body, options = {}) {
  return apiRequest(path, { ...options, method: "PUT", body });
}

export function apiPatch(path, body, options = {}) {
  return apiRequest(path, { ...options, method: "PATCH", body });
}

export function apiDelete(path, options = {}) {
  return apiRequest(path, { ...options, method: "DELETE" });
}
