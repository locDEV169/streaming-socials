"""Local end-to-end verification script using tests/fixtures/yugenox_global.json (Phase 2 + Phase 3)."""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
from datetime import UTC, datetime
from decimal import Decimal

from src.sti.adapters import ApifyActorFetcher, YugenoxInstagramTrendsAdapter
from src.sti.contracts.control_plane import (
    CanonicalRunContract,
    CollectionMode,
    CompletenessState,
    ExecutionStatus,
    MarketConfidence,
    MarketScope,
    ObservationWindow,
    Platform,
    ResultState,
    SourceType,
)
from src.sti.enrichment.sampler import select_top_trends
from src.sti.gold.growth import score_growth_and_lifecycle
from src.sti.gold.scoring import score_popularity_cohort
from src.sti.gold.snapshots import build_trend_snapshot
from src.sti.intelligence.ai_insights import build_ai_insight
from src.sti.intelligence.alerts import create_alert, filter_unsent_alerts
from src.sti.intelligence.opportunities import build_opportunity_candidate
from src.sti.normalization.records import normalize_observation_record
from src.sti.normalization.taxonomy import build_alias_record, build_trend_entity
from src.sti.quality.validator import evaluate_batch_quality

FIXTURE_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "tests"
    / "fixtures"
    / "yugenox_global.json"
)


