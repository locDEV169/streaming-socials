# Social Trend Intelligence — Data Engineering Ticket Breakdown

**Nguồn:** [instagram-trend-intelligence-spec.md](instagram-trend-intelligence-spec.md)  
**Phạm vi:** Data engineering và data-serving API; không bao gồm frontend/dashboard UI.  
**Status:** Four-pipeline/enrichment scope decided; implementation readiness is blocked on TikTok provider validation, enrichment caps/cost, credentials and the Supabase Analytics Bucket/Trino spike.

## Kiến trúc nền

- Airflow điều phối batch; mỗi source/mode/market có run độc lập.
- Supabase Storage S3-compatible File bucket lưu Bronze raw; Supabase Analytics Bucket là target cho Iceberg Silver/Gold và Iceberg REST Catalog; Trino xử lý/truy vấn. Analytics Buckets đang alpha nên phải qua POC tích hợp Trino trước khi bật Silver/Gold live.
- PostgreSQL lưu control-plane metadata. Gold là nguồn chuẩn lịch sử; PostgreSQL serving projection chỉ dùng nếu được duyệt và phải tái tạo được từ Gold.
- Timestamp dữ liệu lưu UTC; lịch chạy dùng timezone cấu hình. Mỗi record giữ provenance, source type và market scope.
- Không gắn nhãn `VN` cho search/locale nếu nguồn không xác nhận geo-scope; dùng `VN_DISCOVERY` khi phù hợp.

### Quyết định đã chốt — Instagram Apify sources

- **Production Global:** `yugenox/instagram-trends-scraper`.
- **Production VN discovery:** `apify/instagram-search-scraper`, chạy trên danh sách seed hashtag/từ khóa được version hóa; gắn `market=VN_DISCOVERY` và `source_type=seed_search`/`hashtag_search`.
- **POC đối chiếu:** chạy `dami_studio/instagram-trends-scraper` song song với Yugenox trong thời gian pilot có giới hạn. So sánh coverage, rank overlap, schema/null rate, success rate, latency và cost; sau đó chọn một Actor Trends duy nhất cho production. Không gộp hai Actor thành coverage/rank kép vì cả hai đọc cùng board.
- **Tùy chọn, không mặc định:** `agentx/instagram-trending-scraper` chỉ thêm khi cần phân tích Explore/Reels riêng và đã chấp nhận chi phí theo lần chạy + từng kết quả cùng việc Actor tự lưu media. `country=Vietnam` chỉ biểu thị locale, không xác minh geo-scope; lưu là `VN_DISCOVERY`.
- Xác minh trang giá/schema hiện hành và áp `maxItems`/`max_results`, concurrency, spend cap trước khi bật lịch production.

### Quyết định đã chốt — Object storage

- **Bronze:** dùng Supabase Storage S3 endpoint với bucket riêng `sti-bronze`, thay MinIO. Chỉ dùng các thao tác S3 đã được Supabase hỗ trợ; ghi checksum do pipeline tự tính vào manifest.
- **Silver/Gold:** target là Supabase Analytics Bucket (Iceberg REST Catalog + object storage Parquet), thay MinIO cho lakehouse files. Tính năng đang alpha; phải kiểm chứng Trino read/write, commit/metadata và credential flow trước khi coi là usable. Nếu không tương thích, dừng ở Bronze và mở quyết định thay thế cho Iceberg store/catalog; không âm thầm đổi Trino hay bảng.
- **Control plane:** PostgreSQL lưu source/config/run/error; không chứa raw payload làm nguồn lịch sử.
- Secrets Supabase S3/service keys chỉ ở secret store, không ghi vào PostgreSQL config, manifest, XCom hoặc logs. Kiểm tra quyền rộng của S3 access key và giữ key server-side.

## Four-pipeline scope and remaining decisions

