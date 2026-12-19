-- =============================================================================
-- Routify — Stored Procedures, Functions & Audit Triggers
-- File: database/03_procedures_functions_triggers.sql
-- Target DBMS: PostgreSQL 18.4 (PL/pgSQL)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Stored Procedure 1: sp_record_journey_with_segments
-- Inserts a journey and all ordered WALK/TRANSIT segments atomically.
-- Raises an explicit exception on validation failure (no partial writes).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_record_journey_with_segments(
    IN p_user_id                        BIGINT,
    IN p_origin_stop_id                 VARCHAR(40),
    IN p_destination_stop_id            VARCHAR(40),
    IN p_period_type                    VARCHAR(16),
    IN p_total_duration_min             NUMERIC(7, 2),
    IN p_total_walk_m                   NUMERIC(8, 2),
    IN p_total_wait_min                 NUMERIC(7, 2),
    IN p_transfer_count                 INTEGER,
    IN p_total_fare_inr                 NUMERIC(8, 2),
    IN p_composite_score                NUMERIC(5, 2),
    IN p_heuristic_stability_indicator  NUMERIC(5, 2),
    IN p_stability_basis                VARCHAR(48),
    IN p_segments                       JSONB,
    INOUT p_journey_id                  BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_auth_user_id  BIGINT;
    v_effective_uid BIGINT;
    v_seg           JSONB;
    v_idx           INTEGER := 0;
    v_seg_type      VARCHAR(16);
    v_route_id      VARCHAR(48);
BEGIN
    v_auth_user_id := fn_current_app_user_id();
    IF v_auth_user_id IS NULL THEN
        RAISE EXCEPTION 'UNAUTHENTICATED: Session identity routify.current_user_id is required'
            USING ERRCODE = '28000';
    END IF;
    IF p_user_id IS NOT NULL AND p_user_id <> v_auth_user_id THEN
        RAISE EXCEPTION 'UNAUTHORIZED_USER_IMPERSONATION: Cannot record journey for user % as authenticated user %',
            p_user_id, v_auth_user_id
            USING ERRCODE = '42501';
    END IF;
    v_effective_uid := v_auth_user_id;

    IF p_segments IS NULL OR jsonb_typeof(p_segments) <> 'array' OR jsonb_array_length(p_segments) = 0 THEN
        RAISE EXCEPTION 'INVALID_SEGMENTS: At least one journey segment JSON object is required';
    END IF;

    IF p_total_duration_min < 0 THEN
        RAISE EXCEPTION 'INVALID_DURATION: total_duration_min must be non-negative';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_origin_stop_id) THEN
        RAISE EXCEPTION 'INVALID_ORIGIN_STOP: Stop % does not exist', p_origin_stop_id;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_destination_stop_id) THEN
        RAISE EXCEPTION 'INVALID_DEST_STOP: Stop % does not exist', p_destination_stop_id;
    END IF;

    INSERT INTO Journeys (
        user_id,
        origin_stop_id,
        destination_stop_id,
        period_type,
        total_duration_min,
        total_walk_m,
        total_wait_min,
        transfer_count,
        total_fare_inr,
        composite_score,
        heuristic_stability_indicator,
        stability_basis
    )
    VALUES (
        v_effective_uid,
        p_origin_stop_id,
        p_destination_stop_id,
        p_period_type,
        p_total_duration_min,
        p_total_walk_m,
        p_total_wait_min,
        p_transfer_count,
        p_total_fare_inr,
        p_composite_score,
        p_heuristic_stability_indicator,
        COALESCE(NULLIF(TRIM(p_stability_basis), ''), 'heuristic_estimated_headway')
    )
    RETURNING journey_id INTO p_journey_id;

    FOR v_seg IN SELECT * FROM jsonb_array_elements(p_segments)
    LOOP
        v_idx := v_idx + 1;
        v_seg_type := v_seg ->> 'segment_type';
        v_route_id := NULLIF(v_seg ->> 'route_id', '');

        IF v_seg_type = 'WALK' AND v_route_id IS NOT NULL THEN
            RAISE EXCEPTION 'INVALID_SEGMENT_ROUTE: WALK segment % cannot reference route %', v_idx, v_route_id;
        END IF;
        IF v_seg_type = 'TRANSIT' AND v_route_id IS NULL THEN
            RAISE EXCEPTION 'INVALID_SEGMENT_ROUTE: TRANSIT segment % requires a non-null route_id', v_idx;
        END IF;

        INSERT INTO JourneySegments (
            journey_id,
            segment_order,
            segment_type,
            route_id,
            from_stop_id,
            to_stop_id,
            duration_min,
            distance_m,
            wait_min,
            fare_inr,
            duration_basis
        )
        VALUES (
            p_journey_id,
            COALESCE((v_seg ->> 'segment_order')::INTEGER, v_idx),
            v_seg_type,
            v_route_id,
            v_seg ->> 'from_stop_id',
            v_seg ->> 'to_stop_id',
            (v_seg ->> 'duration_min')::NUMERIC(7, 2),
            COALESCE((v_seg ->> 'distance_m')::NUMERIC(8, 2), 0.00),
            COALESCE((v_seg ->> 'wait_min')::NUMERIC(7, 2), 0.00),
            CASE
                WHEN (v_seg ? 'fare_inr') AND jsonb_typeof(v_seg -> 'fare_inr') <> 'null'
                    THEN (v_seg ->> 'fare_inr')::NUMERIC(8, 2)
                ELSE NULL
            END,
            v_seg ->> 'duration_basis'
        );
    END LOOP;