def _load_dotenv(env_path: pathlib.Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Phase 2 + Phase 3 pipeline locally.")
    parser.add_argument("--live", action="store_true", help="Fetch 3 live items from Apify instead of fixture.")
    parser.add_argument("--write-trino", action="store_true", help="MERGE INTO Silver & Gold tables in local Trino.")
    args = parser.parse_args()

    adapter = YugenoxInstagramTrendsAdapter()
    if args.live:
        _load_dotenv(FIXTURE_PATH.parent.parent.parent / ".env")
        token = os.getenv("APIFY_API_TOKEN", "").strip()
        if not token:
            raise RuntimeError("Missing APIFY_API_TOKEN in .env")
        print("[LIVE] Fetching 3 items from yugenox/instagram-trends-scraper...")
        raw_items = ApifyActorFetcher(token).fetch(
            "yugenox/instagram-trends-scraper", {"resultsLimit": 3}
        )
        fetched = adapter.parse_items(raw_items, primary_item_limit=3)
    else:
        raw_items = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        fetched = adapter.parse_items(raw_items)

    now = datetime(2026, 12, 17, 6, 0, 0, tzinfo=UTC)
    run_contract = CanonicalRunContract(
        run_id="local-run-001",
        logical_run_key="ig-global-2026-12-17",
        attempt_no=1,
        source_id="yugenox_ig_global",
        source_config_id="cfg-ig-global-v1",
        platform=Platform.INSTAGRAM,
        market_scope=MarketScope.GLOBAL,
        source_type=SourceType.TREND_FEED,
        market_confidence=MarketConfidence.HIGH,
        mode=CollectionMode.PRIMARY,
        execution_status=ExecutionStatus.SUCCEEDED,
        result_state=ResultState.HAS_DATA,
        completeness_state=CompletenessState.COMPLETE,
        scheduled_at_utc=now,
        observation_window=ObservationWindow(
            start_utc=datetime(2026, 12, 16, 6, 0, 0, tzinfo=UTC),
            end_utc=now,
        ),
        config_fingerprint="sha256:local-demo",
        schema_version="1.0.0",
        provider="apify",
        actor_version="1.0.0",
    )

    # STI-201: Normalize
    normalized = [
        normalize_observation_record(
            item, run_contract, snapshot_id="snap-local-1", collected_at_utc=now
        )
        for item in fetched.items
    ]
    print(f"[STI-201] Normalized records: {len(normalized)}")

    # STI-203: Quality & Quarantine
    quality = evaluate_batch_quality(normalized, run_contract)
    print(
        f"[STI-203] Valid: {quality.items_valid}, Quarantined: {quality.items_quarantined}, "
        f"DupRate: {quality.duplicate_rate}, State: {quality.result_state.value}/{quality.completeness_state.value}"
    )

    # STI-204: Taxonomy & Aliases
    entities = [
        build_trend_entity(rec["display_name"] or rec["canonical_tag"], language="en")
        for rec in quality.valid_records
    ]
    aliases = [
        build_alias_record(
            rec["raw_keyword"] or rec["display_name"], "instagram", ent["trend_id"]
        )
        for rec, ent in zip(quality.valid_records, entities)
    ]
    print(f"[STI-204] Entities: {len(entities)}, Aliases: {len(aliases)}")

    # STI-205 + STI-206 + STI-207: Gold Snapshots, Popularity, Growth
    snapshots = [
        build_trend_snapshot(
            trend_id=ent["trend_id"],
            source_id=run_contract.source_id,
            market_scope=run_contract.market_scope.value,
            window_start=run_contract.observation_window.start_utc,
            window_end=run_contract.observation_window.end_utc,
            platform=run_contract.platform.value,
            source_type=run_contract.source_type.value,
            run_ids=[str(run_contract.run_id)],
            observation_count=1,
            content_count=10 - idx,
            source_rank=idx + 1,
        )
        for idx, ent in enumerate(entities)
    ]
    scored = score_popularity_cohort(snapshots)
    scored = score_growth_and_lifecycle(scored)
    print(
        f"[STI-205/206/207] Gold snapshots: {len(scored)}, top popularity: {scored[0]['popularity_score']}, stage: {scored[0]['lifecycle_stage']}"
    )

    # STI-301..306: Intelligence
    top_trends = select_top_trends(quality.valid_records, top_n=2)
    opp = build_opportunity_candidate(
        global_trend_id=entities[0]["trend_id"],
        target_market="VIETNAM",
        window_start=run_contract.observation_window.start_utc,
        window_end=run_contract.observation_window.end_utc,
        vn_trend_id=None,
        vn_source_healthy=True,
        evidence_ids=[quality.valid_records[0]["observation_id"]],
    )
    insight = build_ai_insight(
        trend_id=entities[0]["trend_id"],
        platform="instagram",
        market_scope="GLOBAL",
        insight_type="SUMMARY",
        window_start=run_contract.observation_window.start_utc,
        window_end=run_contract.observation_window.end_utc,
        provider="gemini",
        model="gemini-2.5-flash",
        evidence_ids=[quality.valid_records[0]["observation_id"]],
        run_id=str(run_contract.run_id),
        result_payload={"summary": f"Top trend: {entities[0]['canonical_name']}"},
        confidence=Decimal("0.8500"),
    )
    alert = create_alert(
        alert_type="OPPORTUNITY_DETECTED",
        subject_id=entities[0]["trend_id"],
        window_bucket="2026-12-17",
        severity="INFO",
        message=f"New opportunity: {entities[0]['canonical_name']}",
        evidence_ids=[quality.valid_records[0]["observation_id"]],
    )
    unsent = filter_unsent_alerts([alert], set())
    print(
        f"[STI-301..306] Top: {len(top_trends)}, Opp: {opp['candidate_status']}, Insight: {insight['status']}, Alerts to send: {len(unsent)}"
    )

    if args.write_trino:
        _write_to_trino(quality.valid_records, scored, run_contract)


def _sql_str(val: object) -> str:
    if val is None:
        return "NULL"
    return "'" + str(val).replace("'", "''") + "'"


def _write_to_trino(valid_records: list[dict], gold_snapshots: list[dict], run_contract: CanonicalRunContract) -> None:
    stmts: list[str] = []
    for rec in valid_records:
        obs_ts = f"TIMESTAMP '{rec['observed_at_utc'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        col_ts = f"TIMESTAMP '{rec['collected_at_utc'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        ws_ts = f"TIMESTAMP '{rec['observation_window_start_utc'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        we_ts = f"TIMESTAMP '{rec['observation_window_end_utc'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        stmts.append(
            f"""MERGE INTO iceberg.sti_silver.trend_observations AS t
USING (SELECT {_sql_str(rec['observation_id'])} AS observation_id) AS s
ON (t.observation_id = s.observation_id)
WHEN NOT MATCHED THEN INSERT (
    observation_id, snapshot_id, run_id, source_id, canonical_external_id,
    platform, market_scope, market_confidence, source_type, source_rank,
    raw_keyword, raw_display_name, display_name, canonical_tag,
    observed_at, collected_at, observation_window_start, observation_window_end, schema_version
) VALUES (
    {_sql_str(rec['observation_id'])}, 'snap-local-1', {_sql_str(rec['run_id'])}, {_sql_str(rec['source_id'])}, {_sql_str(rec['canonical_external_id'])},
    {_sql_str(run_contract.platform.value)}, {_sql_str(rec['market_scope'])}, CAST({rec['market_confidence']} AS DECIMAL(5,4)), {_sql_str(run_contract.source_type.value)}, NULL,
    {_sql_str(rec['raw_keyword'])}, {_sql_str(rec['raw_display_name'])}, {_sql_str(rec['display_name'])}, {_sql_str(rec['canonical_tag'])},
    {obs_ts}, {col_ts}, {ws_ts}, {we_ts}, '1.0.0'
);"""
        )

    for snap in gold_snapshots:
        ws_ts = f"TIMESTAMP '{snap['window_start'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        we_ts = f"TIMESTAMP '{snap['window_end'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        now_ts = f"TIMESTAMP '{snap['created_at'].strftime('%Y-%m-%d %H:%M:%S.%f')}' AT TIME ZONE 'UTC'"
        run_arr = "ARRAY[" + ", ".join(_sql_str(r) for r in snap["run_ids"]) + "]"
        pop = f"CAST({snap['popularity_score']} AS DECIMAL(10,4))" if snap["popularity_score"] is not None else "NULL"
        stmts.append(
            f"""MERGE INTO iceberg.sti_gold.trend_snapshots AS t
USING (SELECT {_sql_str(snap['trend_snapshot_id'])} AS trend_snapshot_id) AS s
ON (t.trend_snapshot_id = s.trend_snapshot_id)
WHEN NOT MATCHED THEN INSERT (
    trend_snapshot_id, trend_id, source_id, market_scope, window_start, window_end,
    platform, source_type, observation_count, content_count, creator_count,
    source_rank, popularity_score, lifecycle_stage, score_components,
    run_ids, is_truncated, transform_version, created_at, updated_at
) VALUES (
    {_sql_str(snap['trend_snapshot_id'])}, {_sql_str(snap['trend_id'])}, {_sql_str(snap['source_id'])}, {_sql_str(snap['market_scope'])}, {ws_ts}, {we_ts},
    {_sql_str(snap['platform'])}, {_sql_str(snap['source_type'])}, {snap['observation_count']}, {snap['content_count']}, {snap['creator_count']},
    {snap['source_rank'] if snap['source_rank'] is not None else 'NULL'}, {pop}, {_sql_str(snap['lifecycle_stage'])}, {_sql_str(snap['score_components'])},
    {run_arr}, {'TRUE' if snap['is_truncated'] else 'FALSE'}, {_sql_str(snap['transform_version'])}, {now_ts}, {now_ts}
);"""
        )

    sql_payload = "\n".join(stmts)
    subprocess.run(
        ["docker", "exec", "-i", "sti-trino", "trino", "--catalog", "iceberg"],
        input=sql_payload,
        text=True,
        check=True,
    )
    print(f"[TRINO] Merged {len(valid_records)} Silver rows & {len(gold_snapshots)} Gold rows.")


if __name__ == "__main__":
    main()
