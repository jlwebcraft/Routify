/**
 * Routify Slice 4 — Reusable vertical journey timeline & detail view.
 *
 * Pure Vanilla ES6 module using safe DOM construction exclusively
 * (createEl / textContent; zero innerHTML, zero browser storage, zero console logs).
 *
 * Renders solely from backend-supplied ``summary`` and ``legs[]`` without
 * guessing, reconstructing segments, or fabricating missing times, walks, or fares.
 */

import { createEl } from "./ui.js";

const MODE_LABELS = {
  AMTS: "AMTS",
  BRTS: "BRTS",
  METRO: "Ahmedabad Metro",
};

const MODE_BADGE_CLASSES = {
  AMTS: "mode-badge mode-badge-amts",
  BRTS: "mode-badge mode-badge-brts",
  METRO: "mode-badge mode-badge-metro",
};

const MODE_ITEM_CLASSES = {
  AMTS: "timeline-item-ride timeline-item-amts",
  BRTS: "timeline-item-ride timeline-item-brts",
  METRO: "timeline-item-ride timeline-item-metro",
};

function isFiniteNumber(value) {
  if (value === null || value === undefined || value === "" || typeof value === "boolean") {
    return false;
  }
  const num = Number(value);
  return Number.isFinite(num);
}

function cleanText(value) {
  if (value === null || value === undefined) {
    return "";
  }
  return String(value).trim();
}

function safeStopName(name, fallback = "Stop name unavailable") {
  const txt = cleanText(name);
  return txt || fallback;
}

export function formatTimelineDistance(metres) {
  if (!isFiniteNumber(metres)) {
    return "Walking distance unavailable";
  }
  const m = Number(metres);
  if (m < 0) {
    return "Walking distance unavailable";
  }
  if (m >= 1000) {
    return `${(m / 1000).toFixed(1)} km`;
  }
  return `${Math.round(m)} m`;
}

export function formatTimelineMinutes(minutes, { estimatedSuffix = true } = {}) {
  if (!isFiniteNumber(minutes)) {
    return null;
  }
  const mins = Number(minutes);
  if (mins < 0) {
    return null;
  }
  const rounded = mins > 0 && mins < 1 ? 1 : Math.round(mins);
  return estimatedSuffix ? `${rounded} min (estimated)` : `${rounded} min`;
}

export function formatTimelineWalkMeta(distanceM, durationMin, durationStatus = "ESTIMATED") {
  const isUnavailable = String(durationStatus ?? "").toUpperCase() === "UNAVAILABLE";
  const hasDist = isFiniteNumber(distanceM) && Number(distanceM) >= 0;
  const hasDur = !isUnavailable && isFiniteNumber(durationMin) && Number(durationMin) >= 0;

  if (!hasDist && !hasDur) {
    return {
      text: "Walking distance and duration unavailable",
      complete: false,
    };
  }
  if (hasDist && !hasDur) {
    return {
      text: `${formatTimelineDistance(distanceM)} · Walking duration unavailable`,
      complete: false,
    };
  }
  if (!hasDist && hasDur) {
    return {
      text: `Walking distance unavailable · ${formatTimelineMinutes(durationMin, { estimatedSuffix: true })}`,
      complete: false,
    };
  }
  return {
    text: `${formatTimelineDistance(distanceM)} · ${formatTimelineMinutes(durationMin, { estimatedSuffix: true })}`,
    complete: true,
  };
}

export function formatServiceWindow(serviceWindow) {
  if (!serviceWindow || typeof serviceWindow !== "object") {
    return null;
  }
  const first = cleanText(serviceWindow.first_departure);
  const last = cleanText(serviceWindow.last_departure);
  if (!first || !last) {
    return null;
  }
  // Preserve extended GTFS service-day hours (e.g. 24:30:00 -> 24:30) without wrapping mod 24.
  const trimSeconds = (val) => {
    const match = val.match(/^(\d{1,3}:\d{2})(?::\d{2})?$/);
    return match ? match[1] : val;
  };
  const label = `Recorded service window: ${trimSeconds(first)}–${trimSeconds(last)}`;
  return serviceWindow.is_estimated ? `${label} (estimated)` : label;
}

