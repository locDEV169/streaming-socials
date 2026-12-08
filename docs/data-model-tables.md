# Social Trend Intelligence - Data Model Tables

This is the logical schema for Instagram/TikTok x Global/Vietnam and bounded enrichment. It is not an implemented schema or migration. Provider-specific fields, stable IDs, and caps must be verified against fixtures before live use.
**Diagram:** [Open the Draw.io data model](../architecture/data-model.drawio).

## Storage boundaries

| Layer | Store | Owns |
|---|---|---|
| Control plane | Supabase PostgreSQL | Source/config registry, seed versions, run state, errors, object manifests |
| Bronze | Supabase Storage S3 bucket `sti-bronze` | Immutable raw provider JSON/JSONL and manifest object; raw TTL is 7 days |
| Silver | Supabase Analytics Bucket / Iceberg target | Normalized observations and public enrichment facts; API detail/evidence queries |
| Gold | Supabase Analytics Bucket / Iceberg target | Historical trend snapshots, scores, relationships, candidates, AI insights; API summaries/rankings |
| Transform/query | Trino | Reads/writes Iceberg; not a database or storage layer |

The Analytics Bucket + Trino integration remains gated by ticket STI-104A. PostgreSQL Gold serving projection remains undecided (DEC-04). Do not put raw payloads or authoritative trend history in PostgreSQL. Consumers/UI query normalized Silver and derived Gold through the serving API; they do not read Bronze raw objects by default.

## 1. PostgreSQL control-plane tables

### `sources`

Grain: one provider integration and source mode. Columns: `source_id UUID PK`, `platform TEXT`, `provider TEXT`, `source_name TEXT`, `source_type TEXT`, `mode TEXT`, `actor_id TEXT NULL`, `actor_version TEXT NULL`, `is_enabled BOOLEAN`, `created_at TIMESTAMPTZ`, `updated_at TIMESTAMPTZ`. Unique `(provider, source_name, mode)`. Yugenox and Dami are separate sources.

### `source_configs`

Grain: one immutable config version per source and market. Columns: `source_config_id UUID PK`, `source_id UUID FK`, `config_version INT`, `market_scope TEXT`, `schedule_cron TEXT`, `schedule_timezone TEXT`, `primary_item_limit INT NULL`, `enrichment_enabled BOOLEAN`, `enrichment_limits JSONB`, `seed_set_id UUID NULL`, `config_fingerprint TEXT`, `valid_from TIMESTAMPTZ`, `valid_to TIMESTAMPTZ NULL`, `created_at TIMESTAMPTZ`. Unique `(source_id, market_scope, config_version)`. The flag is per source/market. A setting change creates a new row/version; never mutate a config referenced by a run. Every run records `source_config_id` and fingerprint. Store secret references only, never token values.

### `seed_sets` and `seed_terms`

`seed_sets`: one immutable named version. Columns `seed_set_id UUID PK`, `name TEXT`, `version INT`, `is_active BOOLEAN`, `created_at TIMESTAMPTZ`; unique `(name, version)`.

`seed_terms`: one query term within a set. Columns `seed_term_id UUID PK`, `seed_set_id UUID FK`, `term TEXT`, `normalized_term TEXT`, `language TEXT`, `category TEXT`, `is_active BOOLEAN`; unique `(seed_set_id, normalized_term, language)`. A used seed version is never edited; create a new version.

### `collection_runs`

