-- =============================================================================
-- Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform
-- File: database/01_schema.sql
-- Target DBMS: PostgreSQL 18.4 (dedicated database: routify_db)
-- Description: Normalized 16-table relational schema with strict constraints.
-- Notice: Unquoted identifiers fold to lowercase in PostgreSQL.
--         NO commuter_type / demographic columns.
--         NO base_reliability_score / modal superiority assumptions.
--         NO excluded civic/community/accessibility/review tables.
-- =============================================================================

-- 1. Users
CREATE TABLE Users (
    user_id         BIGSERIAL       PRIMARY KEY,
    full_name       VARCHAR(120)    NOT NULL CHECK (LENGTH(TRIM(full_name)) >= 2),
    email           VARCHAR(255)    NOT NULL UNIQUE CHECK (email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    password_hash   VARCHAR(255)    NOT NULL CHECK (LENGTH(TRIM(password_hash)) >= 20),
    role            VARCHAR(16)     NOT NULL DEFAULT 'commuter'
                                    CHECK (role IN ('commuter', 'admin')),
    is_active       BOOLEAN         NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. UserPreferences (1:1 with Users; non-demographic configurable weights only)
CREATE TABLE UserPreferences (
    preference_id       BIGSERIAL       PRIMARY KEY,
    user_id             BIGINT          NOT NULL UNIQUE
                                        REFERENCES Users(user_id) ON DELETE CASCADE,
    weight_duration     NUMERIC(4, 3)   NOT NULL DEFAULT 0.300 CHECK (weight_duration >= 0 AND weight_duration <= 1),
    weight_cost         NUMERIC(4, 3)   NOT NULL DEFAULT 0.250 CHECK (weight_cost >= 0 AND weight_cost <= 1),
    weight_walking      NUMERIC(4, 3)   NOT NULL DEFAULT 0.150 CHECK (weight_walking >= 0 AND weight_walking <= 1),
    weight_transfers    NUMERIC(4, 3)   NOT NULL DEFAULT 0.150 CHECK (weight_transfers >= 0 AND weight_transfers <= 1),
    weight_stability    NUMERIC(4, 3)   NOT NULL DEFAULT 0.150 CHECK (weight_stability >= 0 AND weight_stability <= 1),
    max_walk_distance_m NUMERIC(6, 2)   NOT NULL DEFAULT 800.00 CHECK (max_walk_distance_m > 0 AND max_walk_distance_m <= 5000.00),
    uses_smart_card     BOOLEAN         NOT NULL DEFAULT FALSE,
    updated_at          TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_pref_weights_sum CHECK (
        (weight_duration + weight_cost + weight_walking + weight_transfers + weight_stability) BETWEEN 0.990 AND 1.010
    )
);

-- 3. SourceRecords (Historical source provenance & SHA-256 checksums)
CREATE TABLE SourceRecords (
    source_record_id    VARCHAR(40)     PRIMARY KEY CHECK (LENGTH(TRIM(source_record_id)) > 0),
    source_id           VARCHAR(16)     NOT NULL CHECK (source_id ~ '^DS-[0-9]{2}$'),
    source_name         VARCHAR(160)    NOT NULL CHECK (LENGTH(TRIM(source_name)) > 0),
    source_url          VARCHAR(512)    NULL,
    retrieved_at        DATE            NOT NULL,
    effective_date      DATE            NULL,
    checksum_sha256     CHAR(64)        NULL CHECK (checksum_sha256 IS NULL OR checksum_sha256 ~ '^[0-9a-f]{64}$'),
    data_origin         VARCHAR(24)     NOT NULL
                                        CHECK (data_origin IN ('official', 'gtfs_community', 'openstreetmap', 'manual_verified', 'synthetic')),
    verification_status VARCHAR(24)     NOT NULL
                                        CHECK (verification_status IN ('VERIFIED', 'PARTIALLY_VERIFIED', 'UNAVAILABLE', 'NOT_YET_VERIFIED', 'REQUIRES_REVIEW')),
    notes               TEXT            NULL
);

-- 4. TransportOperators
CREATE TABLE TransportOperators (
    operator_id     VARCHAR(16)     PRIMARY KEY CHECK (operator_id ~ '^OP_[A-Z0-9_]+$'),
    operator_name   VARCHAR(120)    NOT NULL UNIQUE CHECK (LENGTH(TRIM(operator_name)) > 0),
    short_name      VARCHAR(32)     NOT NULL CHECK (LENGTH(TRIM(short_name)) > 0),
    website_url     VARCHAR(255)    NULL CHECK (website_url IS NULL OR website_url ~* '^https?://')
);

-- 5. TransportModes (No base_reliability_score / modal superiority assumptions)
CREATE TABLE TransportModes (
    mode_id             VARCHAR(16)     PRIMARY KEY CHECK (mode_id IN ('AMTS', 'BRTS', 'METRO')),
    mode_name           VARCHAR(64)     NOT NULL UNIQUE CHECK (LENGTH(TRIM(mode_name)) > 0),
    fallback_speed_kmph NUMERIC(5, 2)   NOT NULL CHECK (fallback_speed_kmph BETWEEN 5.00 AND 80.00)
);

-- 6. TransportStops
-- Note: latitude/longitude are nullable as a PAIR because official GMRC Metro
-- baseline records contain no independent coordinates (never fabricated).
CREATE TABLE TransportStops (
    stop_id             VARCHAR(40)     PRIMARY KEY CHECK (LENGTH(TRIM(stop_id)) > 0),
    stop_name           VARCHAR(160)    NOT NULL CHECK (LENGTH(TRIM(stop_name)) >= 1),
    mode_id             VARCHAR(16)     NOT NULL REFERENCES TransportModes(mode_id) ON DELETE RESTRICT,
    latitude            NUMERIC(9, 6)   NULL,
    longitude           NUMERIC(9, 6)   NULL,
    zone_code           VARCHAR(40)     NULL,
    is_interchange      BOOLEAN         NOT NULL DEFAULT FALSE,
    data_origin         VARCHAR(24)     NOT NULL
                                        CHECK (data_origin IN ('official', 'gtfs_community', 'openstreetmap', 'manual_verified', 'synthetic')),
    source_record_id    VARCHAR(40)     NOT NULL REFERENCES SourceRecords(source_record_id) ON DELETE RESTRICT,
    CONSTRAINT chk_stop_coords_paired CHECK (
        (latitude IS NULL AND longitude IS NULL)
        OR (
            latitude IS NOT NULL AND longitude IS NOT NULL
            AND latitude BETWEEN 22.800000 AND 23.360000
            AND longitude BETWEEN 72.240000 AND 72.880000
        )
    )
);

-- 7. TransportRoutes (Supports Metro corridors, operational sections, and revisions)
CREATE TABLE TransportRoutes (
    route_id            VARCHAR(48)     PRIMARY KEY CHECK (LENGTH(TRIM(route_id)) > 0),
    operator_id         VARCHAR(16)     NOT NULL REFERENCES TransportOperators(operator_id) ON DELETE RESTRICT,
    mode_id             VARCHAR(16)     NOT NULL REFERENCES TransportModes(mode_id) ON DELETE RESTRICT,
    route_code          VARCHAR(32)     NOT NULL CHECK (LENGTH(TRIM(route_code)) > 0),
    route_name          VARCHAR(200)    NOT NULL CHECK (LENGTH(TRIM(route_name)) > 0),
    corridor_name       VARCHAR(120)    NULL,
    operational_section VARCHAR(120)    NULL,
    origin_stop_id      VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    destination_stop_id VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    is_active           BOOLEAN         NOT NULL DEFAULT TRUE,
    effective_from      DATE            NOT NULL,
    effective_to        DATE            NULL,
    data_origin         VARCHAR(24)     NOT NULL
                                        CHECK (data_origin IN ('official', 'gtfs_community', 'openstreetmap', 'manual_verified', 'synthetic')),
    source_record_id    VARCHAR(40)     NOT NULL REFERENCES SourceRecords(source_record_id) ON DELETE RESTRICT,
    CONSTRAINT chk_route_dates CHECK (effective_to IS NULL OR effective_to >= effective_from)
);

-- 8. RouteStops (Composite PK handles loop routes cleanly)
CREATE TABLE RouteStops (
    route_id                    VARCHAR(48)     NOT NULL REFERENCES TransportRoutes(route_id) ON DELETE CASCADE,
    direction                   VARCHAR(8)      NOT NULL CHECK (direction IN ('UP', 'DOWN')),
    stop_sequence               INTEGER         NOT NULL CHECK (stop_sequence >= 1),
    stop_id                     VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    cumulative_distance_km      NUMERIC(7, 3)   NULL CHECK (cumulative_distance_km IS NULL OR cumulative_distance_km >= 0),
    scheduled_segment_minutes   NUMERIC(6, 2)   NULL CHECK (scheduled_segment_minutes IS NULL OR scheduled_segment_minutes >= 0),
    is_estimated                BOOLEAN         NOT NULL DEFAULT FALSE,
    PRIMARY KEY (route_id, direction, stop_sequence)
);

-- 9. Timetables (Never fabricates PEAK/OFF_PEAK splits when source is uniform DAILY)
CREATE TABLE Timetables (
    timetable_id        VARCHAR(64)     PRIMARY KEY CHECK (LENGTH(TRIM(timetable_id)) > 0),
    route_id            VARCHAR(48)     NOT NULL REFERENCES TransportRoutes(route_id) ON DELETE CASCADE,
    day_type            VARCHAR(16)     NOT NULL CHECK (day_type IN ('WEEKDAY', 'WEEKEND', 'HOLIDAY', 'DAILY')),
    period_type         VARCHAR(16)     NOT NULL CHECK (period_type IN ('PEAK', 'OFF_PEAK', 'ALL_DAY')),
    first_departure     TIME            NULL,
    last_departure      TIME            NULL,
    headway_minutes     NUMERIC(6, 2)   NULL CHECK (headway_minutes IS NULL OR (headway_minutes >= 1.00 AND headway_minutes <= 360.00)),
    effective_from      DATE            NOT NULL,
    effective_to        DATE            NULL,
    is_estimated        BOOLEAN         NOT NULL DEFAULT FALSE,
    source_record_id    VARCHAR(40)     NOT NULL REFERENCES SourceRecords(source_record_id) ON DELETE RESTRICT,
    CONSTRAINT chk_tt_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT chk_tt_departures CHECK (
        first_departure IS NULL OR last_departure IS NULL OR last_departure >= first_departure
    ),
    CONSTRAINT uq_timetable_natural UNIQUE (route_id, day_type, period_type, effective_from)
);

-- 10. FareRules (Supports zone-pair, distance/station slabs, flat fares, rider categories & revisions)
CREATE TABLE FareRules (
    fare_rule_id            VARCHAR(80)     PRIMARY KEY CHECK (LENGTH(TRIM(fare_rule_id)) > 0),
    mode_id                 VARCHAR(16)     NOT NULL REFERENCES TransportModes(mode_id) ON DELETE RESTRICT,
    rider_category          VARCHAR(24)     NOT NULL DEFAULT 'ADULT'
                                            CHECK (rider_category IN ('ADULT', 'CHILD', 'LUGGAGE', 'STANDARD')),
    metric_type             VARCHAR(20)     NOT NULL
                                            CHECK (metric_type IN ('STATION_COUNT', 'DISTANCE_KM', 'ZONE_PAIR', 'FLAT')),
    from_zone               VARCHAR(40)     NULL,
    to_zone                 VARCHAR(40)     NULL,
    min_value               NUMERIC(7, 2)   NULL CHECK (min_value IS NULL OR min_value >= 0),
    max_value               NUMERIC(7, 2)   NULL CHECK (max_value IS NULL OR max_value >= 0),
    base_fare_inr           NUMERIC(8, 2)   NOT NULL CHECK (base_fare_inr >= 0),
    smart_card_discount_pct NUMERIC(5, 2)   NOT NULL DEFAULT 0.00
                                            CHECK (smart_card_discount_pct BETWEEN 0.00 AND 100.00),
    effective_from          DATE            NOT NULL,
    effective_to            DATE            NULL,
    review_status           VARCHAR(24)     NOT NULL DEFAULT 'VERIFIED'
                                            CHECK (review_status IN ('VERIFIED', 'PARTIALLY_VERIFIED', 'REQUIRES_REVIEW')),
    data_origin             VARCHAR(24)     NOT NULL
                                            CHECK (data_origin IN ('official', 'gtfs_community', 'manual_verified', 'synthetic')),
    source_record_id        VARCHAR(40)     NOT NULL REFERENCES SourceRecords(source_record_id) ON DELETE RESTRICT,
    CONSTRAINT chk_fare_dates CHECK (effective_to IS NULL OR effective_to >= effective_from),
    CONSTRAINT chk_fare_zone_req CHECK (
        metric_type <> 'ZONE_PAIR' OR (from_zone IS NOT NULL AND to_zone IS NOT NULL)
    ),
    CONSTRAINT chk_fare_slab_range CHECK (
        max_value IS NULL OR min_value IS NULL OR max_value >= min_value
    )
);

-- 11. Journeys (total_fare_inr nullable so missing AMTS fares never silently become 0.00)
CREATE TABLE Journeys (
    journey_id                      BIGSERIAL       PRIMARY KEY,
    user_id                         BIGINT          NULL REFERENCES Users(user_id) ON DELETE SET NULL,
    origin_stop_id                  VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    destination_stop_id             VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    period_type                     VARCHAR(16)     NOT NULL CHECK (period_type IN ('PEAK', 'OFF_PEAK', 'ALL_DAY')),
    total_duration_min              NUMERIC(7, 2)   NOT NULL CHECK (total_duration_min >= 0),
    total_walk_m                    NUMERIC(8, 2)   NOT NULL DEFAULT 0.00 CHECK (total_walk_m >= 0),
    total_wait_min                  NUMERIC(7, 2)   NOT NULL DEFAULT 0.00 CHECK (total_wait_min >= 0),
    transfer_count                  INTEGER         NOT NULL DEFAULT 0 CHECK (transfer_count >= 0),
    total_fare_inr                  NUMERIC(8, 2)   NULL CHECK (total_fare_inr IS NULL OR total_fare_inr >= 0),
    composite_score                 NUMERIC(5, 2)   NOT NULL CHECK (composite_score BETWEEN 0.00 AND 100.00),
    heuristic_stability_indicator   NUMERIC(5, 2)   NOT NULL CHECK (heuristic_stability_indicator BETWEEN 0.00 AND 100.00),
    stability_basis                 VARCHAR(48)     NOT NULL DEFAULT 'heuristic_estimated_headway',
    created_at                      TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 12. JourneySegments (WALK must have route_id IS NULL; TRANSIT requires route_id IS NOT NULL)
CREATE TABLE JourneySegments (
    segment_id      BIGSERIAL       PRIMARY KEY,
    journey_id      BIGINT          NOT NULL REFERENCES Journeys(journey_id) ON DELETE CASCADE,
    segment_order   INTEGER         NOT NULL CHECK (segment_order >= 1),
    segment_type    VARCHAR(16)     NOT NULL CHECK (segment_type IN ('WALK', 'TRANSIT')),
    route_id        VARCHAR(48)     NULL REFERENCES TransportRoutes(route_id) ON DELETE RESTRICT,
    from_stop_id    VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    to_stop_id      VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    duration_min    NUMERIC(7, 2)   NOT NULL CHECK (duration_min >= 0),
    distance_m      NUMERIC(8, 2)   NOT NULL DEFAULT 0.00 CHECK (distance_m >= 0),
    wait_min        NUMERIC(7, 2)   NOT NULL DEFAULT 0.00 CHECK (wait_min >= 0),
    fare_inr        NUMERIC(8, 2)   NULL CHECK (fare_inr IS NULL OR fare_inr >= 0),
    duration_basis  VARCHAR(24)     NOT NULL CHECK (duration_basis IN ('scheduled', 'headway_estimated', 'walk_estimated')),
    CONSTRAINT uq_journey_segment_order UNIQUE (journey_id, segment_order),
    CONSTRAINT chk_segment_route_by_type CHECK (
        (segment_type = 'WALK' AND route_id IS NULL)
        OR (segment_type = 'TRANSIT' AND route_id IS NOT NULL)
    )
);

-- 13. JourneyHistory
CREATE TABLE JourneyHistory (
    history_id              BIGSERIAL       PRIMARY KEY,
    user_id                 BIGINT          NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
    journey_id              BIGINT          NOT NULL REFERENCES Journeys(journey_id) ON DELETE CASCADE,
    viewed_or_selected_at   TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    trip_frequency_per_month INTEGER        NOT NULL DEFAULT 1 CHECK (trip_frequency_per_month BETWEEN 1 AND 120),
    data_origin             VARCHAR(24)     NOT NULL
                                            CHECK (data_origin IN ('official', 'gtfs_community', 'manual_verified', 'synthetic'))
);

-- 14. FavouriteRoutes
CREATE TABLE FavouriteRoutes (
    favourite_id        BIGSERIAL       PRIMARY KEY,
    user_id             BIGINT          NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
    route_id            VARCHAR(48)     NULL REFERENCES TransportRoutes(route_id) ON DELETE SET NULL,
    origin_stop_id      VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    destination_stop_id VARCHAR(40)     NOT NULL REFERENCES TransportStops(stop_id) ON DELETE RESTRICT,
    label_name          VARCHAR(100)    NOT NULL CHECK (LENGTH(TRIM(label_name)) >= 1),
    created_at          TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_favourite_user_od_label UNIQUE (user_id, origin_stop_id, destination_stop_id, label_name)
);

-- 15. JourneyAnalytics (Empirical reliability MUST stay NULL unless measurement_type = 'measured')
CREATE TABLE JourneyAnalytics (
    analytics_id                    BIGSERIAL       PRIMARY KEY,
    route_id                        VARCHAR(48)     NOT NULL REFERENCES TransportRoutes(route_id) ON DELETE CASCADE,
    period_type                     VARCHAR(16)     NOT NULL CHECK (period_type IN ('PEAK', 'OFF_PEAK', 'ALL_DAY')),
    measurement_type                VARCHAR(24)     NOT NULL
                                                    CHECK (measurement_type IN ('measured', 'scheduled', 'headway_estimated', 'synthetic')),
    avg_duration_min                NUMERIC(7, 2)   NOT NULL CHECK (avg_duration_min >= 0),
    median_duration_min             NUMERIC(7, 2)   NOT NULL CHECK (median_duration_min >= 0),
    std_dev_duration_min            NUMERIC(7, 2)   NOT NULL CHECK (std_dev_duration_min >= 0),
    avg_wait_min                    NUMERIC(7, 2)   NULL CHECK (avg_wait_min IS NULL OR avg_wait_min >= 0),
    heuristic_stability_indicator   NUMERIC(5, 2)   NOT NULL CHECK (heuristic_stability_indicator BETWEEN 0.00 AND 100.00),
    empirical_reliability_score     NUMERIC(5, 2)   NULL
                                                    CHECK (empirical_reliability_score IS NULL OR empirical_reliability_score BETWEEN 0.00 AND 100.00),
    computed_at                     TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data_origin                     VARCHAR(24)     NOT NULL
                                                    CHECK (data_origin IN ('official', 'gtfs_community', 'manual_verified', 'synthetic')),
    CONSTRAINT uq_analytics_route_period_type UNIQUE (route_id, period_type, measurement_type, data_origin),
    CONSTRAINT chk_empirical_only_when_measured CHECK (
        empirical_reliability_score IS NULL OR measurement_type = 'measured'
    )
);

-- 16. TransportAuditLog (Append-only trail for route/fare mutations & admin provisioning)
CREATE TABLE TransportAuditLog (
    audit_id        BIGSERIAL       PRIMARY KEY,
    table_name      VARCHAR(64)     NOT NULL CHECK (LENGTH(TRIM(table_name)) > 0),
    record_id       VARCHAR(80)     NOT NULL CHECK (LENGTH(TRIM(record_id)) > 0),
    action_type     VARCHAR(24)     NOT NULL
                                    CHECK (action_type IN ('INSERT', 'UPDATE', 'DELETE', 'PROVISION_ADMIN')),
    changed_by      VARCHAR(120)    NOT NULL DEFAULT CURRENT_USER,
    changed_at      TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    old_summary     TEXT            NULL,
    new_summary     TEXT            NULL
);