export function formatTimelineFare(fareStatus, fareAmountInr, preformattedLabel = "") {
  const normalized = String(fareStatus ?? "UNAVAILABLE").toUpperCase();
  if (preformattedLabel && cleanText(preformattedLabel)) {
    const trimmed = cleanText(preformattedLabel);
    if (normalized === "UNAVAILABLE") {
      return { text: "Fare unavailable", chipClass: "fare-chip fare-chip-unavailable" };
    }
    if (normalized === "VERIFIED") {
      return { text: trimmed, chipClass: "fare-chip fare-chip-verified" };
    }
    if (normalized === "PROVISIONAL") {
      return { text: trimmed, chipClass: "fare-chip fare-chip-provisional" };
    }
  }
  if (normalized === "UNAVAILABLE" || !isFiniteNumber(fareAmountInr)) {
    return { text: "Fare unavailable", chipClass: "fare-chip fare-chip-unavailable" };
  }
  const amt = Number(fareAmountInr);
  if (amt < 0) {
    return { text: "Fare unavailable", chipClass: "fare-chip fare-chip-unavailable" };
  }
  if (normalized === "VERIFIED") {
    return { text: `₹${amt.toFixed(2)} (verified)`, chipClass: "fare-chip fare-chip-verified" };
  }
  if (normalized === "PROVISIONAL") {
    return { text: `₹${amt.toFixed(2)} (estimated fare)`, chipClass: "fare-chip fare-chip-provisional" };
  }
  return { text: "Fare unavailable", chipClass: "fare-chip fare-chip-unavailable" };
}

function resolveModeLabel(modeId, modeLabel) {
  const provided = cleanText(modeLabel);
  if (provided) return provided;
  const key = cleanText(modeId).toUpperCase();
  return MODE_LABELS[key] ?? "Transit";
}

function resolveRideRouteTitle(leg) {
  const display = cleanText(leg.display_label);
  if (display) return display;
  const modeLabel = resolveModeLabel(leg.mode_id, leg.mode_label);
  const code = cleanText(leg.route_code);
  const name = cleanText(leg.route_name);
  if (code) return `${modeLabel} ${code}`;
  if (name) return `${modeLabel} · ${name}`;
  return modeLabel;
}

function resolveOriginDestinationLabels(journey, context = {}) {
  const legs = Array.isArray(journey?.legs) ? journey.legs : [];
  const firstLeg = legs[0] ?? null;
  const lastLeg = legs.length > 0 ? legs[legs.length - 1] : null;

  const origin =
    cleanText(context.originLabel) ||
    (firstLeg?.leg_type === "ACCESS_WALK" ? cleanText(firstLeg.from_label) : "") ||
    (firstLeg?.leg_type === "RIDE" ? cleanText(firstLeg.boarding_stop_name) : "") ||
    cleanText(journey?.boarding_stop_name) ||
    "Selected origin";

  const destination =
    cleanText(context.destinationLabel) ||
    (lastLeg?.leg_type === "EGRESS_WALK" ? cleanText(lastLeg.to_label) : "") ||
    (lastLeg?.leg_type === "RIDE" ? cleanText(lastLeg.alighting_stop_name) : "") ||
    cleanText(journey?.alighting_stop_name) ||
    "Selected destination";

  return { origin, destination };
}

function resolveSummaryDuration(journey) {
  const summary = journey?.summary;
  if (summary?.duration_available === false) {
    return "Timing unavailable";
  }
  if (cleanText(summary?.duration_label)) {
    return cleanText(summary.duration_label);
  }
  const formatted = formatTimelineMinutes(journey?.total_duration_min, { estimatedSuffix: true });
  return formatted ?? "Timing unavailable";
}