Grain: one primary collection, enrichment child, or AI batch. Columns: `run_id UUID PK`, `parent_run_id UUID NULL FK collection_runs`, `source_config_id UUID FK`, `run_kind TEXT` (`COLLECTION`, `ENRICHMENT`, `AI_ANALYST`), `scheduled_at TIMESTAMPTZ`, `started_at TIMESTAMPTZ NULL`, `finished_at TIMESTAMPTZ NULL`, `window_start TIMESTAMPTZ NULL`, `window_end TIMESTAMPTZ NULL`, `execution_status TEXT` (`QUEUED`, `RUNNING`, `SUCCESS`, `PARTIAL`, `FAILED`, `CANCELLED`), `result_state TEXT` (`NOT_EVALUATED`, `HAS_DATA`, `EMPTY`), `completeness_state TEXT` (`UNKNOWN`, `COMPLETE`, `PARTIAL`), `is_truncated BOOLEAN`, `provider_run_id TEXT NULL`, `dataset_id TEXT NULL`, `config_fingerprint TEXT`, `items_fetched BIGINT NULL`, `items_written BIGINT NULL`, `cost_estimate NUMERIC(12,6) NULL`, `cost_actual NUMERIC(12,6) NULL`, `currency CHAR(3) NULL`, `schema_version TEXT NULL`. Index `(source_config_id, scheduled_at DESC)` and `(parent_run_id)`. `execution_status` describes execution, `result_state` describes whether records were returned, and completeness/truncation describe coverage. A successful zero-row run has `EMPTY`; a failed run normally has `NOT_EVALUATED`; a partial run may have `HAS_DATA` and `PARTIAL` completeness.

### `collection_errors` and `object_manifests`

`collection_errors`: one row per stage error/attempt. Columns `error_id UUID PK`, `run_id UUID FK`, `stage TEXT`, `error_code TEXT`, `message_redacted TEXT`, `attempt INT`, `is_retryable BOOLEAN`, `occurred_at TIMESTAMPTZ`. Redact secrets and sensitive payloads.

`object_manifests`: one row per Bronze object. Columns `manifest_id UUID PK`, `run_id UUID FK`, `object_key TEXT UNIQUE`, `format TEXT`, `schema_version TEXT`, `checksum_sha256 TEXT`, `byte_size BIGINT`, `item_count BIGINT`, `stored_at TIMESTAMPTZ`, `expires_at TIMESTAMPTZ`, `deleted_at TIMESTAMPTZ NULL`, `delete_error TEXT NULL`. Supports replay and auditable 7-day cleanup without copying raw data into PostgreSQL.

## 2. Silver Iceberg tables - source facts

Every fact carries `platform`, `market_scope`, `source_id`, `source_type`, `run_id`, `collected_at`, and its raw object/record reference where available. Use append-only observations and snapshots; preserve missing values as NULL.

### `trend_observations`

Grain: one provider-returned trend/search item per source run/window. Columns: `observation_id` (deterministic ID), `source_id`, `run_id`, `platform`, `market_scope`, `market_confidence`, `source_type`, `mode`, `source_item_key NULL`, `identity_method`, `identity_algorithm_version`, `seed_term_id NULL`, `seed_set_id NULL`, `source_rank NULL`, `display_name`, `normalized_name`, `hashtag NULL`, `category NULL`, `reported_count NULL`, `count_unit NULL`, `metrics NULL`, `observed_at NULL`, `collected_at`, `raw_object_key`, `raw_record_index NULL`, `schema_version`. Identity recommendation: use provider item ID when documented and present. Otherwise use only documented stable provider fields and version the key algorithm. If stable cross-run fields are unavailable, set a run-scoped key from `source_id + run_id + raw_record_index/payload_hash` and do not deduplicate longitudinally. Never use rank, display name or caption alone as a cross-run ID. Confirm fields using provider fixtures.

### `content_items` and `content_metric_snapshots`

`content_items`: one public post/Reel/video identity per platform, independent of which source discovered it. Columns `content_id`, `platform`, `external_content_id NULL`, `identity_method`, `identity_algorithm_version`, `content_type`, `canonical_url NULL`, `creator_id NULL`, `caption_text NULL`, `language NULL`, `published_at NULL`, `first_seen_at`, `last_seen_at`. Logical unique `(platform, external_content_id)` when a stable external ID exists. If absent, use normalized canonical URL only after fixtures prove it is stable and unique. If neither is reliable, use a run-scoped raw-record key and do not claim cross-run identity. `source_id` and `market_scope` do not belong on this identity table.

