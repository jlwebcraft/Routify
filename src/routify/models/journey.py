"""Journey aggregate and segment domain models for Routify (pure domain, zero DB imports).

Mirrors PostgreSQL ``Journeys`` and ``JourneySegments`` in ``database/01_schema.sql``:
- ``JourneySegment`` (ABC) — shared validated segment fields and polymorphic interface.
- ``WalkSegment`` — ``segment_type == "WALK"``, forbids non-null ``route_id``.
- ``TransitSegment`` — ``segment_type == "TRANSIT"``, requires non-empty ``route_id``.
- ``Journey`` — aggregate root owning an immutable, ordered, continuous tuple of segments.

Integrity guarantees:
- Exact ``Decimal`` validation matching PostgreSQL ``NUMERIC`` precision and scale
  (binary ``float``, ``bool``, ``NaN``, ``Infinity``, negatives, and overflows rejected).
- ``total_fare_inr=None`` and segment ``fare_inr=None`` remain distinct from ``Decimal("0.00")``.
- ``Journey`` never silently recalculates or overwrites caller-supplied journey totals.
- ``created_at`` strictly requires a timezone-aware ``datetime`` (maps to ``TIMESTAMPTZ``).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from routify.exceptions import ValidationError
from routify.models._validation import (
    validate_aware_datetime,
    validate_choice,
    validate_decimal,
    validate_non_empty_str,
    validate_positive_int,
)
from routify.models.transport import PERIOD_TYPES

SEGMENT_TYPES: tuple[str, ...] = ("WALK", "TRANSIT")
DURATION_BASES: tuple[str, ...] = ("scheduled", "headway_estimated", "walk_estimated")
DEFAULT_STABILITY_BASIS = "heuristic_estimated_headway"

_ZERO = Decimal("0")
_NUMERIC_7_2_MAX = Decimal("99999.99")    # PostgreSQL NUMERIC(7, 2)
_NUMERIC_8_2_MAX = Decimal("999999.99")   # PostgreSQL NUMERIC(8, 2)
_SCORE_MIN = Decimal("0.00")              # PostgreSQL NUMERIC(5, 2) CHECK 0..100
_SCORE_MAX = Decimal("100.00")


def _validate_non_negative_int(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be a non-negative integer.")
    if value < 0:
        raise ValidationError(f"{field_name} must be >= 0.")
    return value


@dataclass(frozen=True, kw_only=True)
class JourneySegment(ABC):
    """Abstract base class representing one leg of a multimodal ``Journey``."""

    segment_order: int
    from_stop_id: str
    to_stop_id: str
    duration_min: Decimal
    distance_m: Decimal
    wait_min: Decimal
    duration_basis: str
    fare_inr: Decimal | None = None
    route_id: str | None = None
    segment_id: int | None = None
    journey_id: int | None = None

    def __post_init__(self) -> None:
        seg_id = validate_positive_int(self.segment_id, "segment_id", allow_none=True)
        j_id = validate_positive_int(self.journey_id, "journey_id", allow_none=True)
        order = validate_positive_int(self.segment_order, "segment_order", allow_none=False)
        from_stop = validate_non_empty_str(self.from_stop_id, "from_stop_id", min_length=1, max_length=40)
        to_stop = validate_non_empty_str(self.to_stop_id, "to_stop_id", min_length=1, max_length=40)
        duration = validate_decimal(
            self.duration_min,
            "duration_min",
            allow_none=False,
            minimum=_ZERO,
            maximum=_NUMERIC_7_2_MAX,
            max_scale=2,
        )
        distance = validate_decimal(
            self.distance_m,
            "distance_m",
            allow_none=False,
            minimum=_ZERO,
            maximum=_NUMERIC_8_2_MAX,
            max_scale=2,
        )
        wait = validate_decimal(
            self.wait_min,
            "wait_min",
            allow_none=False,
            minimum=_ZERO,
            maximum=_NUMERIC_7_2_MAX,
            max_scale=2,
        )
        fare = validate_decimal(
            self.fare_inr,
            "fare_inr",
            allow_none=True,
            minimum=_ZERO,
            maximum=_NUMERIC_8_2_MAX,
            max_scale=2,
        )
        basis = validate_choice(self.duration_basis, "duration_basis", DURATION_BASES)

        object.__setattr__(self, "segment_id", seg_id)
        object.__setattr__(self, "journey_id", j_id)
        object.__setattr__(self, "segment_order", order)
        object.__setattr__(self, "from_stop_id", from_stop)
        object.__setattr__(self, "to_stop_id", to_stop)
        object.__setattr__(self, "duration_min", duration)
        object.__setattr__(self, "distance_m", distance)
        object.__setattr__(self, "wait_min", wait)
        object.__setattr__(self, "fare_inr", fare)
        object.__setattr__(self, "duration_basis", basis)

    @property
    @abstractmethod
    def segment_type(self) -> str:
        """Return SQL ``segment_type`` discriminator (``'WALK'`` or ``'TRANSIT'``)."""

    def is_transit(self) -> bool:
        return self.segment_type == "TRANSIT"

    def to_procedure_payload(self) -> dict[str, object]:
        """Serialize segment fields to match ``sp_record_journey_with_segments`` JSONB contract."""
        return {
            "segment_order": self.segment_order,
            "segment_type": self.segment_type,
            "route_id": self.route_id,
            "from_stop_id": self.from_stop_id,
            "to_stop_id": self.to_stop_id,
            "duration_min": str(self.duration_min),
            "distance_m": str(self.distance_m),
            "wait_min": str(self.wait_min),
            "fare_inr": None if self.fare_inr is None else str(self.fare_inr),
            "duration_basis": self.duration_basis,
        }


@dataclass(frozen=True, kw_only=True)
class WalkSegment(JourneySegment):
    """Walking segment specialization (``segment_type == 'WALK'``, ``route_id IS NULL``)."""

    duration_basis: str = "walk_estimated"
    route_id: str | None = None

    def __post_init__(self) -> None:
        if self.route_id is not None:
            raise ValidationError("WalkSegment cannot have a non-null route_id.")
        super().__post_init__()

    @property
    def segment_type(self) -> str:
        return "WALK"


@dataclass(frozen=True, kw_only=True)
class TransitSegment(JourneySegment):
    """Public transport segment specialization (``segment_type == 'TRANSIT'``, requires ``route_id``)."""

    route_id: str  # Required non-empty route ID for transit segments

    def __post_init__(self) -> None:
        rid = validate_non_empty_str(self.route_id, "route_id", min_length=1, max_length=48)
        super().__post_init__()
        object.__setattr__(self, "route_id", rid)

    @property
    def segment_type(self) -> str:
        return "TRANSIT"


@dataclass(frozen=True, kw_only=True)
class Journey:
    """Aggregate root mapped to PostgreSQL ``Journeys`` with ordered ``JourneySegment`` tuple.

    Validates continuity, ordering, uniqueness, and SQL numeric precision without
    silently recalculating or overwriting caller-supplied totals or missing fares.
    """

    origin_stop_id: str
    destination_stop_id: str
    period_type: str
    total_duration_min: Decimal
    total_walk_m: Decimal
    total_wait_min: Decimal
    transfer_count: int
    composite_score: Decimal
    heuristic_stability_indicator: Decimal
    segments: tuple[JourneySegment, ...]
    total_fare_inr: Decimal | None = None
    stability_basis: str = DEFAULT_STABILITY_BASIS
    user_id: int | None = None
    journey_id: int | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        j_id = validate_positive_int(self.journey_id, "journey_id", allow_none=True)
        u_id = validate_positive_int(self.user_id, "user_id", allow_none=True)
        orig = validate_non_empty_str(self.origin_stop_id, "origin_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(self.destination_stop_id, "destination_stop_id", min_length=1, max_length=40)
        ptype = validate_choice(self.period_type, "period_type", PERIOD_TYPES)

        tot_dur = validate_decimal(
            self.total_duration_min,
            "total_duration_min",
            allow_none=False,
            minimum=_ZERO,
            maximum=_NUMERIC_7_2_MAX,
            max_scale=2,
        )
        tot_walk = validate_decimal(
            self.total_walk_m,
            "total_walk_m",
            allow_none=False,
            minimum=_ZERO,
            maximum=_NUMERIC_8_2_MAX,
            max_scale=2,
        )
        tot_wait = validate_decimal(
            self.total_wait_min,
            "total_wait_min",
            allow_none=False,
            minimum=_ZERO,
            maximum=_NUMERIC_7_2_MAX,
            max_scale=2,
        )
        transfers = _validate_non_negative_int(self.transfer_count, "transfer_count")
        tot_fare = validate_decimal(
            self.total_fare_inr,
            "total_fare_inr",
            allow_none=True,
            minimum=_ZERO,
            maximum=_NUMERIC_8_2_MAX,
            max_scale=2,
        )
        comp_score = validate_decimal(
            self.composite_score,
            "composite_score",
            allow_none=False,
            minimum=_SCORE_MIN,
            maximum=_SCORE_MAX,
            max_scale=2,
        )
        stab_ind = validate_decimal(
            self.heuristic_stability_indicator,
            "heuristic_stability_indicator",
            allow_none=False,
            minimum=_SCORE_MIN,
            maximum=_SCORE_MAX,
            max_scale=2,
        )
        stab_basis = validate_non_empty_str(self.stability_basis, "stability_basis", min_length=1, max_length=48)
        created = validate_aware_datetime(self.created_at, "created_at")

        # Defensive immutable copy rejecting raw strings/bytes and non-iterables
        if isinstance(self.segments, (str, bytes)) or not isinstance(self.segments, Iterable):
            raise ValidationError("segments must be an ordered collection of JourneySegment instances.")
        seg_tuple = tuple(self.segments)
        if not seg_tuple:
            raise ValidationError("Journey must contain at least one JourneySegment.")

        seen_orders: set[int] = set()
        prev_order: int | None = None
        for idx, seg in enumerate(seg_tuple):
            if not isinstance(seg, JourneySegment):
                raise ValidationError("All journey segments must be JourneySegment instances.")
            if seg.segment_order in seen_orders:
                raise ValidationError(f"Duplicate segment_order {seg.segment_order} in Journey.")
            if prev_order is not None and seg.segment_order <= prev_order:
                raise ValidationError("Journey segments must be supplied in strictly increasing segment_order.")
            seen_orders.add(seg.segment_order)
            prev_order = seg.segment_order
            if idx > 0:
                prev_seg = seg_tuple[idx - 1]
                if prev_seg.to_stop_id != seg.from_stop_id:
                    raise ValidationError(
                        f"Discontinuous segments: segment {prev_seg.segment_order} ends at "
                        f"{prev_seg.to_stop_id!r}, but segment {seg.segment_order} starts at {seg.from_stop_id!r}."
                    )

        if seg_tuple[0].from_stop_id != orig:
            raise ValidationError(
                f"First segment must start at origin_stop_id {orig!r} (got {seg_tuple[0].from_stop_id!r})."
            )
        if seg_tuple[-1].to_stop_id != dest:
            raise ValidationError(
                f"Final segment must end at destination_stop_id {dest!r} (got {seg_tuple[-1].to_stop_id!r})."
            )

        object.__setattr__(self, "journey_id", j_id)
        object.__setattr__(self, "user_id", u_id)
        object.__setattr__(self, "origin_stop_id", orig)
        object.__setattr__(self, "destination_stop_id", dest)
        object.__setattr__(self, "period_type", ptype)
        object.__setattr__(self, "total_duration_min", tot_dur)
        object.__setattr__(self, "total_walk_m", tot_walk)
        object.__setattr__(self, "total_wait_min", tot_wait)
        object.__setattr__(self, "transfer_count", transfers)
        object.__setattr__(self, "total_fare_inr", tot_fare)
        object.__setattr__(self, "composite_score", comp_score)
        object.__setattr__(self, "heuristic_stability_indicator", stab_ind)
        object.__setattr__(self, "stability_basis", stab_basis)
        object.__setattr__(self, "segments", seg_tuple)
        object.__setattr__(self, "created_at", created)

    def has_known_fare(self) -> bool:
        """Return ``True`` when ``total_fare_inr`` is known (including genuine INR 0.00)."""
        return self.total_fare_inr is not None

    def to_procedure_segments_payload(self) -> list[dict[str, object]]:
        """Serialize ordered segments for ``sp_record_journey_with_segments``."""
        return [seg.to_procedure_payload() for seg in self.segments]


__all__ = [
    "SEGMENT_TYPES",
    "DURATION_BASES",
    "DEFAULT_STABILITY_BASIS",
    "JourneySegment",
    "WalkSegment",
    "TransitSegment",
    "Journey",
]