END;
$$;

-- -----------------------------------------------------------------------------
-- Stored Procedure 2: sp_save_favourite_route
-- Validates user/stops and raises a clear error on duplicate favourites.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE PROCEDURE sp_save_favourite_route(
    IN p_user_id                BIGINT,
    IN p_route_id               VARCHAR(48),
    IN p_origin_stop_id         VARCHAR(40),
    IN p_destination_stop_id    VARCHAR(40),
    IN p_label_name             VARCHAR(100),
    INOUT p_favourite_id        BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_auth_user_id  BIGINT;
    v_effective_uid BIGINT;
BEGIN
    v_auth_user_id := fn_current_app_user_id();
    IF v_auth_user_id IS NULL THEN
        RAISE EXCEPTION 'UNAUTHENTICATED: Session identity routify.current_user_id is required'
            USING ERRCODE = '28000';
    END IF;
    IF p_user_id IS NOT NULL AND p_user_id <> v_auth_user_id THEN
        RAISE EXCEPTION 'UNAUTHORIZED_USER_IMPERSONATION: Cannot save favourite for user % as authenticated user %',
            p_user_id, v_auth_user_id
            USING ERRCODE = '42501';
    END IF;
    v_effective_uid := v_auth_user_id;

    IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id = v_effective_uid AND is_active = TRUE) THEN
        RAISE EXCEPTION 'INVALID_USER: Active user % does not exist', v_effective_uid;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_origin_stop_id) THEN
        RAISE EXCEPTION 'INVALID_ORIGIN_STOP: Stop % does not exist', p_origin_stop_id;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_destination_stop_id) THEN
        RAISE EXCEPTION 'INVALID_DEST_STOP: Stop % does not exist', p_destination_stop_id;
    END IF;
    IF p_route_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM TransportRoutes WHERE route_id = p_route_id) THEN
        RAISE EXCEPTION 'INVALID_ROUTE: Route % does not exist', p_route_id;
    END IF;

    BEGIN
        INSERT INTO FavouriteRoutes (
            user_id,
            route_id,
            origin_stop_id,
            destination_stop_id,
            label_name
        )
        VALUES (
            v_effective_uid,
            p_route_id,
            p_origin_stop_id,
            p_destination_stop_id,
            TRIM(p_label_name)
        )
        RETURNING favourite_id INTO p_favourite_id;
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'DUPLICATE_FAVOURITE: Favourite "%" already saved for user % and this OD pair',
                TRIM(p_label_name), v_effective_uid;
    END;
END;
$$;

-- -----------------------------------------------------------------------------
-- Function: fn_calculate_fare
-- Resolves active fare by effective_date, mode, rider_category, metric/zone/slab.
-- NEVER returns a fabricated 0.00 INR when no applicable fare rule exists.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_calculate_fare(
    p_mode_id           VARCHAR(16),
    p_metric_value      NUMERIC(7, 2) DEFAULT NULL,
    p_uses_smart_card   BOOLEAN DEFAULT FALSE,
    p_from_zone         VARCHAR(40) DEFAULT NULL,
    p_to_zone           VARCHAR(40) DEFAULT NULL,
    p_rider_category    VARCHAR(24) DEFAULT 'ADULT',
    p_query_date        DATE DEFAULT CURRENT_DATE
)
RETURNS NUMERIC(8, 2)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_base_fare     NUMERIC(8, 2);
    v_discount_pct  NUMERIC(5, 2);