| ID | Decision | Status |
|---|---|---|
| DEC-01 | Four logical flows: Instagram/TikTok x Global/Vietnam; bounded enrichment is required for the analyst data flow. | Scope decided |
| DEC-02 | Instagram sources: Yugenox Global, Dami paired comparison, Apify Search `VN_DISCOVERY`. TikTok modes/providers are not selected. | IG selected; TikTok feasibility gate |
| DEC-03 | Daily 15:00 ICT, four independent pipeline runs, raw Bronze TTL 7 days; suggested caps are in the spec. | Schedule/TTL decided; validate provider caps and spend before live |
| DEC-04 | Query Gold through Trino or a rebuildable PostgreSQL projection. | Phase 4 |
| DEC-05 | AI provider/budget, alert channel, thresholds. | Needed before enabling those features |
| DEC-06 | `trend_snapshots` grain `(source_id, market_scope, window_start, window_end, trend_id)` cho phép gộp nhiều `collection_runs`; `observation_id` hash từ `(snapshot_id, source_id, canonical_external_id)` (bỏ `section` và `rank`). | Locked |
| DEC-07 | `collection_runs`: `execution_status = 'SUCCEEDED'` kèm `is_truncated = true`; `content_metric_snapshots` tách theo `market_scope`; `ENRICHMENT_ENABLED` (global kill-switch) + `source_configs.enrichment_enabled` (override, có backfill dữ liệu cũ). | Locked |
| DEC-08 | Retention demo: Bronze 7 ngày, Silver/Gold/Metrics/AI Insights **60 ngày**; `market_confidence` `NUMERIC(5,4)` `[0.0, 1.0]` (`< 0.4` Low, `0.4–0.75` Medium, `>= 0.75` High). | Locked |

The four-pipeline scope and bounded enrichment are the intended POC. Before live, configure service credentials in a secret store, verify all provider modes and Supabase connections, set total spend limits, and run bounded smoke runs. There is no manual deletion approver or app authentication in this POC. Supabase Analytics Bucket/Trino compatibility must pass STI-104A before Silver/Gold writes.

## Phase 0 - Discovery and implementation decisions (P0)

Phase 0 closes provider feasibility and dataset contracts for the four logical pipelines, then records the enrichment dataset matrix and operational guardrails. TikTok provider choices are still open; do not claim those pipelines are operational until their modes, geo-scope, schema and costs are verified.

### STI-001 - Confirm dataset scope and grain

**Goal:** Define the data contract for all four pipelines and bounded enrichment. **Dependency:** None.

- [x] Include trend observations from Instagram/TikTok Global and Vietnam flows; preserve `VN_DISCOVERY` where geographic scope is not proven.
- [x] Include bounded public post/video evidence and supported metrics/creator/hashtag/sound relationships as enrichment inputs.
- [ ] Define grain, timestamp/window, stable identity/dedup keys, cadence, missing-value semantics and derived-data retention.
- [ ] Ensure scores only use available inputs; growth/lifecycle are unavailable until comparable history exists.
- [x] Keep AI Analyst separate from enrichment; default switch remains off pending provider/budget.

**Artifact:** Dataset matrix and [logical table definitions](data-model-tables.md).

### STI-002 - Validate providers for four pipelines

**Goal:** Validate provider mode, input/output schema, scope and billing for each platform/market pipeline. **Dependency:** STI-001.

- [ ] Record source, actor version, mode, geo-scope evidence, fixtures, pagination/truncation, limits and unit cost for all four flows.
- [x] Keep Instagram Global on Yugenox with Dami as a paired comparison; Instagram VN Search remains `VN_DISCOVERY`.
- [ ] Select and validate TikTok Global and TikTok Vietnam providers/modes before live runs.
- [ ] Keep each provider run distinct; do not combine same-board Yugenox/Dami output as unique coverage.
- [ ] Validate enrichment fields and costs per provider; AgentX remains deferred until media behavior and cost are approved.

**Artifact:** Four-row provider feasibility matrix and schema fixtures. No live E2E requirement in CI.

### STI-003 - Configure schedule, enrichment limits and retention

**Goal:** Make bounded four-pipeline runs safe and repeatable. **Dependency:** STI-002.