function resolveSummaryWalk(journey) {
  const summary = journey?.summary;
  const status = String(summary?.walk_status ?? journey?.walk_status ?? "").toUpperCase();
  if (status === "UNAVAILABLE") {
    return "Walking distance unavailable";
  }
  if (status === "SAME_STOP_NO_WALK" || status === "NO_WALK") {
    return "No street walk";
  }
  if (cleanText(summary?.walk_label)) {
    return cleanText(summary.walk_label);
  }
  const walkM = summary?.total_walk_m ?? journey?.total_walk_m;
  const walkMin = summary?.total_walk_min ?? journey?.total_walk_min;
  if (!isFiniteNumber(walkM) || Number(walkM) < 0) {
    return "Walking distance unavailable";
  }
  const distText = `${formatTimelineDistance(walkM)} walk`;
  const minText = formatTimelineMinutes(walkMin, { estimatedSuffix: false });
  return minText ? `${distText} (${minText})` : distText;
}

function resolveSummaryTransfers(journey) {
  const summary = journey?.summary;
  if (cleanText(summary?.transfer_label)) {
    return cleanText(summary.transfer_label);
  }
  const raw = summary?.transfer_count ?? journey?.transfer_count;
  if (!isFiniteNumber(raw) || Number(raw) < 0) {
    return "Transfers unavailable";
  }
  const n = Number(raw);
  return n === 0 ? "Direct" : (n === 1 ? "1 transfer" : `${n} transfers`);
}

function buildMarker(labelText, extraClass, doc) {
  return createEl(
    "span",
    { class: `timeline-marker ${extraClass}`.trim(), "aria-hidden": "true" },
    labelText,
    doc,
  );
}

function buildAccessWalkItem(leg, doc) {
  const toStop = safeStopName(leg.to_stop_name);
  const unavailable = String(leg.duration_status ?? "").toUpperCase() === "UNAVAILABLE";
  const title = unavailable
    ? `Walking route to ${toStop} unavailable`
    : `Walk to ${toStop}`;
  const meta = unavailable
    ? { text: "Walking distance and duration unavailable", complete: false }
    : formatTimelineWalkMeta(leg.distance_m, leg.duration_min, leg.duration_status);

  const bodyChildren = [
    createEl("p", { class: "timeline-title" }, title, doc),
    createEl("p", { class: meta.complete ? "timeline-meta" : "timeline-meta timeline-meta-muted" }, meta.text, doc),
  ];
  const fromLabel = cleanText(leg.from_label);
  if (fromLabel) {
    bodyChildren.push(createEl("p", { class: "timeline-note" }, `From ${fromLabel}`, doc));
  }
  if (unavailable) {
    bodyChildren.push(
      createEl("p", { class: "timeline-note" }, "No verified street path is available for this walk.", doc),
    );
  }

  return createEl(
    "li",
    { class: "timeline-item timeline-item-walk", "data-leg-type": "ACCESS_WALK" },
    [
      buildMarker("Walk", "timeline-marker-walk", doc),
      createEl("div", { class: "timeline-content" }, bodyChildren, doc),
    ],
    doc,
  );
}

function buildEgressWalkItem(leg, doc) {
  const toLabel = cleanText(leg.to_label) || "destination";
  const fromStop = safeStopName(leg.from_stop_name);
  const unavailable = String(leg.duration_status ?? "").toUpperCase() === "UNAVAILABLE";
  const title = unavailable
    ? `Walking route to ${toLabel} unavailable`
    : `Walk to ${toLabel}`;
  const meta = unavailable
    ? { text: "Walking distance and duration unavailable", complete: false }
    : formatTimelineWalkMeta(leg.distance_m, leg.duration_min, leg.duration_status);

  const bodyChildren = [
    createEl("p", { class: "timeline-title" }, title, doc),
    createEl("p", { class: meta.complete ? "timeline-meta" : "timeline-meta timeline-meta-muted" }, meta.text, doc),
    createEl("p", { class: "timeline-note" }, `From ${fromStop}`, doc),
  ];
  if (unavailable) {
    bodyChildren.push(
      createEl("p", { class: "timeline-note" }, "No verified street path is available for this walk.", doc),
    );
  }

  return createEl(
    "li",
    { class: "timeline-item timeline-item-walk", "data-leg-type": "EGRESS_WALK" },
    [
      buildMarker("Walk", "timeline-marker-walk", doc),
      createEl("div", { class: "timeline-content" }, bodyChildren, doc),
    ],
    doc,
  );
}