`content_sightings`: one occurrence of a content item returned by a source/run/query. Columns `sighting_id` (deterministic from content/source/run/seed-or-query/raw-record identity), `content_id`, `source_id`, `run_id`, `source_config_id`, `platform`, `market_scope`, `source_type`, `seed_set_id NULL`, `seed_term_id NULL`, `source_rank NULL`, `returned_position NULL`, `observed_at NULL`, `collected_at`, `raw_object_key`, `raw_record_index NULL`. This bridge preserves multiple sources, markets and seed terms for a deduplicated content item. Keep one sighting per distinct source/run/seed attribution; never collapse sightings just because `content_id` matches.

`content_metric_snapshots`: one content/source/run/market/capture-time observation. Columns `metric_snapshot_id`, `content_id`, `source_id`, `run_id`, `market_scope`, `views NULL`, `likes NULL`, `comments NULL`, `shares NULL`, `saves NULL`, `captured_at`, `collected_at`. Logical key `(content_id, source_id, run_id, market_scope, captured_at)`. Do not overwrite the identity row with changing metrics or compare raw counts across platforms as equivalent measures.

### `creators` and `creator_metric_snapshots`

`creators`: one public creator per platform. Columns `creator_id`, `platform`, `external_creator_id`, `username NULL`, `profile_url NULL`, `is_verified NULL`, `first_seen_at`, `last_seen_at`; logical unique `(platform, external_creator_id)`.

`creator_metric_snapshots`: one creator/source/run/market/capture-time observation. Columns `creator_metric_snapshot_id`, `creator_id`, `source_id`, `run_id`, `market_scope`, `followers NULL`, `following NULL`, `public_content_count NULL`, `captured_at`. Never infer that two platform accounts are the same person.

### `hashtags`, `content_hashtags`, `sounds`, `content_sounds`

`hashtags`: one normalized tag per platform; columns `hashtag_id`, `platform`, `display_tag`, `normalized_tag`, `language NULL`, `first_seen_at`; unique `(platform, normalized_tag)`.

`content_hashtags`: many-to-many bridge; grain `(content_id, hashtag_id, source_id, run_id)`, plus `position NULL`, `observed_at`.

`sounds`: one sound identity per platform; columns `sound_id`, `platform`, `external_sound_id NULL`, `title NULL`, `artist NULL`, `canonical_url NULL`, `first_seen_at`, `last_seen_at`. Use platform + external ID as key when supported; otherwise defer canonical sound identity.

`content_sounds`: bridge grain `(content_id, sound_id, source_id, run_id)`, plus `is_original NULL`, `observed_at`.

### `trend_content_evidence`

Links a trend observation to a selected content sighting used as evidence. Grain `(observation_id, content_sighting_id)`; columns `observation_id`, `content_sighting_id`, `source_id`, `market_scope`, `evidence_type`, `selection_rank NULL`, `match_method`, `confidence NULL`, `collected_at`. The sighting preserves query/seed/source context; content identity stays deduplicated separately.

### `data_quarantine`

One invalid record/rule occurrence. Columns `quarantine_id`, `run_id`, `source_id`, `raw_object_key`, `raw_record_index NULL`, `rule_id`, `severity`, `error_detail_redacted`, `created_at`, `resolution_status`. Keep the raw Bronze object; quarantine metadata must point back to it.

## 3. Gold Iceberg tables - derived intelligence

### `trend_entities` and `trend_aliases`

`trend_entities`: one canonical topic, columns `trend_id`, `canonical_name`, `category NULL`, `language NULL`, `created_at`, `updated_at`.

`trend_aliases`: one alias mapping, columns `alias_id`, `trend_id`, `platform`, `normalized_alias`, `display_alias`, `match_method`, `confidence`, `evidence_observation_id`, `algorithm_version`. Do not merge solely on spelling; keep uncertain candidates separate.