- [x] Daily schedule at 15:00 `Asia/Ho_Chi_Minh` (`0 15 * * *`), UTC event/run timestamps, catchup disabled.
- [x] Keep each platform/market pipeline isolated; one source failure does not stop others.
- [x] Retain raw Bronze for 7 days, then delete automatically; this does not define Silver/Gold or AI retention.
- [ ] Validate primary row limits and spend caps for every selected provider.
- [ ] Validate proposed enrichment caps: top 10 trends/pipeline/run, up to 3 content items/trend, max 20 unique creators/run; revise against actor billing/input semantics.
- [ ] Version seed sets and config; store secrets only in secret store; configure concurrency, retries and abort behavior.

**Artifact:** Versioned per-pipeline config with collection/enrichment caps, TTL and secret references.

### STI-004 — Ghi decision log và đóng Phase 0

**Mục tiêu:** Chuyển các kết quả discovery thành scope triển khai không mơ hồ. **Phụ thuộc:** STI-001, STI-002, STI-003.

- [ ] Decision log ghi quyết định, người duyệt, ngày, giả định, nguồn evidence và mục bị hoãn.
- [ ] Ticket Phase 1 được cập nhật trạng thái `ready`, `blocked` hoặc `deferred` theo từng source/dataset.
- [ ] Contract trung lập nguồn/control plane được phép bắt đầu song song; provider-specific adapter/live collection chỉ `ready` sau khi mode và guardrails được duyệt.
- [ ] DEC-04 chuyển sang Phase 4; alert channel/seed owner/score thresholds được gắn vào ticket thực sự cần chúng.

**Artifact:** Decision log + Phase 1 readiness checklist.  
**Điều kiện thoát Phase 0:** Ba artifact ở STI-001/002/003 được duyệt; không còn quyết định nào đang bị ngụy trang thành implementation assumption.

### Phase 0 — Việc được làm song song và việc bị chặn

| Có thể bắt đầu trong lúc Phase 0 | Chờ Phase 0 hoàn tất |
|---|---|
| Canonical source/run envelope trung lập provider; PostgreSQL control-plane design/migration; Supabase Bronze storage skeleton và kiểm chứng S3 API. | Chốt Silver entity tables và scoring inputs theo dataset scope; provider-specific production adapters; bật live collection. |
| Review docs, fixtures and contracts in bounded/offline mode. | Enable a provider live until mode, geography, schema, limits and price are validated. |

**Rủi ro Phase 0:** Cao — scope MVP mơ hồ làm đổi schema/chi phí; geo-scope bị gắn nhãn quá mức. Trung bình — cố chốt serving API, alert channel và mọi score threshold quá sớm làm chậm ingestion dù không phụ thuộc trực tiếp.

## Phase 1 — Data foundation và ingestion (P0)

### STI-101 — Canonical source/run contract

**Mục tiêu:** Tạo hợp đồng chung độc lập provider. **Phụ thuộc:** STI-002.

- [ ] Có `run_id`, `source_id`, platform, source_type/mode, market scope, observation window, timestamps và schema version.
- [ ] Lưu provider/actor version, dataset ID, counts, cost estimate, secret-free config fingerprint và `market_confidence`.
- [ ] Tách `execution_status` (`QUEUED/RUNNING/SUCCESS/PARTIAL/FAILED/CANCELLED`) khỏi `result_state` (`NOT_EVALUATED/HAS_DATA/EMPTY`); completeness/truncation lưu riêng.
- [ ] Dùng `source_id` FK về `sources` làm lineage identity; mỗi provider/source mode có row riêng, mỗi market/config có version riêng.
- [ ] Dùng `logical_run_key` ổn định qua retry; mỗi lần thử có `attempt_no`, mỗi logical run chỉ có một attempt ở trạng thái queued/running.
- [ ] Enrichment run là child của collection run và tham chiếu đúng cùng `source_config_id`; AI batch dùng contract riêng ở phase sau.

**Xác minh:** Contract tests cho record hợp lệ, thiếu field và partial run.
- [ ] Verify valid combinations: SUCCESS + EMPTY, SUCCESS + HAS_DATA, PARTIAL + HAS_DATA, FAILED + NOT_EVALUATED, and truncated data with completeness metadata.