function buildRideItem(leg, index, doc) {
  const modeKey = cleanText(leg.mode_id).toUpperCase();
  const itemCls = MODE_ITEM_CLASSES[modeKey] ?? "timeline-item-ride";
  const routeTitle = resolveRideRouteTitle(leg);
  const routeName = cleanText(leg.route_name);
  const routeCode = cleanText(leg.route_code);
  const showRouteName = Boolean(
    routeName &&
    routeName.toLowerCase() !== routeCode.toLowerCase() &&
    !routeTitle.toLowerCase().includes(routeName.toLowerCase()),
  );

  const boarding = safeStopName(leg.boarding_stop_name);
  const alighting = safeStopName(leg.alighting_stop_name);
  const stopsCount = isFiniteNumber(leg.stops_count) && Number(leg.stops_count) >= 0 ? Number(leg.stops_count) : null;
  const stopsLabel = stopsCount === null
    ? null
    : (stopsCount === 1 ? "Ride 1 stop" : `Ride ${stopsCount} stops`);

  const durationComplete = leg.duration_complete !== false;
  const rideDurationText = durationComplete
    ? (formatTimelineMinutes(leg.duration_min, { estimatedSuffix: Boolean(leg.is_estimated || leg.duration_basis === "estimated" || leg.duration_basis === "mixed") }) ?? "Duration unavailable")
    : "Duration unavailable";

  const waitText = isFiniteNumber(leg.wait_min) && Number(leg.wait_min) >= 0
    ? `Est. wait ~${Math.round(Number(leg.wait_min))} min`
    : null;

  const headingRow = createEl("div", { class: "timeline-ride-head" }, [
    createEl("span", { class: "timeline-title" }, routeTitle, doc),
  ], doc);

  const bodyChildren = [headingRow];
  if (showRouteName) {
    bodyChildren.push(createEl("p", { class: "timeline-route-name" }, routeName, doc));
  }

  // Boarding & Alighting stops displayed prominently
  const stopsBlock = createEl("div", { class: "timeline-stops-pair" }, [
    createEl("p", { class: "timeline-stop-row" }, [
      createEl("span", { class: "timeline-stop-label" }, "Board", doc),
      createEl("strong", {}, boarding, doc),
    ], doc),
    createEl("p", { class: "timeline-stop-row" }, [
      createEl("span", { class: "timeline-stop-label" }, "Get off", doc),
      createEl("strong", {}, alighting, doc),
    ], doc),
  ], doc);
  bodyChildren.push(stopsBlock);

  // Meta chips (stops count, duration, wait, optional fare)
  const metaItems = [];
  if (stopsLabel) {
    metaItems.push(createEl("span", { class: "timeline-meta-item" }, stopsLabel, doc));
  }
  metaItems.push(createEl("span", { class: "timeline-meta-item" }, rideDurationText, doc));
  if (waitText) {
    metaItems.push(createEl("span", { class: "timeline-meta-item" }, waitText, doc));
  }
  const legFare = formatTimelineFare(leg.fare_status, leg.fare_inr, leg.fare_label);
  if (leg.fare_status && String(leg.fare_status).toUpperCase() !== "UNAVAILABLE") {
    metaItems.push(createEl("span", { class: legFare.chipClass }, legFare.text, doc));
  }
  bodyChildren.push(createEl("p", { class: "timeline-meta" }, metaItems, doc));

  const windowText = formatServiceWindow(leg.service_window);
  if (windowText) {
    bodyChildren.push(createEl("p", { class: "timeline-note" }, windowText, doc));
  }

  // Accessible expandable intermediate stops ONLY when backend supplied them
  const intermediates = Array.isArray(leg.intermediate_stops) ? leg.intermediate_stops : [];
  if (intermediates.length > 0) {
    const listId = `timeline-stops-leg-${index + 1}`;
    const countWord = intermediates.length === 1 ? "1 intermediate stop" : `${intermediates.length} intermediate stops`;
    const toggleBtn = createEl(
      "button",
      {
        type: "button",
        class: "timeline-stops-toggle",
        "aria-expanded": "false",
        "aria-controls": listId,
      },
      `Show ${countWord}`,
      doc,
    );
    const listEl = createEl(
      "ol",
      { id: listId, class: "timeline-intermediate-list", hidden: true },
      intermediates.map((st) =>
        createEl("li", {}, safeStopName(st?.stop_name), doc),
      ),
      doc,
    );
    toggleBtn.addEventListener("click", () => {
      const currentlyExpanded = toggleBtn.getAttribute("aria-expanded") === "true";
      const nextExpanded = !currentlyExpanded;
      toggleBtn.setAttribute("aria-expanded", String(nextExpanded));
      toggleBtn.textContent = nextExpanded ? `Hide ${countWord}` : `Show ${countWord}`;
      listEl.hidden = !nextExpanded;
    });
    bodyChildren.push(toggleBtn, listEl);
  } else if (stopsCount !== null && stopsCount > 1) {
    bodyChildren.push(
      createEl("p", { class: "timeline-note" }, "Intermediate stop list unavailable.", doc),
    );
  }

  const markerShort = modeKey === "METRO" ? "Metro" : (modeKey === "AMTS" || modeKey === "BRTS" ? modeKey : "Ride");
  const markerClass =
    modeKey === "AMTS"
      ? "timeline-marker-amts"
      : (modeKey === "BRTS" ? "timeline-marker-brts" : "timeline-marker-metro");

  return createEl(
    "li",
    { class: `timeline-item ${itemCls}`, "data-leg-type": "RIDE" },
    [
      buildMarker(markerShort, markerClass, doc),
      createEl("div", { class: "timeline-content" }, bodyChildren, doc),
    ],
    doc,
  );
}

