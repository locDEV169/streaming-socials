-- Phase 1 PostgreSQL control plane for Social Trend Intelligence.
-- Configuration/seed contents are immutable; the activation pointer is mutable.

BEGIN;

CREATE SCHEMA IF NOT EXISTS sti_control;
REVOKE ALL ON SCHEMA sti_control FROM PUBLIC;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        EXECUTE 'REVOKE ALL ON SCHEMA sti_control FROM anon';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        EXECUTE 'REVOKE ALL ON SCHEMA sti_control FROM authenticated';
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        EXECUTE 'GRANT USAGE ON SCHEMA sti_control TO service_role';
    END IF;
END;
$$;

CREATE FUNCTION sti_control.touch_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE FUNCTION sti_control.reject_immutable_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION '% rows are immutable; create a new version instead', TG_TABLE_NAME
        USING ERRCODE = '55000';
END;
$$;

CREATE FUNCTION sti_control.reject_used_seed_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    target_seed_set_ids UUID[];
BEGIN
    IF TG_OP = 'INSERT' THEN
        target_seed_set_ids := ARRAY[NEW.seed_set_id];
    ELSIF TG_OP = 'DELETE' THEN
        target_seed_set_ids := ARRAY[OLD.seed_set_id];
    ELSE
        target_seed_set_ids := ARRAY[OLD.seed_set_id, NEW.seed_set_id];
    END IF;

    -- Serialize seed edits with source-config activation so a used version
    -- cannot receive a concurrent term change.
    PERFORM 1
    FROM sti_control.seed_sets ss
    WHERE ss.seed_set_id = ANY(target_seed_set_ids)
    ORDER BY ss.seed_set_id
    FOR UPDATE;

    IF EXISTS (
        SELECT 1
        FROM sti_control.source_configs sc
        WHERE sc.seed_set_id = ANY(target_seed_set_ids)
    ) THEN
        RAISE EXCEPTION 'a referenced seed set cannot be changed; create a new seed-set version'
            USING ERRCODE = '55000';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION sti_control.guard_run_state_transition()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.execution_status = NEW.execution_status THEN
        IF OLD.execution_status IN ('SUCCESS', 'PARTIAL', 'FAILED', 'CANCELLED')
            AND (OLD.result_state, OLD.completeness_state, OLD.is_truncated, OLD.started_at, OLD.finished_at)
                IS DISTINCT FROM
                (NEW.result_state, NEW.completeness_state, NEW.is_truncated, NEW.started_at, NEW.finished_at) THEN
            RAISE EXCEPTION 'terminal run state and result metadata are immutable';
        END IF;
        RETURN NEW;
    END IF;

    IF OLD.execution_status = 'QUEUED'
        AND NEW.execution_status IN ('RUNNING', 'FAILED', 'CANCELLED') THEN
        RETURN NEW;
    END IF;

    IF OLD.execution_status = 'RUNNING'
        AND NEW.execution_status IN ('SUCCESS', 'PARTIAL', 'FAILED', 'CANCELLED') THEN
        RETURN NEW;
    END IF;

    RAISE EXCEPTION 'invalid collection run state transition: % -> %', OLD.execution_status, NEW.execution_status
        USING ERRCODE = '55000';
END;
$$;

CREATE TABLE sti_control.sources (
    source_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform TEXT NOT NULL CHECK (platform IN ('instagram', 'tiktok')),
    provider TEXT NOT NULL CHECK (length(btrim(provider)) > 0),
    source_name TEXT NOT NULL CHECK (length(btrim(source_name)) > 0),
    source_type TEXT NOT NULL CHECK (length(btrim(source_type)) > 0),
    mode TEXT NOT NULL CHECK (length(btrim(mode)) > 0),
    actor_id TEXT,
    is_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT sources_provider_name_mode_uq UNIQUE (provider, source_name, mode)
);

CREATE TRIGGER sources_touch_updated_at
BEFORE UPDATE ON sti_control.sources
FOR EACH ROW EXECUTE FUNCTION sti_control.touch_updated_at();