### STI-102 — Control-plane metadata và migrations

**Mục tiêu:** Lưu source/config/run/errors trong PostgreSQL. **Phụ thuộc:** STI-101.

**Hiện trạng:** DDL khởi tạo có tại [Supabase migration](../supabase/migrations/20261208000100_phase1_control_plane.sql), kèm [script chạy bằng psql](../scripts/apply-phase1-migration.ps1), [hướng dẫn kết nối/chạy](../supabase/README.md) và [down script](../supabase/rollback/20261208000100_phase1_control_plane.down.sql). Migration chưa được áp dụng; repository và kết nối Airflow chưa có trong repo.

- [ ] Có `sources`, versioned `source_configs` per `(source_id, market_scope, config_version)`, `collection_runs`, `collection_errors`, `object_manifests`, `seed_sets` và `seed_terms`.
- [ ] Tables nằm trong schema `sti_control`; operational schema không được expose cho anon/authenticated roles trên Supabase.
- [ ] `enrichment_enabled` và `enrichment_limits` thuộc config version theo từng source/market; mọi run giữ `source_config_id` và fingerprint. Không dùng một global flag làm config chính.
- [ ] Config rows immutable; active version được chọn qua `active_source_configs`. Thay đổi behavior tạo `config_version` mới.
- [ ] Seed set có platform/market scope; sau khi được config tham chiếu, không thể sửa/thêm/xóa term; tạo version mới.
- [ ] Secret chỉ tham chiếu secret store; không lưu token trong DB/log.
- [ ] Có migration và repository thao tác được run/error.
- [ ] Run status lưu riêng execution/result/completeness; successful-empty không bị phân loại là failure.
- [ ] FK lịch sử dùng `ON DELETE RESTRICT`; check constraints chặn timestamps/counts/cost không hợp lệ và các state shape sai.
- [ ] `object_manifests` trong PostgreSQL là operational cleanup/index authority; manifest sidecar (nếu có) không điều khiển lifecycle thứ hai.

**Xác minh:** Migration tạo schema sạch; test ghi/đọc record.

### STI-103 — Provider adapters và fixtures

**Mục tiêu:** Cô lập schema riêng của provider sau adapter. **Phụ thuộc:** STI-002, STI-101.

- [ ] Adapter xác thực input/output theo provider version và trả canonical records.
- [ ] Triển khai adapter Instagram cho Yugenox (production), Apify Instagram Search (`VN_DISCOVERY`) và Dami Studio (POC-only/configurable); AgentX giữ deferred cho đến khi được duyệt riêng.
- [ ] Chuẩn hóa pagination, truncation, rate-limit, auth và transient errors.
- [ ] Fixture tests cover output hợp lệ, nullable fields và schema drift.

**Xác minh:** Tests chạy offline; drift tạo lỗi rõ ràng.

### STI-104 — Bronze raw objects và run manifest

**Mục tiêu:** Lưu raw để audit và replay. **Phụ thuộc:** STI-101, STI-103.

- [ ] Ghi append-only JSON/JSONL lên Supabase Storage S3 endpoint bucket `sti-bronze` theo source/market/date/run (POC daily, không partition theo hour).
- [ ] Kiểm chứng S3 endpoint bằng đúng client Airflow: put, list, get, delete policy và multipart nếu payload cần; không phụ thuộc API/headers chưa hỗ trợ.
- [ ] Tính checksum ở pipeline và lưu trong manifest; không dựa vào Content-MD5/S3 versioning semantics nếu chưa xác minh.
- [ ] Automatically delete Bronze objects older than 7 days; make cleanup idempotent and record deleted/failed counts.
- [ ] Manifest lưu object key, checksum, item count, provider dataset ID, schema version và status.
- [ ] Giữ lại output partial/malformed có đánh dấu; không âm thầm bỏ raw.

**Xác minh:** Đọc lại object theo manifest; checksum/count khớp.

### STI-104A — Supabase Analytics Bucket và Trino compatibility spike

**Mục tiêu:** Xác minh Supabase Analytics Bucket có thể thay MinIO cho Iceberg Silver/Gold với đúng Trino/catalog configuration của dự án. **Phụ thuộc:** STI-101, quyền truy cập Analytics Buckets.