function buildTransferItem(leg, doc) {
  const isWalk = Boolean(leg.is_walking_transfer) || String(leg.transfer_kind ?? "").toUpperCase() === "VERIFIED_WALK";
  const fromStop = safeStopName(leg.transfer_stop_name);
  const toStop = safeStopName(leg.to_stop_name, fromStop);
  const fromRoute = cleanText(leg.from_route_label);
  const toRoute = cleanText(leg.to_route_label);

  const title = isWalk && toStop !== fromStop
    ? `Transfer from ${fromStop} to ${toStop}`
    : `Transfer at ${fromStop}`;

  const bodyChildren = [
    createEl("p", { class: "timeline-title" }, title, doc),
  ];

  if (fromRoute && toRoute) {
    bodyChildren.push(
      createEl("p", { class: "timeline-transfer-routes" }, `Change from ${fromRoute} to ${toRoute}`, doc),
    );
  } else if (toRoute) {
    bodyChildren.push(
      createEl("p", { class: "timeline-transfer-routes" }, `Board ${toRoute}`, doc),
    );
  }

  const metaParts = [];
  if (isWalk) {
    const walkMeta = formatTimelineWalkMeta(leg.transfer_walk_m, leg.transfer_walk_min, "ESTIMATED");
    metaParts.push(`Verified walking transfer · ${walkMeta.text}`);
  } else {
    // Same-stop transfer: NEVER show a walking instruction.
    metaParts.push("Same-stop transfer · No street walk required");
  }
  if (isFiniteNumber(leg.wait_min) && Number(leg.wait_min) >= 0) {
    metaParts.push(`Estimated boarding wait ~${Math.round(Number(leg.wait_min))} min`);
  } else {
    metaParts.push("Wait time unavailable");
  }
  bodyChildren.push(createEl("p", { class: "timeline-meta" }, metaParts.join(" · "), doc));

  return createEl(
    "li",
    { class: "timeline-item timeline-item-transfer", "data-leg-type": "TRANSFER", "data-transfer-kind": isWalk ? "walking" : "same-stop" },
    [
      buildMarker("⇄", "timeline-marker-transfer", doc),
      createEl("div", { class: "timeline-content" }, bodyChildren, doc),
    ],
    doc,
  );
}

