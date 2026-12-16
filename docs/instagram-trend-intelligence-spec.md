# Đặc tả Social Trend Intelligence (Instagram + TikTok)

**Status:** Scope set to four pipelines (Instagram/TikTok x Global/Vietnam discovery) with bounded enrichment. TikTok provider feasibility, enrichment pricing/quotas, and Supabase Analytics Bucket/Trino remain pre-live gates.
**Product scope:** Instagram + TikTok; Vietnam + Global; no YouTube. **POC:** all four pipelines, daily at 15:00 `Asia/Ho_Chi_Minh`, bounded enrichment; AI Analyst is separate and off by default.
**Nguồn đầu vào:** [ChatGPT share](https://chatgpt.com/share/6b165bd7-0180-83ec-9f0c-57cf7500100f), tài liệu Apify và kiến trúc hiện có trong repo.

## 1. Mục tiêu

Social Trend Intelligence (STI) giúp người dùng trả lời:

1. Instagram và TikTok đang có xu hướng gì tại Việt Nam và Global?
2. Xu hướng nào đang tăng nhanh, xu hướng nào đã bão hòa?
3. Trend nào xuất hiện ở Global nhưng chưa có tín hiệu rõ tại Việt Nam?
4. Nội dung, hashtag, âm thanh và creator nào đang gắn với trend?
5. Có thể chuyển tín hiệu thành gợi ý nội dung nào cho từng nền tảng/thị trường?

Sản phẩm chia thành ba năng lực: **Trend Radar** (phát hiện/giám sát), **Trend Intelligence** (phân tích vòng đời và động lực), **Content Opportunity Engine** (cơ hội và gợi ý nội dung).

### Phạm vi dữ liệu

- Trend discovery: board/feed xếp hạng, hashtag, keyword/topic, âm thanh, creator.
- Content intelligence: bài/Reel/video công khai, caption, hashtag, audio và metadata công khai.
- Performance intelligence: snapshot views/plays, likes, comments, shares, saves và creator metrics khi nguồn hỗ trợ.
- AI: phân loại chủ đề/ngôn ngữ, giải thích trend, so sánh thị trường, gợi ý content; dự báo là giai đoạn sau khi có đủ lịch sử.

Không thu thập nội dung riêng tư hoặc yêu cầu thông tin đăng nhập cá nhân. Không diễn giải dữ liệu locale thành xác nhận vị trí thực của người đăng.

## 2. Nguồn và độ tin cậy

Mỗi record phải có `platform`, `market`, `source_type`, `source_id`, `collected_at`, `market_confidence` và provenance. Không gộp các loại nguồn thành một “ranking chính thức” duy nhất.

| Pipeline | Nguồn đề xuất | Diễn giải |
| --- | --- | --- |
| Instagram Global | Production: `yugenox/instagram-trends-scraper`; POC đối chiếu: `dami_studio/instagram-trends-scraper` | Cả hai thu thập Instagram Trends Board chung, không có country input. Dùng làm `GLOBAL` board proxy, không đại diện mọi quốc gia. Chỉ chọn một Actor cho lịch production sau POC; không cộng rank hai nguồn thành một bảng. |
| Instagram Vietnam | Production: `apify/instagram-search-scraper` với seed hashtag/từ khóa được quản lý | Search theo seed để tạo tín hiệu discovery; lưu `market=VN_DISCOVERY`, `source_type=seed_search`/`hashtag_search`. Kết quả không phải bảng xếp hạng quốc gia chính thức và không tự xác nhận geo-scope. |
| Instagram Explore/Reels (tùy chọn) | `agentx/instagram-trending-scraper`, chỉ bật khi có nhu cầu riêng | Bổ sung Explore/Reels snapshot; `country: Vietnam` chỉ là locale/ngôn ngữ, không phải lọc IP/nguồn gốc địa lý. Tính phí theo lần chạy và từng kết quả, đồng thời lưu media tự động; không nằm trong lịch mặc định. |
| TikTok Global | TikTok discovery Actor cho `trending_feed`, global chart hoặc hashtag/topic search | Lưu riêng loại feed/chart/search. Search theo keyword không mặc nhiên là ranking Global. |
| TikTok Vietnam | TikTok Creative Center region `VN` và/hoặc Actor hỗ trợ feed/hashtag/creator theo `region: VN` | Ưu tiên nguồn Creative Center cho trend hashtag khu vực khi khả dụng. Với Actor, xác minh chính xác mode nào được geo-scope; query/search mode có thể không lọc quốc gia. |

Actor adapters phải thay thế được mà không đổi schema/dashboard. Tài liệu, input, output, giới hạn, giá và khả năng theo vùng thay đổi; kiểm tra lại trước mỗi lần nâng phiên bản. Tham khảo: [Yugenox Instagram Trends](https://apify.com/yugenox/instagram-trends-scraper), [Dami Studio Instagram Trends](https://apify.com/dami_studio/instagram-trends-scraper), [Apify Instagram Search](https://apify.com/apify/instagram-search-scraper), [AgentX Instagram Explore](https://apify.com/agentx/instagram-trending-scraper), [Coregent TikTok discovery](https://apify.com/coregent/tiktok-trend-discovery-scraper), [Unseenuser TikTok trends](https://apify.com/unseenuser/tiktok-search-scraper), [TikTok Creative Center VN](https://ads.tiktok.com/creative/creativeCenter/trends?region=VN).

### Gắn nhãn thị trường

- `GLOBAL`: board/chart thật sự global hoặc global feed/chart được nguồn chỉ rõ.
- `VN`: nguồn/endpoint có filter Vietnam hoặc Creative Center region VN.
- `VN_DISCOVERY`: query/hashtag/locale discovery nhằm nghiên cứu Việt Nam nhưng không có ranking theo quốc gia được bảo đảm.
- `market_confidence`: mức tin cậy về địa lý nguồn, không phải độ chính xác của nội dung. Kiểu `NUMERIC(5,4)` trong khoảng `[0.0, 1.0]` (`< 0.4`: Low, `0.4–0.75`: Medium, `>= 0.75`: High). Confidence phải đi cùng `source_type` và không được dùng để khẳng định quốc tịch/vị trí creator.

## 3. Collection schedule and cost management

All four logical pipelines run daily at 15:00 `Asia/Ho_Chi_Minh` (`0 15 * * *`); store event and run timestamps in UTC. Hourly collection remains a post-POC target. Each source/mode run is isolated so a failure does not block the other pipelines.

The four pipelines are Instagram Global, Instagram Vietnam discovery, TikTok Global and TikTok Vietnam. Yugenox and Dami are provider runs comparing the same Instagram Global pipeline, not separate pipelines. Run bounded enrichment after primary trend collection within the same daily window, with separate limits and cost accounting.

| Pipeline | Primary collection | Enrichment | Market label |
|---|---|---|---|
| Instagram Global | Yugenox Trends; Dami comparison during POC; `TRENDING_NOW` | Sample public posts/Reels and supported creator metrics for selected trends | `GLOBAL` board proxy |
| Instagram Vietnam | Apify Instagram Search with a versioned seed set | Sample public posts/Reels and supported creator metrics | `VN_DISCOVERY` |
| TikTok Global | Global trends/feed provider; provider/mode require feasibility validation | Sample public videos and supported creator metrics | `GLOBAL` only when source scope proves it |
| TikTok Vietnam | Region-filtered trends provider; validate geo-scope before use | Sample public videos and supported creator metrics | `VN` when verified, otherwise `VN_DISCOVERY` |

Proposed bounded POC defaults (validate billing semantics before live): max 100 primary trend/search rows per logical pipeline per run; enrich up to 10 selected trend candidates and 3 public content items per candidate (30 content items/pipeline/run); at most 20 unique creator records per run. Do not bulk-download media. AgentX remains deferred until separately approved because it stores media and has per-run/result costs.

Bronze raw objects are automatically deleted after 7 days. This TTL does not apply to Silver/Gold or AI insight history; retain analytical snapshots for trend history until a separate policy is decided. Dami comparison ends after the agreed comparison period and Actor selection.

## 4. Four POC pipelines (Instagram and TikTok x Global and Vietnam)

Each platform/market run follows these stages and keeps its source-specific contract and provenance:

1. Schedule an independent run with `run_id`, source, mode, platform, market, observation window and secret-free config fingerprint.
2. Collect trend/search rows; persist raw payload and manifest in Bronze.
3. Validate schema, limits, source/market labels and timestamps; normalize/deduplicate into Silver and quarantine invalid rows.
4. Select bounded trend candidates and fetch public post/video evidence plus supported metrics, creators, hashtags and sounds. Link every enrichment row to parent trend, source, run and capture time. Missing fields remain NULL.
5. Build Gold observations and scores from comparable platform, market, source type and time windows. Growth/lifecycle remain unavailable until comparable history exists.
6. Optionally run a batch AI Analyst on validated evidence; store provider/model, prompt version, evidence IDs, generated time, status and result. Insufficient evidence returns `insufficient_data`.

### A. Instagram Global

Use Yugenox as the Global board baseline and Dami as a paired POC comparison. Keep separate runs and compare coverage, rank overlap, schema/null rate, reliability, latency and cost; do not combine rows as unique coverage. Enrichment is bounded; featured Reel fields are not assumed to be full post metric snapshots.

### B. Instagram Vietnam discovery

Use `apify/instagram-search-scraper` on a versioned seed set. Proposed initial set: five themes (beauty, fashion, food, travel, technology), each with one Vietnamese and one English query. Use `POPULAR_REELS`, max 10 primary results/seed and 100 total/day. Deduplicate while preserving seed attribution, rank, post time and directly returned metrics. Label `VN_DISCOVERY`; this is not an official Vietnam ranking.

### C. TikTok Global

This pipeline is in scope, but provider and mode are not selected yet. Before live, validate a Global trends/feed mode, output contract, ranking semantics, caps, price and pagination. Keyword search alone is not a Global trends board.

### D. TikTok Vietnam

This pipeline is in scope, but provider and mode are not selected yet. Prefer a region-filtered Creative Center/feed mode only after geographic scope is verified. Without geo evidence, use `VN_DISCOVERY`, not `VN`.

### Enrichment and AI Analyst

Enrichment is a required stage of the full analyst data flow. It is enabled and limited per `(source_id, market_scope, config_version)` in immutable `source_configs`; every run captures that config ID and fingerprint. A new setting creates a new config version. It adds bounded public content evidence, repeated metrics snapshots where available, creator metrics and hashtag/sound relationships where supported. Unsupported provider fields are marked unavailable/deferred, never fabricated. Preserve lineage to trend, source, run and capture time.

`AI_ANALYST_ENABLED=false` remains the default; it is a separate switch from enrichment. To execute AI, configure provider/model, secret, output contract and spend cap. Run AI in batch after validation, never once per raw item. Forecasting remains out of scope until sufficient history and backtesting.

## 5. Chuẩn hóa và ghép trend

- Chuẩn hóa Unicode, lowercase, khoảng trắng, punctuation và hashtag prefix; giữ `display_name` nguyên bản.
- Chuẩn hóa ngôn ngữ: tiếng Việt có dấu/không dấu, tiếng Anh xen kẽ, slang và hashtag viết liền. Không xoá bản gốc.
- Taxonomy đề xuất: Entertainment, Lifestyle, Beauty, Fashion, Food, Travel, Technology, Education, Business, Fitness; hỗ trợ category chính + tags phụ.
- Tách `trend_entity` (chủ đề chuẩn) khỏi các alias/hashtag/keyword và bài thành viên.
- Cross-platform matching kết hợp normalized keyword, embedding/semantic similarity, caption similarity, hashtag co-occurrence và topic classification. Lưu confidence/method; trường hợp confidence thấp cần review, không gộp tự động.
- Không so trực tiếp số view giữa Instagram và TikTok như cùng một thước đo. Chuẩn hóa percentile theo platform + market + source type.

## 6. Database and storage

| Layer | Current decision | Status |
|---|---|---|
| Raw object storage (Bronze) | Supabase Storage S3-compatible bucket `sti-bronze` | Selected; verify S3 operations and credentials |
| Analytics lake (Silver/Gold) | Supabase Analytics Bucket with Iceberg REST Catalog and Parquet; Trino for transforms/queries | Target selected; alpha feature and Trino compatibility are not yet proven |
| Operational relational database | Supabase PostgreSQL for sources, configs, runs, errors and operational metadata | Phase 1 DDL migration added; not yet applied; repository/orchestration remain unimplemented |
| Serving database/API projection | Optional PostgreSQL projection rebuilt from Iceberg Gold | Not decided; do not make it a competing source of truth |

There is no single database holding every layer: the selected design is Supabase PostgreSQL + Supabase Storage + Supabase Analytics Bucket/Iceberg, with Trino as the query/transform engine. The Phase 1 control-plane migration is present in the repository but has not been applied to a Supabase project; the remaining target integrations still require their stated compatibility checks.

### Logical data model

Kiến trúc đã chốt dùng Supabase thay MinIO: Supabase Storage S3-compatible File bucket cho Bronze raw; Supabase Analytics Bucket cho Iceberg Silver/Gold và Iceberg REST Catalog; Trino xử lý/truy vấn; PostgreSQL control plane lưu metadata vận hành. Không ép trend data vào bảng comments/sentiment. Analytics Buckets đang ở alpha và Trino chưa được xác nhận tương thích trong project; đây là điều kiện POC tích hợp trước khi bật pipeline Silver/Gold. Nếu chọn PostgreSQL làm transactional serving store thì cần chốt đồng bộ và source of truth trước migration.

### Table definitions

The detailed logical schema, table grain, keys, fields, relationships, storage ownership and open decisions are maintained in [data-model-tables.md](data-model-tables.md). In summary:

- PostgreSQL control plane: `sources`, immutable versioned `source_configs` with an `active_source_configs` pointer, versioned `seed_sets`/`seed_terms`, idempotent `collection_runs`, `collection_errors`, and `object_manifests`. Initial DDL is in [the Phase 1 Supabase migration](../supabase/migrations/20261208000100_phase1_control_plane.sql); repositories and orchestration are not implemented yet.
- Bronze: the only layer that stores unmodified provider payloads (raw JSON/JSONL) in Supabase Storage; PostgreSQL manifests point to those objects.
- Silver: normalized `trend_observations`, content identity plus `content_sightings`, metric snapshots, creators, hashtags/sounds and evidence bridges. This layer holds queryable normalized detail/evidence for consumers.
- Gold: canonical trend entities/aliases/members, `trend_snapshots`, `trend_relationships`, opportunity candidates, and `ai_insights` when enabled. This layer holds derived rankings, scores and summary products for consumers.
- The API/consumers read Silver/Gold, not Bronze raw by default. Preserve `source_id` to the source registry and `run_id`/platform/market/time lineage. Missing metrics stay NULL. Bronze TTL is 7 days; derived-data retention (Silver, Gold, `content_metrics`, `ai_insights`) is **60 days** for demo.
- `collection_runs` separates `execution_status` (`PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`) from `result_state` and completeness/truncation (`is_truncated = true` with `execution_status = 'SUCCEEDED'`); empty successful results are not failures.
- `content_items` is platform identity only. Source/market/query attribution belongs in `content_sightings` and `trend_content_evidence`; `content_metric_snapshots` are tracked per `market_scope`.
- Enrichment enablement: `ENRICHMENT_ENABLED` (env) acts as the global kill-switch; `source_configs.enrichment_enabled` is the per-source/market override (active only when both are true), versioned per `(source_id, market_scope, config_version)` with `enrichment_config_version` recorded on runs/insights. Re-enabling enrichment triggers backfill for previously un-enriched items. AI Analyst remains a separate switch.

Stable IDs: prefer provider external IDs. If unavailable, use a documented actor-specific key from stable fields (`id`/`postId` -> `canonical_url` stripped of query params -> `(kind, keyword)`), scoped by `(snapshot_id, source_id, canonical_external_id)`. Do **not** include `section` or `rank` in `observation_id` (same `url`/`keyword` across different sections in one snapshot maps to 1 `observation_id`). If no stable content ID or verified canonical URL exists, do not deduplicate across runs.

The PostgreSQL serving projection remains undecided. Iceberg Gold is the intended analytics history source of truth, subject to the Supabase Analytics Bucket and Trino compatibility spike.

## 7. Trend detection and scoring

MVP scores must be reproducible and expose component values; initial coefficients are tunable hypotheses, not ground truth.

### Popularity score (0–100)

`P = 0.40 × V + 0.30 × E + 0.20 × R + 0.10 × C`

- `V`: normalized view/post volume within platform + market + source type.
- `E`: normalized engagement proxy using available metrics and sample size.
- `R`: rank converted to normalized percentile; null if source has no ranking.
- `C`: creator coverage/unique creator breadth, normalized.

### Growth score

`G = 0.40 × velocity + 0.35 × acceleration + 0.25 × consistency`.

`velocity=(X_t-X_(t-1))/max(X_(t-1), ε)`; `acceleration=velocity_t-velocity_(t-1)`. `X` may be post count or an engagement aggregate, but the series and source must remain consistent. Compare same source/market/platform and normalize robustly (log transform/percentile). Mark score unavailable when snapshots are insufficient.

### Global → Vietnam opportunity

`O = 0.30 × G_global + 0.25 × N_VN + 0.20 × F + 0.15 × L + 0.10 × D`.

- `G_global`: Global growth evidence.
- `N_VN`: novelty/low saturation inferred from observed Vietnam coverage, not simply low volume.
- `F`: local relevance based on language/category/content signals.
- `L`: localization feasibility.
- `D`: diversity of independent evidence sources.

For MVP, label as **opportunity candidate** and show evidence/components. Do not call it a forecast or claim causation. Train/evaluate forecasting only after sufficient history and backtesting.

### Lifecycle

`EMERGING → GROWING → PEAK → DECLINING → EVERGREEN` from rolling volume/growth windows and persistence rules. Thresholds must be versioned and configurable; no transition based on one noisy snapshot alone.

### Cross-platform

Trend relationships record whether a topic is shared, leading on one platform, or migrating between platforms. Require confidence and evidence; don't treat same spelling alone as semantic equivalence.

## 8. AI modules

Implement as services/batch prompts, not seven independent agents in MVP:

1. **Topic Classifier:** topic, category, language and content format.
2. **Trend Analyst:** summarize observed growth/lifecycle with source/time evidence.
3. **Market Analyst:** Global vs Vietnam comparison and opportunity candidates.
4. **Creator Analyst:** identify creators associated with a trend using public metrics.
5. **Content Strategist:** hooks, format and platform-specific content ideas.
6. **Trend Forecaster:** later phase; calibrated forecast and uncertainty after backtesting.
7. **Trend Explainer:** answer questions with citations to stored evidence/observations.

Every AI insight stores `model/provider`, prompt/version, evidence IDs, generated_at, confidence and status. No fabricated metrics; empty evidence returns “insufficient data”. Use on-demand/batch analysis to control cost.

## 9. Backend API contract

Suggested FastAPI service boundary (implementation stack can follow repo conventions). Consumers query normalized Silver for detail/evidence and Gold for summaries/rankings; the API does not expose raw Bronze payloads by default. The direct Trino vs rebuildable PostgreSQL projection serving path remains DEC-04.

```text
/api/v1/overview
/api/v1/trends
/api/v1/trends/{id}
/api/v1/trends/{id}/history
/api/v1/trends/{id}/posts
/api/v1/trends/{id}/insights
/api/v1/compare
/api/v1/opportunities
/api/v1/creators
/api/v1/hashtags
/api/v1/sounds
/api/v1/alerts
/api/v1/collection/runs
/api/v1/system/health
```

Filters: `market=VN|GLOBAL`, `platform=instagram|tiktok`, `source_type`, category, lifecycle stage, date range, score bounds, confidence, language, creator size, hashtag, content format. Use pagination, auth, rate limiting and cache; never expose Apify credentials or raw payload by default.

Example:

```http
GET /api/v1/trends?market=VN&platform=tiktok,instagram&stage=emerging&period=24h&sort=growth_score&limit=30
```

Every response includes `last_updated`, source freshness and confidence. Platform/source-specific metrics must remain explicit.

## 10. Dashboard

1. **Overview:** KPIs, growth chart, platform distribution, emerging trends, Global → VN candidates, alerts and collection health.
2. **Global Trends:** cross-platform global feed/boards with source-type filters.
3. **Vietnam Trends:** VN ranking/discovery with clear badges `official/regional source`, `locale`, or `seed discovery`.
4. **Market Comparison:** VN vs Global; platform filters, overlap, trends leading on each platform and opportunity candidates.
5. **Instagram Analytics** and **TikTok Analytics:** platform-specific metrics/sections.
6. **Trend Explorer:** search/filter by topic, hashtag, sound, creator and format.
7. **Trend Detail:** lifecycle, history, evidence posts, aliases, creators, source runs and AI explanation.
8. **AI Insights / Content Ideas:** recommendations with evidence and confidence.
9. **Alerts & Data Health:** new/emerging trend alerts, run health, freshness and cost.

All screens show observation window, source type, last successful run, sample size and freshness. A source failure or truncated run must never be presented as “no trend”.

## 11. Architecture and code organization

Recommended logical components:

```text
Apify / TikTok Creative Center adapters
  → scheduler (Airflow DAGs; n8n only if intentionally selected for lightweight automation)
  → Supabase Storage S3 endpoint (Bronze raw bucket)
  → normalization + deduplication + enrichment
  → Iceberg Silver / Gold (Trino)
  → STI API (FastAPI or repo-standard API)
  → dashboard (existing BI/shared UI shell; product choice TBD)
```

The current repo documents Airflow, Iceberg and Trino. For STI, Supabase Storage is the selected MinIO replacement for Bronze; Supabase Analytics Buckets are selected as the Iceberg storage/catalog target, gated on a Trino integration POC because the service is alpha. Keep the STI schema and API boundary separate from sentiment/comment workflows. The linked chat suggested PostgreSQL + FastAPI + Redis + n8n + Next.js and a separate backend/database with shared UI shell; this remains an alternative deployment shape, not a confirmed repo change. Avoid introducing both Iceberg and PostgreSQL as competing sources of truth without a defined serving/sync strategy.

Suggested modules: `collectors/instagram`, `collectors/tiktok`, `processors/normalize`, `trend_engine`, `ai`, `api`, `dashboard`, `monitoring`. Actor-specific fields stay inside adapters; shared schema is platform-neutral with nullable platform-specific extensions.

## 12. Data quality, retries and monitoring

Track Last Successful Run, success rate, records, duplicate rate, missing metrics, source latency, cost, market coverage and schema version.

- Retry transient network/5xx errors up to 3 times with exponential backoff/jitter.
- Do not retry invalid input, auth failure or schema drift indefinitely; quarantine/dead-letter and alert.
- No overlapping duplicate collection job for the same source/config/window.
- Preserve partial runs as `PARTIAL`; don't overwrite latest successful snapshot.
- Alert after repeated missing/stale runs; isolate failures by actor/source.
- Detect sudden count/schema shifts and cost-limit overruns.
- Dashboard marks data stale relative to each source's configured cadence (during POC, daily runs; after production cadence is enabled, hourly windows), configurable by source.

## 13. Security and data use

Store Apify, TikTok provider, Supabase S3 and optional AI credentials only in backend secret storage. Bronze raw is automatically deleted after 7 days; this TTL does not cover Silver/Gold history. Bounded public-content enrichment is part of the four-pipeline POC after provider/cost validation; no bulk media download. No app auth or human deletion approval is required, but service credentials are required.

## 14. Delivery phases

| Phase | Priority | Deliverable |
| --- | --- | --- |
| 1. Data foundation | P0 | Four platform/market pipelines, daily 15:00 schedule, Bronze raw, manifests, provider feasibility, bounded enrichment, cost/health metrics. TikTok source validation and Supabase Analytics Bucket/Trino spike gate live Silver/Gold. |
| 2. Trend engine | P0 | Normalize/deduplicate, schema, taxonomy, snapshots, growth and lifecycle calculations. |
| 3. Intelligence | P1 | Cross-platform matching, Global → VN opportunities, creator analysis, batch AI insights, alerts. |
| 4. Dashboard/API | P1 | Overview, Global/VN, comparison, explorer/detail, data health. |
| 5. Optimization | P2 | Forecast backtesting, anomaly detection, cost tuning, model evaluation, trend migration analysis. |

Start with daily POC trend history and source quality. Evaluate a move to hourly collection after the POC; do not ship AI forecasting before sufficient history and evaluation.

## 15. Acceptance criteria

1. **POC:** enable four platform/market pipelines: Instagram Global Trends (Yugenox baseline + Dami comparison), Instagram `VN_DISCOVERY`, TikTok Global trends and TikTok Vietnam. Keep source/market provenance; use `VN_DISCOVERY` unless geo-scope is verified.
2. All four pipelines run daily at 15:00 `Asia/Ho_Chi_Minh`; run bounded enrichment after collection. Hourly is post-POC; `AI_ANALYST_ENABLED=false` by default.
3. Each run is auditable and raw snapshots are retained; reruns are idempotent.
4. A failed source does not block other pipelines and dashboard freshness exposes the failure.
5. Growth/rank comparisons only use comparable source, platform, market and time windows.
6. Cross-platform/entity merges include matching method and confidence; uncertain matches are not silently merged.
7. Global → VN list distinguishes “not observed” from “no data” and includes evidence/components.
8. API and dashboard expose filters, provenance, freshness, confidence and pagination.
9. No secrets are exposed; cost and retry limits are enforced.

## 16. Decisions still open

These decisions must be resolved before the corresponding four-pipeline/enrichment live runs:

1. Final source mix (Apify, official regional sources or custom collectors) for each logical pipeline.
2. TikTok provider/mode, geo-scope, cost and output limits before live collection.
3. Exact enrichment field/cadence retention beyond raw Bronze and the POC comparison duration.
4. UI integration: separate workspace, integrated existing dashboard, or shared UI shell with independent backend/data model. Shared UI shell + separate STI backend is the linked-chat recommendation.
5. Final serving stack/API deployment and whether existing Iceberg/Trino remains source of truth or a separate PostgreSQL serving store is introduced.
6. Production Apify/AI budget, alert channels, long-term seed owner and score thresholds.

## Repo impact

Current architecture reference: [architecture/architecture.md](../architecture/architecture.md). Existing Airflow DAGs, DDL and collector directories should be reviewed during implementation. This document is the product/technical spec only; it does not implement collectors, schema migrations, API or UI.