- [ ] Xác nhận project được cấp quyền Analytics Buckets, giới hạn alpha và thông tin catalog/warehouse.
- [ ] Tạo Iceberg table; ghi, commit, đọc lại qua Trino; kiểm tra metadata refresh, restart, schema evolution và cleanup theo phiên bản connector/catalog dự kiến.
- [ ] Xác minh cách cấp credential S3 cho object IO và bearer credential cho Iceberg REST Catalog; secrets chỉ nằm trong secret store.
- [ ] Nếu spike fail hoặc feature không khả dụng, đánh dấu Iceberg storage/catalog `blocked` và đề xuất phương án S3-compatible khác; Supabase Bronze vẫn độc lập.

**Xác minh:** Một fixture Iceberg Parquet được tạo/cập nhật qua ingestion và query được từ Trino; ghi version, cấu hình đã sanitize, kết quả và giới hạn.

### STI-105 - Four-pipeline daily collection orchestration

**Goal:** Run four independent platform/market pipelines daily at 15:00 `Asia/Ho_Chi_Minh`, with Dami as an additional Instagram Global comparison run. **Dependency:** STI-102 through STI-104.

- [ ] DAG runs independently per source/mode; one source failure does not stop the others.
- [ ] Timezone-aware daily schedule at 15:00; automatic catchup/backfill is disabled.
- [ ] Apply validated primary row and spend limits per provider; Yugenox/Dami use paired windows. Enrichment runs after collection with approved per-pipeline sample caps.
- [ ] Compare Yugenox/Dami after seven paired daily runs: completeness/schema, rank overlap, null rate, reliability, latency and cost; keep Yugenox on a tie.
- [ ] Store configured timezone, `scheduled_at` UTC and observation window for each snapshot.
- [ ] Prevent overlap for the same source/config/window; enforce concurrency and item caps.
- [ ] Distinguish empty, failed, partial and stale results; a partial run does not replace the last good snapshot.

**Verification:** Exercise success, empty, partial and isolated source failure with provider mocks.
### STI-106 — Retry, budget guard và observability

**Mục tiêu:** Vận hành pipeline có thể chẩn đoán và kiểm soát chi phí. **Phụ thuộc:** STI-105, DEC-03.

- [ ] Retry transient network/5xx tối đa 3 lần với backoff+jitter; auth/input/schema errors không retry vô hạn.
- [ ] Theo dõi last success, success rate, latency, counts, cost, partial status, schema version.
- [ ] Chặn/đánh dấu run vượt spend/item limit; log lỗi theo stage và không lộ secret.

**Xác minh:** Mock transient error, auth error và budget overrun.

### Checkpoint — Ingestion

- [ ] Raw truy ngược được từ manifest về run/provider.
- [ ] Bốn luồng có contract xác minh hoặc trạng thái chưa khả dụng được ghi rõ.
- [ ] Lỗi nguồn riêng lẻ không làm mất dữ liệu nguồn còn lại.

## Phase 2 — Silver, data quality và trend engine (P0)

### STI-201 — Normalize records và thời gian

**Mục tiêu:** Chuyển provider payload sang Silver contract. **Phụ thuộc:** STI-101, STI-104.

- [ ] Chuẩn hóa Unicode, hashtag/alias, giữ giá trị gốc và display name.
- [ ] Phân biệt `collected_at` với `observed_at`/observation window; timestamp lưu UTC.
- [ ] Giữ source, scope, confidence, run ID và provenance qua mọi transform.

**Xác minh:** Unit tests cho normalization, timezone và nullable fields.

### STI-202 — Iceberg Silver schema và snapshot keys

**Mục tiêu:** Chốt grain để giữ lịch sử snapshot. **Phụ thuộc:** STI-001, STI-201.

- [ ] Schema được version hóa; actor fields không làm nhiễm shared contract.
- [ ] Snapshot identity giữ source/mode, entity/item identity và observation window/run.
- [ ] Metric thiếu được lưu `NULL`, không đổi thành 0; dedup không xóa lịch sử.

