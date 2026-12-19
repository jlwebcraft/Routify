"""Transport domain entities for Routify (pure domain, zero database imports).

Each dataclass maps directly to its corresponding PostgreSQL table in
``database/01_schema.sql`` with exact SQL column names and constraints:
- ``SourceRecord`` -> ``SourceRecords``
- ``TransportOperator`` -> ``TransportOperators``
- ``TransportMode`` -> ``TransportModes``
- ``TransportStop`` -> ``TransportStops``
- ``TransportRoute`` -> ``TransportRoutes``
- ``Timetable`` -> ``Timetables``

Schema fidelity notes:
- ``SourceRecords`` has no ``measurement_type`` or ``licence`` column.
- ``TransportStops`` permits paired ``NULL`` coordinates (never replaced with ``0``).
- ``TransportRoutes`` captures corridors, operational sections, and effective-date
  revisions via ``corridor_name``, ``operational_section``, ``effective_from``,
  and ``effective_to``; direction lives on ``RouteStops``, not ``TransportRoutes``.
- ``Timetables`` preserves extended GTFS service-day times (e.g., ``25:30:00``)
  verbatim without wrapping past 24 hours.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from routify.exceptions import ValidationError
from routify.models._validation import (
    parse_gtfs_time_seconds,
    validate_bool,
    validate_choice,
    validate_date,
    validate_decimal,
    validate_gtfs_time,
    validate_non_empty_str,
    validate_optional_str,
)

SOURCE_ID_RE = re.compile(r"^DS-[0-9]{2}$")
CHECKSUM_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
OPERATOR_ID_RE = re.compile(r"^OP_[A-Z0-9_]+$")
HTTP_URL_RE = re.compile(r"^https?://", re.IGNORECASE)

DATA_ORIGINS: tuple[str, ...] = (
    "official",
    "gtfs_community",
    "openstreetmap",
    "manual_verified",
    "synthetic",
)
VERIFICATION_STATUSES: tuple[str, ...] = (
    "VERIFIED",
    "PARTIALLY_VERIFIED",
    "UNAVAILABLE",
    "NOT_YET_VERIFIED",
    "REQUIRES_REVIEW",
)
MODE_IDS: tuple[str, ...] = ("AMTS", "BRTS", "METRO")
DAY_TYPES: tuple[str, ...] = ("WEEKDAY", "WEEKEND", "HOLIDAY", "DAILY")
PERIOD_TYPES: tuple[str, ...] = ("PEAK", "OFF_PEAK", "ALL_DAY")

LAT_MIN = Decimal("22.800000")
LAT_MAX = Decimal("23.360000")
LON_MIN = Decimal("72.240000")
LON_MAX = Decimal("72.880000")

FALLBACK_SPEED_MIN = Decimal("5.00")
FALLBACK_SPEED_MAX = Decimal("80.00")
HEADWAY_MIN = Decimal("1.00")
HEADWAY_MAX = Decimal("360.00")


@dataclass(frozen=True)
class SourceRecord:
    """Immutable provenance record mapped to PostgreSQL ``SourceRecords``."""

    source_record_id: str
    source_id: str
    source_name: str
    retrieved_at: date
    data_origin: str
    verification_status: str
    source_url: str | None = None
    effective_date: date | None = None
    checksum_sha256: str | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)
        sid = validate_non_empty_str(self.source_id, "source_id", min_length=5, max_length=16)
        if not SOURCE_ID_RE.fullmatch(sid):
            raise ValidationError("source_id must match pattern ^DS-[0-9]{2}$.")
        sname = validate_non_empty_str(self.source_name, "source_name", min_length=1, max_length=160)
        surl = validate_optional_str(self.source_url, "source_url", max_length=512)
        retrieved = validate_date(self.retrieved_at, "retrieved_at", allow_none=False)
        effective = validate_date(self.effective_date, "effective_date", allow_none=True)
        checksum = validate_optional_str(self.checksum_sha256, "checksum_sha256", max_length=64)
        if checksum is not None and not CHECKSUM_SHA256_RE.fullmatch(checksum):
            raise ValidationError("checksum_sha256 must be exactly 64 lowercase hexadecimal characters.")
        origin = validate_choice(self.data_origin, "data_origin", DATA_ORIGINS)
        status = validate_choice(self.verification_status, "verification_status", VERIFICATION_STATUSES)
        notes = validate_optional_str(self.notes, "notes")

        object.__setattr__(self, "source_record_id", srid)
        object.__setattr__(self, "source_id", sid)
        object.__setattr__(self, "source_name", sname)
        object.__setattr__(self, "source_url", surl)
        object.__setattr__(self, "retrieved_at", retrieved)
        object.__setattr__(self, "effective_date", effective)
        object.__setattr__(self, "checksum_sha256", checksum)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "verification_status", status)
        object.__setattr__(self, "notes", notes)

    def is_verified(self) -> bool:
        """Return ``True`` only when source status is strictly ``VERIFIED``."""
        return self.verification_status == "VERIFIED"

    def is_official(self) -> bool:
        """Return ``True`` only when ``data_origin`` is strictly ``official``."""
        return self.data_origin == "official"


@dataclass(frozen=True)
class TransportOperator:
    """Immutable operator entity mapped to PostgreSQL ``TransportOperators``.

    Validates SQL pattern ``^OP_[A-Z0-9_]+$`` without hardcoding a closed list
    of currently known operators.
    """

    operator_id: str
    operator_name: str
    short_name: str
    website_url: str | None = None

    def __post_init__(self) -> None:
        oid = validate_non_empty_str(self.operator_id, "operator_id", min_length=4, max_length=16)
        if not OPERATOR_ID_RE.fullmatch(oid):
            raise ValidationError("operator_id must match pattern ^OP_[A-Z0-9_]+$.")
        oname = validate_non_empty_str(self.operator_name, "operator_name", min_length=1, max_length=120)
        sname = validate_non_empty_str(self.short_name, "short_name", min_length=1, max_length=32)
        url = validate_optional_str(self.website_url, "website_url", max_length=255)
        if url is not None and not HTTP_URL_RE.match(url):
            raise ValidationError("website_url must start with http:// or https://.")

        object.__setattr__(self, "operator_id", oid)
        object.__setattr__(self, "operator_name", oname)
        object.__setattr__(self, "short_name", sname)
        object.__setattr__(self, "website_url", url)


@dataclass(frozen=True)
class TransportMode:
    """Immutable transport mode entity mapped to PostgreSQL ``TransportModes``."""

    mode_id: str
    mode_name: str
    fallback_speed_kmph: Decimal

    def __post_init__(self) -> None:
        mid = validate_choice(self.mode_id, "mode_id", MODE_IDS)
        mname = validate_non_empty_str(self.mode_name, "mode_name", min_length=1, max_length=64)
        speed = validate_decimal(
            self.fallback_speed_kmph,
            "fallback_speed_kmph",
            allow_none=False,
            minimum=FALLBACK_SPEED_MIN,
            maximum=FALLBACK_SPEED_MAX,
            max_scale=2,
        )

        object.__setattr__(self, "mode_id", mid)
        object.__setattr__(self, "mode_name", mname)
        object.__setattr__(self, "fallback_speed_kmph", speed)


@dataclass(frozen=True)
class TransportStop:
    """Immutable stop/station entity mapped to PostgreSQL ``TransportStops``.

    Latitude and longitude are nullable as a pair; missing coordinates remain
    ``None`` and are never replaced with ``0``.
    """

    stop_id: str
    stop_name: str
    mode_id: str
    data_origin: str
    source_record_id: str
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    zone_code: str | None = None
    is_interchange: bool = False

    def __post_init__(self) -> None:
        sid = validate_non_empty_str(self.stop_id, "stop_id", min_length=1, max_length=40)
        sname = validate_non_empty_str(self.stop_name, "stop_name", min_length=1, max_length=160)
        mid = validate_choice(self.mode_id, "mode_id", MODE_IDS)
        origin = validate_choice(self.data_origin, "data_origin", DATA_ORIGINS)
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)
        zone = validate_optional_str(self.zone_code, "zone_code", max_length=40)
        interchange = validate_bool(self.is_interchange, "is_interchange")

        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError("latitude and longitude must either both be provided or both be None.")

        lat = validate_decimal(
            self.latitude,
            "latitude",
            allow_none=True,
            minimum=LAT_MIN,
            maximum=LAT_MAX,
            max_scale=6,
        )
        lon = validate_decimal(
            self.longitude,
            "longitude",
            allow_none=True,
            minimum=LON_MIN,
            maximum=LON_MAX,
            max_scale=6,
        )

        object.__setattr__(self, "stop_id", sid)
        object.__setattr__(self, "stop_name", sname)
        object.__setattr__(self, "mode_id", mid)
        object.__setattr__(self, "latitude", lat)
        object.__setattr__(self, "longitude", lon)
        object.__setattr__(self, "zone_code", zone)
        object.__setattr__(self, "is_interchange", interchange)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "source_record_id", srid)

    def has_coordinates(self) -> bool:
        return self.latitude is not None and self.longitude is not None


@dataclass(frozen=True)
class TransportRoute:
    """Immutable route entity mapped to PostgreSQL ``TransportRoutes``.

    Corridors, operational sections, and temporal revisions are represented
    using the actual SQL columns ``corridor_name``, ``operational_section``,
    ``effective_from``, and ``effective_to``.
    """

    route_id: str
    operator_id: str
    mode_id: str
    route_code: str
    route_name: str
    origin_stop_id: str
    destination_stop_id: str
    effective_from: date
    data_origin: str
    source_record_id: str
    corridor_name: str | None = None
    operational_section: str | None = None
    is_active: bool = True
    effective_to: date | None = None

    def __post_init__(self) -> None:
        rid = validate_non_empty_str(self.route_id, "route_id", min_length=1, max_length=48)
        oid = validate_non_empty_str(self.operator_id, "operator_id", min_length=4, max_length=16)
        if not OPERATOR_ID_RE.fullmatch(oid):
            raise ValidationError("operator_id must match pattern ^OP_[A-Z0-9_]+$.")
        mid = validate_choice(self.mode_id, "mode_id", MODE_IDS)
        rcode = validate_non_empty_str(self.route_code, "route_code", min_length=1, max_length=32)
        rname = validate_non_empty_str(self.route_name, "route_name", min_length=1, max_length=200)
        corridor = validate_optional_str(self.corridor_name, "corridor_name", max_length=120)
        section = validate_optional_str(self.operational_section, "operational_section", max_length=120)
        orig = validate_non_empty_str(self.origin_stop_id, "origin_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(self.destination_stop_id, "destination_stop_id", min_length=1, max_length=40)
        active = validate_bool(self.is_active, "is_active")
        eff_from = validate_date(self.effective_from, "effective_from", allow_none=False)
        eff_to = validate_date(self.effective_to, "effective_to", allow_none=True)
        if eff_to is not None and eff_to < eff_from:
            raise ValidationError("effective_to must be on or after effective_from.")
        origin = validate_choice(self.data_origin, "data_origin", DATA_ORIGINS)
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)

        object.__setattr__(self, "route_id", rid)
        object.__setattr__(self, "operator_id", oid)
        object.__setattr__(self, "mode_id", mid)
        object.__setattr__(self, "route_code", rcode)
        object.__setattr__(self, "route_name", rname)
        object.__setattr__(self, "corridor_name", corridor)
        object.__setattr__(self, "operational_section", section)
        object.__setattr__(self, "origin_stop_id", orig)
        object.__setattr__(self, "destination_stop_id", dest)
        object.__setattr__(self, "is_active", active)
        object.__setattr__(self, "effective_from", eff_from)
        object.__setattr__(self, "effective_to", eff_to)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "source_record_id", srid)

    def is_effective_on(self, query_date: date) -> bool:
        """Return ``True`` if this route revision is active and effective on ``query_date``."""
        target = validate_date(query_date, "query_date", allow_none=False)
        return (
            self.is_active
            and self.effective_from <= target
            and (self.effective_to is None or self.effective_to >= target)
        )

    def has_corridor_metadata(self) -> bool:
        return self.corridor_name is not None or self.operational_section is not None


@dataclass(frozen=True)
class Timetable:
    """Immutable schedule/headway record mapped to PostgreSQL ``Timetables``.

    Preserves ``is_estimated`` honestly and retains extended GTFS service-day
    times (such as ``25:30:00``) verbatim without wrapping past 24 hours.
    """

    timetable_id: str
    route_id: str
    day_type: str
    period_type: str
    effective_from: date
    source_record_id: str
    first_departure: str | None = None
    last_departure: str | None = None
    headway_minutes: Decimal | None = None
    effective_to: date | None = None
    is_estimated: bool = False

    def __post_init__(self) -> None:
        tid = validate_non_empty_str(self.timetable_id, "timetable_id", min_length=1, max_length=64)
        rid = validate_non_empty_str(self.route_id, "route_id", min_length=1, max_length=48)
        dtype = validate_choice(self.day_type, "day_type", DAY_TYPES)
        ptype = validate_choice(self.period_type, "period_type", PERIOD_TYPES)
        first_dep = validate_gtfs_time(self.first_departure, "first_departure", allow_none=True)
        last_dep = validate_gtfs_time(self.last_departure, "last_departure", allow_none=True)
        if first_dep is not None and last_dep is not None:
            if parse_gtfs_time_seconds(last_dep) < parse_gtfs_time_seconds(first_dep):
                raise ValidationError("last_departure must be at or after first_departure.")
        headway = validate_decimal(
            self.headway_minutes,
            "headway_minutes",
            allow_none=True,
            minimum=HEADWAY_MIN,
            maximum=HEADWAY_MAX,
            max_scale=2,
        )
        eff_from = validate_date(self.effective_from, "effective_from", allow_none=False)
        eff_to = validate_date(self.effective_to, "effective_to", allow_none=True)
        if eff_to is not None and eff_to < eff_from:
            raise ValidationError("effective_to must be on or after effective_from.")
        estimated = validate_bool(self.is_estimated, "is_estimated")
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)

        object.__setattr__(self, "timetable_id", tid)
        object.__setattr__(self, "route_id", rid)
        object.__setattr__(self, "day_type", dtype)
        object.__setattr__(self, "period_type", ptype)
        object.__setattr__(self, "first_departure", first_dep)
        object.__setattr__(self, "last_departure", last_dep)
        object.__setattr__(self, "headway_minutes", headway)
        object.__setattr__(self, "effective_from", eff_from)
        object.__setattr__(self, "effective_to", eff_to)
        object.__setattr__(self, "is_estimated", estimated)
        object.__setattr__(self, "source_record_id", srid)

    def has_extended_service_time(self) -> bool:
        """Return ``True`` if either departure extends to ``>= 24:00:00``."""
        for t in (self.first_departure, self.last_departure):
            if t is not None and parse_gtfs_time_seconds(t) >= 86_400:
                return True
        return False

    def fits_sql_time_column(self) -> bool:
        """Return ``True`` if present departures fit standard SQL ``TIME`` (``< 24:00:00``)."""
        return not self.has_extended_service_time()

    def is_effective_on(self, query_date: date) -> bool:
        target = validate_date(query_date, "query_date", allow_none=False)
        return self.effective_from <= target and (self.effective_to is None or self.effective_to >= target)


__all__ = [
    "DATA_ORIGINS",
    "VERIFICATION_STATUSES",
    "MODE_IDS",
    "DAY_TYPES",
    "PERIOD_TYPES",
    "LAT_MIN",
    "LAT_MAX",
    "LON_MIN",
    "LON_MAX",
    "SourceRecord",
    "TransportOperator",
    "TransportMode",
    "TransportStop",
    "TransportRoute",
    "Timetable",
]