CREATE TABLE sti_control.seed_sets (
    seed_set_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    platform TEXT NOT NULL CHECK (platform IN ('instagram', 'tiktok')),
    market_scope TEXT NOT NULL CHECK (market_scope IN ('GLOBAL', 'VN', 'VN_DISCOVERY')),
    name TEXT NOT NULL CHECK (length(btrim(name)) > 0),
    version INTEGER NOT NULL CHECK (version > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT seed_sets_name_version_uq UNIQUE (platform, market_scope, name, version),
    CONSTRAINT seed_sets_id_scope_uq UNIQUE (seed_set_id, platform, market_scope)
);

CREATE TABLE sti_control.seed_terms (
    seed_term_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    seed_set_id UUID NOT NULL REFERENCES sti_control.seed_sets(seed_set_id) ON DELETE RESTRICT,
    term TEXT NOT NULL CHECK (length(btrim(term)) > 0),
    normalized_term TEXT NOT NULL CHECK (length(btrim(normalized_term)) > 0),
    language TEXT NOT NULL DEFAULT 'und' CHECK (length(btrim(language)) > 0),
    category TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT seed_terms_set_normalized_language_uq
        UNIQUE (seed_set_id, normalized_term, language)
);

CREATE TRIGGER seed_sets_reject_update_delete
BEFORE UPDATE OR DELETE ON sti_control.seed_sets
FOR EACH ROW EXECUTE FUNCTION sti_control.reject_immutable_mutation();

CREATE TRIGGER seed_terms_reject_used_mutation
BEFORE INSERT OR UPDATE OR DELETE ON sti_control.seed_terms
FOR EACH ROW EXECUTE FUNCTION sti_control.reject_used_seed_mutation();

CREATE TABLE sti_control.source_configs (
    source_config_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_id UUID NOT NULL REFERENCES sti_control.sources(source_id) ON DELETE RESTRICT,
    config_version INTEGER NOT NULL CHECK (config_version > 0),
    market_scope TEXT NOT NULL CHECK (market_scope IN ('GLOBAL', 'VN', 'VN_DISCOVERY')),
    actor_version TEXT,
    schedule_cron TEXT NOT NULL CHECK (length(btrim(schedule_cron)) > 0),
    schedule_timezone TEXT NOT NULL CHECK (length(btrim(schedule_timezone)) > 0),
    primary_item_limit INTEGER CHECK (primary_item_limit IS NULL OR primary_item_limit > 0),
    provider_options JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(provider_options) = 'object'),
    enrichment_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    enrichment_limits JSONB NOT NULL DEFAULT '{}'::jsonb
        CHECK (jsonb_typeof(enrichment_limits) = 'object'),
    seed_set_id UUID REFERENCES sti_control.seed_sets(seed_set_id) ON DELETE RESTRICT,
    config_fingerprint TEXT NOT NULL CHECK (length(btrim(config_fingerprint)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT source_configs_source_market_version_uq
        UNIQUE (source_id, market_scope, config_version),
    CONSTRAINT source_configs_activation_scope_uq
        UNIQUE (source_config_id, source_id, market_scope)
);

CREATE TRIGGER source_configs_reject_update_delete
BEFORE UPDATE OR DELETE ON sti_control.source_configs
FOR EACH ROW EXECUTE FUNCTION sti_control.reject_immutable_mutation();

CREATE FUNCTION sti_control.validate_source_config_seed_scope()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    source_platform TEXT;
    seed_platform TEXT;
    seed_market_scope TEXT;
BEGIN
    IF NEW.seed_set_id IS NULL THEN
        RETURN NEW;
    END IF;

    SELECT platform INTO source_platform
    FROM sti_control.sources
    WHERE source_id = NEW.source_id;

    SELECT platform, market_scope INTO seed_platform, seed_market_scope
    FROM sti_control.seed_sets
    WHERE seed_set_id = NEW.seed_set_id
    FOR UPDATE;

    IF source_platform IS DISTINCT FROM seed_platform OR NEW.market_scope IS DISTINCT FROM seed_market_scope THEN
        RAISE EXCEPTION 'seed set platform/market must match its source config';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER source_configs_validate_seed_scope
BEFORE INSERT ON sti_control.source_configs
FOR EACH ROW EXECUTE FUNCTION sti_control.validate_source_config_seed_scope();

-- Mutable pointer to the currently scheduled config. Config rows themselves remain immutable.
CREATE TABLE sti_control.active_source_configs (
    source_id UUID NOT NULL,
    market_scope TEXT NOT NULL CHECK (market_scope IN ('GLOBAL', 'VN', 'VN_DISCOVERY')),
    source_config_id UUID NOT NULL,
    activated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_id, market_scope),
    CONSTRAINT active_source_configs_config_scope_fk
        FOREIGN KEY (source_config_id, source_id, market_scope)
        REFERENCES sti_control.source_configs(source_config_id, source_id, market_scope)
        ON DELETE RESTRICT
);

CREATE TABLE sti_control.collection_runs (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    logical_run_key UUID NOT NULL,
    attempt_no INTEGER NOT NULL DEFAULT 1 CHECK (attempt_no > 0),
    parent_run_id UUID,
    source_config_id UUID NOT NULL REFERENCES sti_control.source_configs(source_config_id) ON DELETE RESTRICT,
    run_kind TEXT NOT NULL CHECK (run_kind IN ('COLLECTION', 'ENRICHMENT')),
    scheduled_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    window_start TIMESTAMPTZ,
    window_end TIMESTAMPTZ,
    execution_status TEXT NOT NULL DEFAULT 'QUEUED'
        CHECK (execution_status IN ('QUEUED', 'RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED', 'CANCELLED')),
    result_state TEXT NOT NULL DEFAULT 'NOT_EVALUATED'
        CHECK (result_state IN ('NOT_EVALUATED', 'HAS_DATA', 'EMPTY')),
    completeness_state TEXT NOT NULL DEFAULT 'UNKNOWN'
        CHECK (completeness_state IN ('UNKNOWN', 'COMPLETE', 'PARTIAL')),
    is_truncated BOOLEAN NOT NULL DEFAULT FALSE,
    provider_run_id TEXT,
    dataset_id TEXT,
    config_fingerprint TEXT NOT NULL CHECK (length(btrim(config_fingerprint)) > 0),
    items_fetched BIGINT CHECK (items_fetched IS NULL OR items_fetched >= 0),
    items_written BIGINT CHECK (items_written IS NULL OR items_written >= 0),
    cost_estimate NUMERIC(12, 6) CHECK (cost_estimate IS NULL OR cost_estimate >= 0),
    cost_actual NUMERIC(12, 6) CHECK (cost_actual IS NULL OR cost_actual >= 0),
    currency CHAR(3),
    schema_version TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT collection_runs_logical_attempt_uq UNIQUE (logical_run_key, attempt_no),
    CONSTRAINT collection_runs_id_config_uq UNIQUE (run_id, source_config_id),
    CONSTRAINT collection_runs_parent_not_self_ck CHECK (parent_run_id IS NULL OR parent_run_id <> run_id),
    CONSTRAINT collection_runs_parent_kind_ck CHECK (
        (run_kind = 'COLLECTION' AND parent_run_id IS NULL)
        OR (run_kind = 'ENRICHMENT' AND parent_run_id IS NOT NULL)
    ),
    CONSTRAINT collection_runs_parent_same_config_fk
        FOREIGN KEY (parent_run_id, source_config_id)
        REFERENCES sti_control.collection_runs(run_id, source_config_id)
        ON DELETE RESTRICT,
    CONSTRAINT collection_runs_window_ck
        CHECK (window_start IS NULL OR window_end IS NULL OR window_end >= window_start),
    CONSTRAINT collection_runs_time_order_ck
        CHECK (started_at IS NULL OR finished_at IS NULL OR finished_at >= started_at),
    CONSTRAINT collection_runs_currency_ck
        CHECK (currency IS NULL OR currency ~ '^[A-Z]{3}$'),
    CONSTRAINT collection_runs_cost_currency_ck
        CHECK ((cost_estimate IS NULL AND cost_actual IS NULL) OR currency IS NOT NULL),
    CONSTRAINT collection_runs_truncation_ck
        CHECK (NOT is_truncated OR completeness_state = 'PARTIAL'),
    CONSTRAINT collection_runs_state_shape_ck CHECK (
        (execution_status = 'QUEUED' AND started_at IS NULL AND finished_at IS NULL
            AND result_state = 'NOT_EVALUATED' AND completeness_state = 'UNKNOWN')
        OR (execution_status = 'RUNNING' AND started_at IS NOT NULL AND finished_at IS NULL
            AND result_state = 'NOT_EVALUATED')
        OR (execution_status = 'SUCCESS' AND started_at IS NOT NULL AND finished_at IS NOT NULL
            AND result_state IN ('HAS_DATA', 'EMPTY'))
        OR (execution_status = 'PARTIAL' AND started_at IS NOT NULL AND finished_at IS NOT NULL
            AND result_state = 'HAS_DATA' AND completeness_state = 'PARTIAL')
        OR (execution_status IN ('FAILED', 'CANCELLED') AND finished_at IS NOT NULL
            AND result_state = 'NOT_EVALUATED')
    )
);

CREATE TABLE sti_control.collection_errors (
    error_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES sti_control.collection_runs(run_id) ON DELETE RESTRICT,
    stage TEXT NOT NULL CHECK (length(btrim(stage)) > 0),
    error_code TEXT NOT NULL CHECK (length(btrim(error_code)) > 0),
    message_redacted TEXT NOT NULL,
    stage_attempt_no INTEGER NOT NULL DEFAULT 1 CHECK (stage_attempt_no > 0),
    is_retryable BOOLEAN NOT NULL DEFAULT FALSE,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER collection_runs_guard_state_transition
BEFORE UPDATE OF execution_status, result_state, completeness_state, is_truncated, started_at, finished_at
ON sti_control.collection_runs
FOR EACH ROW EXECUTE FUNCTION sti_control.guard_run_state_transition();

CREATE TABLE sti_control.object_manifests (
    manifest_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES sti_control.collection_runs(run_id) ON DELETE RESTRICT,
    object_key TEXT NOT NULL UNIQUE CHECK (length(btrim(object_key)) > 0),
    format TEXT NOT NULL CHECK (format IN ('JSON', 'JSONL')),
    schema_version TEXT NOT NULL CHECK (length(btrim(schema_version)) > 0),
    checksum_sha256 TEXT NOT NULL CHECK (checksum_sha256 ~ '^[0-9a-fA-F]{64}$'),
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    item_count BIGINT NOT NULL CHECK (item_count >= 0),
    stored_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    deleted_at TIMESTAMPTZ,
    delete_error TEXT,
    cleanup_attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (cleanup_attempt_count >= 0),
    CONSTRAINT object_manifests_expiry_ck CHECK (expires_at >= stored_at)
);

CREATE INDEX collection_runs_config_schedule_idx
    ON sti_control.collection_runs (source_config_id, scheduled_at DESC);
CREATE INDEX collection_runs_parent_idx
    ON sti_control.collection_runs (parent_run_id) WHERE parent_run_id IS NOT NULL;
CREATE INDEX collection_runs_active_idx
    ON sti_control.collection_runs (scheduled_at)
    WHERE execution_status IN ('QUEUED', 'RUNNING');
CREATE UNIQUE INDEX collection_runs_one_active_attempt_uq
    ON sti_control.collection_runs (logical_run_key)
    WHERE execution_status IN ('QUEUED', 'RUNNING');
CREATE INDEX collection_errors_run_occurred_idx
    ON sti_control.collection_errors (run_id, occurred_at DESC);
CREATE INDEX collection_errors_run_stage_attempt_idx
    ON sti_control.collection_errors (run_id, stage, stage_attempt_no);
CREATE INDEX object_manifests_expiry_idx
    ON sti_control.object_manifests (expires_at) WHERE deleted_at IS NULL;
CREATE INDEX object_manifests_run_idx
    ON sti_control.object_manifests (run_id);

-- Internal operational tables are not exposed to anon/authenticated API roles.
ALTER TABLE sti_control.sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.seed_sets ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.seed_terms ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.source_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.active_source_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.collection_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.collection_errors ENABLE ROW LEVEL SECURITY;
ALTER TABLE sti_control.object_manifests ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA sti_control TO service_role';
        EXECUTE 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA sti_control TO service_role';
    END IF;
END;
$$;

COMMIT;