**Xác minh:** Schema compatibility checks và test lưu hai thời điểm của cùng entity.

### STI-203 — Quality rules và quarantine

**Mục tiêu:** Phát hiện dữ liệu lỗi mà vẫn bảo toàn Bronze. **Phụ thuộc:** STI-201, STI-202.

- [ ] Kiểm tra schema, provenance, timestamp, market label, duplicate rate và metrics.
- [ ] Record lỗi vào quarantine với rule/error/run_id; quality counts gắn với run.
- [ ] Lỗi/truncated data không được trình bày thành “không có trend”.

**Xác minh:** Fixture lỗi được bắt và truy ngược về Bronze.

### STI-204 — Taxonomy, trend entities và aliases

**Mục tiêu:** Tách canonical trend khỏi alias/hashtag/keyword/member items. **Phụ thuộc:** STI-201, STI-202.

- [ ] Hỗ trợ category chính, tags phụ, language và taxonomy version.
- [ ] Chuẩn hóa tiếng Việt có dấu/không dấu, slang; giữ bản gốc.
- [ ] Lưu alias cùng phương pháp/confidence/evidence khi được match.

**Xác minh:** Fixture tiếng Việt/Anh/slang cho normalization và mapping.

### STI-205 — Gold trend snapshots

**Mục tiêu:** Tạo mart có grain so sánh rõ. **Phụ thuộc:** STI-202–204.

- [ ] Grain gồm trend/entity, platform, market scope, source_type và observation window.
- [ ] Có rank/volume/metrics khả dụng, sample size, confidence, freshness, run reference và transform version.
- [ ] Build idempotent; partial run không ghi đè last-good snapshot.

**Xác minh:** Rebuild cho kết quả tương đương; test partial run không thay thế last-good.

### STI-206 — Popularity score

**Mục tiêu:** Tính score tái lập được từ evidence. **Phụ thuộc:** STI-205; enrichment nếu score cần post/creator data.

- [ ] Lưu score, thành phần và formula version.
- [ ] Chuẩn hóa trong platform + market + source type; không so raw views giữa platform.
- [ ] Quy định missing inputs; không điền giá trị giả.

**Xác minh:** Golden fixtures cho score, missing fields và cohort normalization.

### STI-207 — Growth score và lifecycle

**Mục tiêu:** Tính growth/lifecycle khi lịch sử đủ điều kiện. **Phụ thuộc:** STI-205–206.

- [ ] Velocity/acceleration dùng cùng series/source/platform/market/time window.
- [ ] Growth unavailable khi thiếu snapshots; lifecycle dùng rolling window, persistence và versioned thresholds.
- [ ] Lưu components, threshold version và coverage.

**Xác minh:** Tests cho thiếu history, noisy snapshots, xu hướng tăng/giảm và đủ history.

### Checkpoint — Trend history

- [ ] Có lineage raw → Silver → Gold theo run.
- [ ] Rerun/backfill không duplicate hoặc xóa snapshot history.
- [ ] Score/growth chỉ xuất hiện khi đầu vào và cohort so sánh đủ điều kiện.

## Phase 3 — Enrichment và intelligence data (P1)

> Bounded enrichment is required for the full analyst data flow and must be completed before analyst acceptance. AI Analyst is a separate optional batch stage.

### STI-301 — Sampled public posts và metrics snapshots

**Mục tiêu:** Bổ sung content evidence có giới hạn. **Phụ thuộc:** STI-001/002/103/104/202.

- [ ] Sample size và cadence cấu hình riêng; không scrape toàn bộ post mặc định.
- [ ] `content_items` lưu identity theo platform + external ID; source/market/run/seed lineage lưu trong `content_sightings` và evidence bridges.
- [ ] Tách post identity khỏi metrics snapshot; metrics có `captured_at`, thiếu metric là NULL.
- [ ] Lưu source/provenance/scope; không thu thập private content hoặc credentials cá nhân.
- [ ] Deduplicate content identity giữa sources/seeds mà vẫn giữ riêng từng sighting và attribution.