### `trend_members`

Bridge between canonical trend and evidence, grain `(trend_id, evidence_type, evidence_id, algorithm_version)`. Columns `trend_id`, `evidence_type`, `evidence_id`, `membership_confidence NULL`, `match_method`, `algorithm_version`, `observed_at`. Evidence can reference a trend observation, content item, hashtag, or sound.

### `trend_snapshots`

Grain: trend/entity x source_id x platform x market x source type x observation window. Columns `trend_snapshot_id`, `trend_id NULL`, `source_observation_id NULL`, `platform`, `market_scope`, `source_id`, `source_type`, `window_start`, `window_end`, `observation_count`, `content_count`, `creator_count`, `source_rank NULL`, `popularity_score NULL`, `growth_score NULL`, `lifecycle_stage NULL`, `score_components`, `source_confidence`, `transform_version`, `created_at`. Keep a source observation reference for unmatched trends. Logical uniqueness includes source and window so providers/daily snapshots do not merge. Growth/lifecycle remain unavailable until sufficient comparable history exists.

### `trend_relationships`, `opportunity_candidates`, `ai_insights`

`trend_relationships`: one relationship between trend entities. Columns `relationship_id`, `from_trend_id`, `to_trend_id`, `relationship_type`, `platform_scope`, `market_scope`, `match_method`, `confidence`, `evidence_ids`, `algorithm_version`, `observed_at`.

`opportunity_candidates`: one Global-to-Vietnam candidate/window. Columns `candidate_id`, `global_trend_id`, `vn_trend_id NULL`, `target_market`, `window_start`, `window_end`, `candidate_status`, `score_components`, `evidence_ids`, `transform_version`, `created_at`. Distinguish not observed from no data/source failure.

`ai_insights`: one insight type/trend/market/window/model/prompt version. Columns `insight_id`, `trend_id NULL`, `platform`, `market_scope`, `insight_type`, `window_start`, `window_end`, `provider`, `model`, `prompt_version`, `evidence_ids`, `confidence NULL`, `status`, `result_json`, `generated_at`, `run_id`. No evidence returns `insufficient_data`; AI is separate from enrichment and off by default.

## 4. Lineage and decisions still needed

Lineage path: Gold snapshot/insight -> Silver evidence/sighting -> Bronze object -> provider run/config/version. `source_id` is the foreign key used to join all provider/source modes to the unified `sources` registry; it does not merge distinct providers into one source identity. Every provider integration/mode (including Yugenox and Dami) has its own row. Do not drop `run_id`, source, platform, market, source type, observation/capture time, raw pointer, schema version or transform/prompt version as data moves downstream.

- Bronze is the only layer that stores unmodified provider payloads, with a 7-day TTL. Silver stores normalized source facts and bounded enrichment for UI detail/evidence; Gold stores derived snapshots, scores, rankings and analyst outputs for UI summaries. API consumers use Silver/Gold, not raw Bronze. Silver, Gold, content evidence and AI retention remain unspecified; do not apply the Bronze TTL to analytical history without a separate decision. Keep manifest/checksum/run lineage after raw expiry, but do not promise replay from expired objects.
- Suggested enrichment caps in the spec (top 10 trends, 3 public content items each, 20 creators/run) are guardrails, not confirmed provider capabilities/pricing.
- TikTok provider modes, exact output fields and geo-scope are not selected. Keep unsupported values nullable/deferred until fixtures are reviewed.
- `market_confidence` has no defined scale yet. Do not invent one.
- Supabase Analytics Bucket + Trino compatibility must pass STI-104A before Silver/Gold implementation. Phase 4 serving through Trino vs PostgreSQL projection remains undecided.
- The repository contains documentation only: no migrations, DDL, Airflow DAGs, or application tables are implemented. Convert these logical definitions into migrations/Iceberg DDL after source fixtures and the compatibility spike.
