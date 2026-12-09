-- Destructive rollback for local/empty environments only.
-- This drops all control-plane tables and their data. Export anything needed first.
-- The default RESTRICT behavior refuses to drop any object with dependencies
-- outside this schema.
DROP TABLE IF EXISTS sti_control.object_manifests;
DROP TABLE IF EXISTS sti_control.collection_errors;
DROP TABLE IF EXISTS sti_control.collection_runs;
DROP TABLE IF EXISTS sti_control.active_source_configs;
DROP TABLE IF EXISTS sti_control.source_configs;
DROP TABLE IF EXISTS sti_control.seed_terms;
DROP TABLE IF EXISTS sti_control.seed_sets;
DROP TABLE IF EXISTS sti_control.sources;
DROP FUNCTION IF EXISTS sti_control.validate_source_config_seed_scope();
DROP FUNCTION IF EXISTS sti_control.guard_run_state_transition();
DROP FUNCTION IF EXISTS sti_control.reject_used_seed_mutation();
DROP FUNCTION IF EXISTS sti_control.reject_immutable_mutation();
DROP FUNCTION IF EXISTS sti_control.touch_updated_at();
DROP SCHEMA sti_control;
