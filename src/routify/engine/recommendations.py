"""Intelligent max-4 journey recommendation selector (reuses Phase 6 JourneyScorer).

Categories (maximum 4 genuinely useful, distinct recommendations):
1. ``BEST_OVERALL`` — highest composite score from Phase 6 ``JourneyScorer``.
2. ``FASTEST`` — strictly lowest *complete* total duration (omitted if no candidate
   has complete timing across transit, waits, and required access/egress walks).
3. ``CHEAPEST`` — strictly lowest *VERIFIED* INR fare (omitted if no candidate has
   a strictly ``VERIFIED`` fare; provisional and unavailable fares are never compared
   as verified and unavailable fares are never treated as INR 0).
4. ``FEWEST_TRANSFERS`` — lowest transfer count (ties broken by complete duration,
   composite score, and deterministic identity).

Deduplication & distinctness:
- Equivalent journeys (same route identity and boarding/alighting stops) are collapsed
  before selection.
- When one journey strictly wins multiple categories, it is returned once with its
  primary category and ``also_qualifies_for`` badges — never duplicated.
- When candidates tie for a category, an unselected distinct journey is preferred.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
import math
from typing import Any

MAX_RECOMMENDATIONS = 4


@dataclass(frozen=True)
class SelectedRecommendation:
    """One curated recommendation referencing an already-scored alternative dict."""

    category: str
    category_label: str
    reason: str
    also_qualifies_for: tuple[str, ...]
    alternative: dict[str, Any]


@dataclass(frozen=True)
class RecommendationSelection:
    """Curated max-4 recommendations plus transparent omission explanations."""

    recommendations: tuple[dict[str, Any], ...]
    omitted_categories: tuple[dict[str, str], ...]


_CATEGORY_LABELS = {
    "BEST_OVERALL": "Best overall",
    "FASTEST": "Fastest",
    "CHEAPEST": "Cheapest",
    "FEWEST_TRANSFERS": "Fewest transfers",
}


def _dedupe_key(alt: dict[str, Any]) -> tuple[Any, ...]:
    # Collapse superficial adjacent-stop boarding/alighting variations of the same route sequence.
    route_ids = tuple(alt.get("route_ids") or ())
    modes = tuple(alt.get("modes") or ())
    transfer_stops = tuple(alt.get("transfer_stops") or ())
    return (route_ids, modes, transfer_stops)


def _complete_duration(alt: dict[str, Any]) -> float | None:
    dur = alt["_exact_total_duration_min"] if "_exact_total_duration_min" in alt else alt.get("total_duration_min")
    if dur is None or isinstance(dur, bool):
        return None
    try:
        val = float(dur)
    except (TypeError, ValueError):
        return None
    return val if math.isfinite(val) and val >= 0.0 else None


def _verified_fare(alt: dict[str, Any]) -> Decimal | None:
    if str(alt.get("fare_status") or "").upper() != "VERIFIED":
        return None
    raw = alt.get("total_fare_inr")
    if raw is None or raw == "":
        return None
    try:
        val = Decimal(str(raw))
    except Exception:
        return None
    return val if val.is_finite() and val >= Decimal("0") else None


def _score(alt: dict[str, Any]) -> float:
    raw = alt.get("composite_score")
    if raw is None or isinstance(raw, bool):
        return 0.0
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return val if math.isfinite(val) else 0.0


def _transfers(alt: dict[str, Any]) -> int | None:
    raw = alt.get("transfer_count")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return None
    return val if val >= 0 else None


def _duration_sort_key(alt: dict[str, Any]) -> tuple[int, float]:
    dur = _complete_duration(alt)
    return (0, dur) if dur is not None else (1, 0.0)


def select_recommendations(
    scored_alternatives: Sequence[dict[str, Any]],
    *,
    max_results: int = MAX_RECOMMENDATIONS,
) -> RecommendationSelection:
    """Select up to 4 distinct, truthfully categorized recommendations."""
    if not scored_alternatives:
        return RecommendationSelection(
            recommendations=(),
            omitted_categories=(
                {"category": "BEST_OVERALL", "reason": "No valid journey candidates were found."},
                {"category": "FASTEST", "reason": "No valid journey candidates were found."},
                {"category": "CHEAPEST", "reason": "No valid journey candidates were found."},
                {"category": "FEWEST_TRANSFERS", "reason": "No valid journey candidates were found."},
            ),
        )

    # 1. Deduplicate equivalent journey identities, keeping the highest composite score.
    best_by_key: dict[tuple[Any, ...], dict[str, Any]] = {}
    for alt in scored_alternatives:
        key = _dedupe_key(alt)
        existing = best_by_key.get(key)
        if existing is None or _score(alt) > _score(existing):
            best_by_key[key] = alt
    candidates = list(best_by_key.values())
    candidates.sort(
        key=lambda a: (
            -_score(a),
            _duration_sort_key(a),
            _transfers(a) if _transfers(a) is not None else 99,
            tuple(a.get("route_ids") or ()),
        )
    )

    # Track winner indices & associated categories.
    chosen_order: list[int] = []
    chosen_primary: dict[int, tuple[str, str]] = {}
    chosen_extra: dict[int, list[str]] = {}
    omitted: list[dict[str, str]] = []

    def _assign(category: str, winner_idx: int, reason: str) -> None:
        if winner_idx not in chosen_primary:
            chosen_primary[winner_idx] = (category, reason)
            chosen_extra[winner_idx] = []
            chosen_order.append(winner_idx)
        else:
            chosen_extra[winner_idx].append(category)

    # --- 1. BEST_OVERALL ---
    best_idx = 0
    best_alt = candidates[best_idx]
    best_dur = _complete_duration(best_alt)
    best_xfers = _transfers(best_alt)
    best_score = _score(best_alt)
    best_reason = (
        f"Highest Phase 6 composite score ({best_score:.1f}/100)"
        + (f", {best_dur:.1f} min total" if best_dur is not None else ", timing incomplete")
        + (f", {best_xfers} transfer(s)" if best_xfers is not None else "")
        + "."
    )
    _assign("BEST_OVERALL", best_idx, best_reason)

    # --- 2. FASTEST (strictly complete timing only) ---
    timed_indices = [i for i, a in enumerate(candidates) if _complete_duration(a) is not None]
    if not timed_indices:
        omitted.append(
            {
                "category": "FASTEST",
                "reason": "No candidate has complete duration data (transit, waiting, and required walking).",
            }
        )
    else:
        min_dur = min(_complete_duration(candidates[i]) for i in timed_indices if _complete_duration(candidates[i]) is not None)
        # Only journeys equal to the true unrounded minimum duration qualify as FASTEST.
        tied_fast = [i for i in timed_indices if _complete_duration(candidates[i]) == min_dur]
        tied_fast.sort(key=lambda i: (i in chosen_primary, -_score(candidates[i]), i))
        fast_idx = tied_fast[0]
        fast_dur = _complete_duration(candidates[fast_idx]) or 0.0
        _assign(
            "FASTEST",
            fast_idx,
            f"Lowest complete estimated duration ({fast_dur:.1f} min including available boarding wait and walking).",
        )

    # --- 3. CHEAPEST (strictly VERIFIED fares only; never provisional or unavailable) ---
    verified_indices = [i for i, a in enumerate(candidates) if _verified_fare(a) is not None]
    if not verified_indices:
        omitted.append(
            {
                "category": "CHEAPEST",
                "reason": (
                    "No candidate has a strictly VERIFIED fare. Provisional and unavailable "
                    "fares are excluded from cheapest-fare ranking."
                ),
            }
        )
    else:
        min_fare = min(_verified_fare(candidates[i]) for i in verified_indices if _verified_fare(candidates[i]) is not None)
        tied_cheap = [i for i in verified_indices if _verified_fare(candidates[i]) == min_fare]
        tied_cheap.sort(key=lambda i: (i in chosen_primary, _duration_sort_key(candidates[i]), -_score(candidates[i]), i))
        cheap_idx = tied_cheap[0]
        _assign(
            "CHEAPEST",
            cheap_idx,
            f"Lowest strictly VERIFIED fare (₹{min_fare:.2f}).",
        )

    # --- 4. FEWEST_TRANSFERS ---
    xfer_indices = [i for i, a in enumerate(candidates) if _transfers(a) is not None]
    if not xfer_indices:
        omitted.append({"category": "FEWEST_TRANSFERS", "reason": "Transfer counts are unavailable."})
    else:
        min_xfers = min(_transfers(candidates[i]) for i in xfer_indices if _transfers(candidates[i]) is not None)
        tied_xfers = [i for i in xfer_indices if _transfers(candidates[i]) == min_xfers]
        tied_xfers.sort(key=lambda i: (i in chosen_primary, _duration_sort_key(candidates[i]), -_score(candidates[i]), i))
        xfer_idx = tied_xfers[0]
        xf_label = "direct (0 transfers)" if min_xfers == 0 else f"{min_xfers} transfer(s)"
        _assign(
            "FEWEST_TRANSFERS",
            xfer_idx,
            f"Fewest transit route changes: {xf_label}.",
        )

    final_items: list[dict[str, Any]] = []
    for idx in chosen_order[:max_results]:
        category, reason = chosen_primary[idx]
        enriched = dict(candidates[idx])
        enriched.pop("_exact_total_duration_min", None)
        enriched["recommendation_category"] = category
        enriched["recommendation_label"] = _CATEGORY_LABELS[category]
        enriched["recommendation_reason"] = reason
        enriched["also_qualifies_for"] = list(chosen_extra[idx])
        enriched["also_qualifies_labels"] = [_CATEGORY_LABELS[c] for c in chosen_extra[idx]]
        enriched["recommendation"] = _CATEGORY_LABELS[category]
        final_items.append(enriched)

    return RecommendationSelection(
        recommendations=tuple(final_items),
        omitted_categories=tuple(omitted),
    )


__all__ = [
    "MAX_RECOMMENDATIONS",
    "SelectedRecommendation",
    "RecommendationSelection",
    "select_recommendations",
]