**Xác minh:** Fixture qua Bronze/Silver; nhiều lần capture tạo nhiều snapshots.
- [ ] Same external content ID found through multiple sources/seeds creates one `content_items` identity and separate `content_sightings` rows.
- [ ] When neither stable external ID nor verified canonical URL exists, only deduplicate within a run; never use rank as a cross-run ID.

### STI-302 — Creator, hashtag và sound datasets

**Mục tiêu:** Enrich entity từ provider/mode đã xác minh. **Phụ thuộc:** STI-001/002/301.

- [ ] Entity và creator metric snapshots có provenance, scope và observed time.
- [ ] Enrichment chạy cadence riêng, chỉ cho tập trend được chọn.
- [ ] Tuân thủ spend/maxItems limits.

**Xác minh:** Kiểm tra keys, provenance và lịch chạy không lặp ngoài config.

### STI-303 — Cross-platform/entity matching

**Mục tiêu:** Lưu quan hệ trend mà không gộp nhầm. **Phụ thuộc:** STI-204/205; STI-301 nếu dùng content.

- [ ] Lưu match method, confidence, evidence và algorithm version.
- [ ] Match không chắc chắn giữ riêng/chờ review; cùng spelling không tự đủ điều kiện gộp.
- [ ] Quan hệ shared/leading/migration có thời điểm và evidence.

**Xác minh:** Fixtures cho match đúng, sai và uncertain.

### STI-304 — Global → VN opportunity candidates

**Mục tiêu:** Tạo candidate từ Global evidence và VN coverage. **Phụ thuộc:** STI-205/207/303.

- [ ] Candidate lưu components, evidence IDs và formula version.
- [ ] Phân biệt `not observed` với `no data`/source failure.
- [ ] Không gọi candidate là forecast; thiếu coverage không bị diễn giải là novelty.

**Xác minh:** Test có/không có VN observation, stale source và thiếu coverage.

### STI-305 — Batch AI insights có bằng chứng

**Mục tiêu:** Phân loại/tóm tắt trend hoặc tạo content suggestions theo batch/on-demand. **Phụ thuộc:** STI-205; STI-301 tùy insight; DEC-05.

- [ ] Insight lưu model/provider, prompt version, evidence IDs, generated_at, confidence và status.
- [ ] Không evidence thì trả insufficient data; không tạo số liệu không có nguồn.
- [ ] Batch/on-demand theo budget; không gọi LLM cho từng raw item mặc định.

**Xác minh:** Mock tests cho provenance, empty evidence và output schema.

### STI-306 — Trend/data-health alerts

**Mục tiêu:** Tạo alert có evidence và chống gửi trùng. **Phụ thuộc:** STI-106/207/304; DEC-05.

- [ ] Rules/thresholds có version; alert kèm source, window và evidence.
- [ ] Failure/truncation không tạo cảnh báo “không có trend” giả.
- [ ] Lưu trạng thái gửi/acknowledgement theo channel đã chọn.

**Xác minh:** Tests cho stale, repeated failures, threshold và dedupe.

## Phase 4 — Data-serving API (P1)

> Chỉ bao gồm API/data contract cần cho consumers; không bao gồm giao diện.

### STI-401 — Chốt data API contract và serving path

**Mục tiêu:** Chốt response schema, query path và latency needs. **Phụ thuộc:** STI-205, DEC-04.

- [ ] Contract filters theo platform/market/source_type/time và trả freshness, provenance, confidence, observation window.
- [ ] Serve normalized detail/evidence from Silver and summaries/rankings from Gold; do not serve raw Bronze payloads by default.
- [ ] Chọn Gold qua Trino hoặc projection PostgreSQL có watermark, idempotent sync và rebuild procedure.
- [ ] Không trả raw payload/secrets mặc định; platform-specific metrics giữ rõ đơn vị.

**Xác minh:** Ví dụ response cover normal, empty, stale và partial source.

### STI-402 — Trend overview/detail/history endpoints

**Mục tiêu:** Phục vụ Gold trend mart qua API. **Phụ thuộc:** STI-401/205/207.

