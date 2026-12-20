/**
 * Routify Phase 11 — Native ES6 page bootstrapper.
 *
 * Detects the active page via document.body.dataset.page and initializes only
 * the matching vanilla ES6 module. Zero third-party frameworks.
 */

import { initCsrfFromMeta } from "./api.js";
import { initAdminPage } from "./admin.js";
import { initAuthNav, initLoginPage, initLogoutControls, initProfilePage, initRegisterPage } from "./auth.js";
import { initDirectoryPage, initRoutesPage } from "./directory.js";
import { initFavouritesPage, initHistoryPage, initPlannerPage } from "./planner.js";

const PAGE_INITIALIZERS = {
  login: initLoginPage,
  register: initRegisterPage,
  profile: initProfilePage,
  planner: initPlannerPage,
  directory: initDirectoryPage,
  routes: initRoutesPage,
  history: initHistoryPage,
  favourites: initFavouritesPage,
  admin: initAdminPage,
};

export function bootstrap(doc = globalThis.document) {
  if (!doc || !doc.body) {
    return;
  }
  initCsrfFromMeta(doc);
  initLogoutControls(doc);
  initAuthNav(doc);
  const page = doc.body.dataset?.page ?? "";
  const init = PAGE_INITIALIZERS[page];
  if (typeof init === "function") {
    init(doc);
  }
}

if (typeof globalThis.document !== "undefined") {
  if (globalThis.document.readyState === "loading") {
    globalThis.document.addEventListener("DOMContentLoaded", () => bootstrap());
  } else {
    bootstrap();
  }
}