BEGIN
    IF p_from_zone IS NOT NULL AND p_to_zone IS NOT NULL THEN
        SELECT fr.base_fare_inr, fr.smart_card_discount_pct
        INTO v_base_fare, v_discount_pct
        FROM FareRules fr
        WHERE fr.mode_id = p_mode_id
          AND fr.metric_type = 'ZONE_PAIR'
          AND fr.rider_category = p_rider_category
          AND fr.from_zone = p_from_zone
          AND fr.to_zone = p_to_zone
          AND fr.effective_from <= p_query_date
          AND (fr.effective_to IS NULL OR fr.effective_to >= p_query_date)
        ORDER BY fr.effective_from DESC
        LIMIT 1;
    ELSIF p_metric_value IS NOT NULL THEN
        IF p_metric_value < 0 THEN
            RAISE EXCEPTION 'INVALID_METRIC_VALUE: Fare metric value cannot be negative (%)', p_metric_value;
        END IF;
        SELECT fr.base_fare_inr, fr.smart_card_discount_pct
        INTO v_base_fare, v_discount_pct
        FROM FareRules fr
        WHERE fr.mode_id = p_mode_id
          AND fr.metric_type IN ('DISTANCE_KM', 'STATION_COUNT')
          AND fr.rider_category = p_rider_category
          AND fr.min_value <= p_metric_value
          AND (fr.max_value IS NULL OR fr.max_value >= p_metric_value)
          AND fr.effective_from <= p_query_date
          AND (fr.effective_to IS NULL OR fr.effective_to >= p_query_date)
        ORDER BY fr.effective_from DESC, fr.min_value DESC
        LIMIT 1;
    ELSE
        SELECT fr.base_fare_inr, fr.smart_card_discount_pct
        INTO v_base_fare, v_discount_pct
        FROM FareRules fr
        WHERE fr.mode_id = p_mode_id
          AND fr.metric_type = 'FLAT'
          AND fr.rider_category = p_rider_category
          AND fr.effective_from <= p_query_date
          AND (fr.effective_to IS NULL OR fr.effective_to >= p_query_date)
        ORDER BY fr.effective_from DESC
        LIMIT 1;
    END IF;

    IF v_base_fare IS NULL THEN
        RAISE EXCEPTION 'NO_APPLICABLE_FARE_RULE: No active % fare rule for mode=%, category=%, from=%, to=%, metric=% on %',
            p_mode_id, p_mode_id, p_rider_category, p_from_zone, p_to_zone, p_metric_value, p_query_date;
    END IF;

    IF p_uses_smart_card AND v_discount_pct > 0 THEN
        RETURN ROUND(v_base_fare * (1.00 - (v_discount_pct / 100.00)), 2);
    END IF;

    RETURN ROUND(v_base_fare, 2);
END;
$$;

-- -----------------------------------------------------------------------------
-- Audit Triggers: TransportRoutes & FareRules (INSERT / UPDATE / DELETE)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION trg_audit_transport_routes()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
        VALUES (
            'TransportRoutes',
            NEW.route_id,
            'INSERT',
            CURRENT_USER,
            NULL,
            json_build_object(
                'route_id', NEW.route_id,
                'mode_id', NEW.mode_id,
                'route_code', NEW.route_code,
                'is_active', NEW.is_active,
                'effective_from', NEW.effective_from
            )::TEXT
        );
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
        VALUES (
            'TransportRoutes',
            NEW.route_id,
            'UPDATE',
            CURRENT_USER,
            json_build_object(
                'route_name', OLD.route_name,
                'is_active', OLD.is_active,
                'effective_to', OLD.effective_to
            )::TEXT,
            json_build_object(
                'route_name', NEW.route_name,
                'is_active', NEW.is_active,
                'effective_to', NEW.effective_to
            )::TEXT
        );
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
        VALUES (
            'TransportRoutes',
            OLD.route_id,
            'DELETE',
            CURRENT_USER,
            json_build_object(
                'route_id', OLD.route_id,
                'mode_id', OLD.mode_id,
                'route_code', OLD.route_code
            )::TEXT,
            NULL
        );
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS audit_transport_routes ON TransportRoutes;
CREATE TRIGGER audit_transport_routes
AFTER INSERT OR UPDATE OR DELETE ON TransportRoutes
FOR EACH ROW EXECUTE FUNCTION trg_audit_transport_routes();

CREATE OR REPLACE FUNCTION trg_audit_fare_rules()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
        VALUES (
            'FareRules',
            NEW.fare_rule_id,
            'INSERT',
            CURRENT_USER,
            NULL,
            json_build_object(
                'fare_rule_id', NEW.fare_rule_id,
                'mode_id', NEW.mode_id,
                'rider_category', NEW.rider_category,
                'base_fare_inr', NEW.base_fare_inr,
                'smart_card_discount_pct', NEW.smart_card_discount_pct,
                'effective_from', NEW.effective_from
            )::TEXT
        );
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
        VALUES (
            'FareRules',
            NEW.fare_rule_id,
            'UPDATE',
            CURRENT_USER,
            json_build_object(
                'base_fare_inr', OLD.base_fare_inr,
                'smart_card_discount_pct', OLD.smart_card_discount_pct,
                'effective_to', OLD.effective_to
            )::TEXT,
            json_build_object(
                'base_fare_inr', NEW.base_fare_inr,
                'smart_card_discount_pct', NEW.smart_card_discount_pct,
                'effective_to', NEW.effective_to
            )::TEXT
        );
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
        VALUES (
            'FareRules',
            OLD.fare_rule_id,
            'DELETE',
            CURRENT_USER,
            json_build_object(
                'fare_rule_id', OLD.fare_rule_id,
                'mode_id', OLD.mode_id,
                'base_fare_inr', OLD.base_fare_inr
            )::TEXT,
            NULL
        );
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS audit_fare_rules ON FareRules;
CREATE TRIGGER audit_fare_rules
AFTER INSERT OR UPDATE OR DELETE ON FareRules
FOR EACH ROW EXECUTE FUNCTION trg_audit_fare_rules();