/**
 * Render an empty/unavailable/error state inside the journey detail container.
 */
export function renderJourneyUnavailableState(
  container,
  {
    title = "Journey details unavailable",
    message = "This journey selection is missing or expired. Please plan your journey again to view step-by-step details.",
    backLabel = "Back to journey planner",
    onBack,
  } = {},
  doc = globalThis.document,
) {
  if (!container) return;
  const backBtn = createEl(
    "button",
    { type: "button", class: "button button-small", "data-action": "back-to-recommendations" },
    backLabel,
    doc,
  );
  if (typeof onBack === "function") {
    backBtn.addEventListener("click", onBack);
  }
  container.replaceChildren(
    createEl("div", { class: "detail-unavailable", role: "alert" }, [
      createEl("h2", { id: "journey-detail-heading", tabindex: "-1" }, title, doc),
      createEl("p", {}, message, doc),
      backBtn,
    ], doc),
  );
}

/**
 * Render the complete journey detail summary and vertical timeline from backend legs[].
 */
export function renderJourneyTimeline(container, journey, doc = globalThis.document, options = {}) {
  if (!container) return false;
  const { onBack, onSaveHistory, onSaveFavourite, originLabel, destinationLabel } = options;

  if (!journey || typeof journey !== "object") {
    renderJourneyUnavailableState(container, { onBack }, doc);
    return false;
  }

  const legs = Array.isArray(journey.legs) ? journey.legs.filter((l) => l && typeof l === "object") : [];
  if (legs.length === 0) {
    renderJourneyUnavailableState(
      container,
      {
        title: "Journey steps unavailable",
        message: "This journey did not include detailed step information. Please return and plan your journey again.",
        backLabel: "Back to recommendations",
        onBack,
      },
      doc,
    );
    return false;
  }

  try {
    const { origin, destination } = resolveOriginDestinationLabels(journey, { originLabel, destinationLabel });
    const summaryDuration = resolveSummaryDuration(journey);
    const summaryWalk = resolveSummaryWalk(journey);
    const summaryTransfers = resolveSummaryTransfers(journey);
    const fareInfo = formatTimelineFare(
      journey.summary?.fare_status ?? journey.fare_status,
      journey.summary?.total_fare_inr ?? journey.total_fare_inr,
      journey.summary?.fare_label,
    );

    const backBtn = createEl(
      "button",
      { type: "button", class: "button button-secondary button-small detail-back-btn", "data-action": "back-to-recommendations" },
      "← Back to recommendations",
      doc,
    );
    if (typeof onBack === "function") {
      backBtn.addEventListener("click", onBack);
    }

    const modeBadgesWrap = createEl("div", { class: "detail-modes" }, [], doc);
    const seenModes = new Set();
    for (const leg of legs) {
      if (leg.leg_type !== "RIDE") continue;
      const modeKey = cleanText(leg.mode_id).toUpperCase();
      if (!modeKey || seenModes.has(modeKey)) continue;
      seenModes.add(modeKey);
      modeBadgesWrap.appendChild(
        createEl("span", { class: MODE_BADGE_CLASSES[modeKey] ?? "mode-badge" }, resolveModeLabel(leg.mode_id, leg.mode_label), doc),
      );
    }

    const summaryCard = createEl("div", { class: "detail-summary" }, [
      createEl("div", { class: "detail-summary-top" }, [
        createEl("div", {}, [
          createEl("p", { class: "eyebrow detail-eyebrow" }, "Journey details", doc),
          createEl("h2", { id: "journey-detail-heading", class: "detail-heading", tabindex: "-1" }, `${origin} → ${destination}`, doc),
        ], doc),
        modeBadgesWrap,
      ], doc),
      createEl("dl", { class: "detail-stats" }, [
        createEl("div", { class: "detail-stat" }, [
          createEl("dt", {}, "Estimated duration", doc),
          createEl("dd", {}, summaryDuration, doc),
        ], doc),
        createEl("div", { class: "detail-stat" }, [
          createEl("dt", {}, "Walking", doc),
          createEl("dd", {}, summaryWalk, doc),
        ], doc),
        createEl("div", { class: "detail-stat" }, [
          createEl("dt", {}, "Transfers", doc),
          createEl("dd", {}, summaryTransfers, doc),
        ], doc),
        createEl("div", { class: "detail-stat" }, [
          createEl("dt", {}, "Fare", doc),
          createEl("dd", {}, [createEl("span", { class: fareInfo.chipClass }, fareInfo.text, doc)], doc),
        ], doc),
      ], doc),
      journey.summary?.schedule_note
        ? createEl("p", { class: "detail-schedule-note" }, cleanText(journey.summary.schedule_note), doc)
        : createEl("p", { class: "detail-schedule-note" }, "Live arrival times are unavailable.", doc),
    ], doc);

    const timelineList = createEl("ol", { class: "timeline", "aria-label": "Step-by-step journey timeline" }, [], doc);

    // Start anchor
    timelineList.appendChild(
      createEl("li", { class: "timeline-item timeline-item-endpoint", "data-endpoint": "origin" }, [
        buildMarker("Start", "timeline-marker-origin", doc),
        createEl("div", { class: "timeline-content" }, [
          createEl("p", { class: "timeline-title" }, origin, doc),
          createEl("p", { class: "timeline-note" }, "Starting location", doc),
        ], doc),
      ], doc),
    );

    legs.forEach((leg, idx) => {
      const legType = String(leg.leg_type ?? "").toUpperCase();
      if (legType === "ACCESS_WALK") {
        timelineList.appendChild(buildAccessWalkItem(leg, doc));
      } else if (legType === "RIDE") {
        timelineList.appendChild(buildRideItem(leg, idx, doc));
      } else if (legType === "TRANSFER") {
        timelineList.appendChild(buildTransferItem(leg, doc));
      } else if (legType === "EGRESS_WALK") {
        timelineList.appendChild(buildEgressWalkItem(leg, doc));
      }
    });

    // End anchor
    timelineList.appendChild(
      createEl("li", { class: "timeline-item timeline-item-endpoint timeline-item-end", "data-endpoint": "destination" }, [
        buildMarker("End", "timeline-marker-dest", doc),
        createEl("div", { class: "timeline-content" }, [
          createEl("p", { class: "timeline-title" }, destination, doc),
          createEl("p", { class: "timeline-note" }, "Destination", doc),
        ], doc),
      ], doc),
    );

    const footerActions = createEl("div", { class: "detail-actions" }, [
      createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "back-to-recommendations-bottom" }, "← Back to recommendations", doc),
      typeof onSaveHistory === "function"
        ? createEl("button", { type: "button", class: "button button-small", "data-action": "save-history" }, "Save journey", doc)
        : null,
      typeof onSaveFavourite === "function"
        ? createEl("button", { type: "button", class: "button button-secondary button-small", "data-action": "save-favourite" }, "Add to favourites", doc)
        : null,
    ], doc);
    footerActions.querySelector('[data-action="back-to-recommendations-bottom"]')?.addEventListener("click", () => onBack?.());
    footerActions.querySelector('[data-action="save-history"]')?.addEventListener("click", () => onSaveHistory?.(journey));
    footerActions.querySelector('[data-action="save-favourite"]')?.addEventListener("click", () => onSaveFavourite?.(journey));

    const disclaimer = createEl(
      "p",
      { class: "disclaimer" },
      "Durations use recorded schedules and walking at 4.5 km/h. Live arrival times are unavailable. Unavailable fares are never treated as free, and same-stop transfers do not imply street walking.",
      doc,
    );

    container.replaceChildren(backBtn, summaryCard, timelineList, footerActions, disclaimer);
    return true;
  } catch {
    renderJourneyUnavailableState(
      container,
      {
        title: "Could not display journey details",
        message: "An unexpected problem occurred while displaying this journey. Please return and plan your journey again.",
        backLabel: "Back to recommendations",
        onBack,
      },
      doc,
    );
    return false;
  }
}