- [ ] Hỗ trợ overview, list/detail/history và filters có trong data model.
- [ ] Pagination/sort ổn định; trả `last_updated`, freshness, sample size.
- [ ] Không gộp ranking khác source_type thành một ranking không phân biệt nguồn.

**Xác minh:** Integration tests đối chiếu response với Gold fixtures.

### STI-403 — Evidence, comparison và opportunity endpoints

**Mục tiêu:** Phục vụ intelligence datasets khi chúng được triển khai. **Phụ thuộc:** STI-301/303/304/401.

- [ ] Chỉ bật endpoint cho dataset đã có; giữ evidence và match confidence.
- [ ] So sánh chỉ trong cohort phù hợp, có source và time window.
- [ ] Phân biệt not observed, empty, stale và source error.

**Xác minh:** Integration tests cross-platform và Global→VN.

### STI-404 — Collection health endpoint và API safeguards

**Mục tiêu:** Expose pipeline status an toàn. **Phụ thuộc:** STI-106/401.

- [ ] Health/runs endpoint trả status, freshness, counts và error đã sanitize.
- [ ] Áp dụng auth/rate limit/cache theo deployment; không lộ secret.
- [ ] Query failure không trả dữ liệu cũ như thể mới.

**Xác minh:** API tests cho auth, pagination/rate limit và lỗi upstream.

### Checkpoint — Data products consumable

- [ ] Response truy ngược đến Gold/source run.
- [ ] Empty/stale/partial/failure được phân biệt.
- [ ] PostgreSQL không trở thành source of truth cạnh tranh với Iceberg Gold.

## Phase 5 — Replay, tối ưu và forecasting (P2)

### STI-501 — Replay/backfill và schema evolution

**Mục tiêu:** Chạy lại lịch sử an toàn khi đổi provider/transform. **Phụ thuộc:** STI-104/202/205.

- [ ] Backfill theo source/window có giới hạn concurrency/cost.
- [ ] Schema evolution có version; raw cũ vẫn đọc được hoặc có migration plan.
- [ ] Replay không sửa Bronze, không tạo duplicate và ghi lineage/version.

**Xác minh:** Backfill một khoảng thời gian bằng transform version mới, đối chiếu counts/lineage.

### STI-502 — Tối ưu chi phí và hiệu năng

**Mục tiêu:** Tối ưu dựa trên production-like metrics. **Phụ thuộc:** STI-106/205/402.

- [ ] Có baseline query latency, table/object size và provider spend.
- [ ] Partitioning/compaction/cache/cadence tuning không làm mất snapshot history.
- [ ] Có guardrail/cảnh báo khi vượt ngưỡng đã duyệt.

**Xác minh:** So sánh trước/sau trên workload mẫu; kết quả không đổi.

### STI-503 — Forecast backtesting

**Mục tiêu:** Chỉ phát triển forecast sau khi có đủ lịch sử. **Phụ thuộc:** STI-207/501, DEC-05.

- [ ] Định nghĩa minimum history, baseline model, backtest window và evaluation metrics.
- [ ] Lưu model/version, horizon, uncertainty và training data reference.
- [ ] Không trả forecast dưới ngưỡng history/coverage.

**Xác minh:** Backtest không dùng future data; kết quả được phân tích theo platform/market/source cohort.

## Thứ tự triển khai

```text
STI-001/002 → STI-101/102/103 → STI-104/105/106
           → STI-201/202/203/204 → STI-205 → STI-206/207
           → STI-301/302 (nếu enrichment được duyệt)
           → STI-303/304/305/306 → STI-401/402/403/404 → STI-501/502/503
```

## Definition of Done dùng chung

- [ ] Acceptance criteria đạt và có test phù hợp ở contract/unit/integration level.
- [ ] Schema, migration, config hoặc data contract liên quan được cập nhật.
- [ ] Có logging/metrics chẩn đoán nhưng không lộ secret hoặc raw data không cần thiết.
- [ ] Có provenance, idempotency và error handling phù hợp với ticket.
- [ ] Cập nhật runbook/spec nếu thay đổi contract hoặc hành vi vận hành.
