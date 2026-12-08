# Social Trend Intelligence — Data Engineering Ticket Breakdown

**Nguồn:** [instagram-trend-intelligence-spec.md](instagram-trend-intelligence-spec.md)  
**Phạm vi:** Data engineering và data-serving API; không bao gồm frontend/dashboard UI.  
**Trạng thái:** Backlog đề xuất. Quyết định chưa chốt được đánh dấu `BLOCKED BY DECISION`.

## Kiến trúc nền

- Airflow điều phối batch; mỗi source/mode/market có run độc lập.
- MinIO lưu Bronze raw payload bất biến; Iceberg là định dạng bảng chuẩn cho Silver/Gold; Trino xử lý và truy vấn lakehouse.
- PostgreSQL lưu control-plane metadata. Gold là nguồn chuẩn lịch sử; PostgreSQL serving projection chỉ dùng nếu được duyệt và phải tái tạo được từ Gold.
- Timestamp dữ liệu lưu UTC; lịch chạy dùng timezone cấu hình. Mỗi record giữ provenance, source type và market scope.
- Không gắn nhãn `VN` cho search/locale nếu nguồn không xác nhận geo-scope; dùng `VN_DISCOVERY` khi phù hợp.

## Quyết định cần chốt

| ID | Quyết định | Ticket bị ảnh hưởng |
|---|---|---|
| DEC-01 | Dataset scope của MVP: trend observations, sampled posts/metrics, creators, hashtags, sounds; cadence và score inputs. | Silver schema, scoring, enrichment, chi phí |
| DEC-02 | Provider/mode được chấp thuận cho từng luồng; xác nhận geo-scope, schema và giới hạn. | Adapters, market labels, fixtures, collection coverage |
| DEC-03 | Guardrails trước live collection: budget/maxItems/concurrency/retry và retention/deletion. | Ingestion production, data governance |
| DEC-04 | API query Gold qua Trino hay có PostgreSQL serving projection? | Phase 4 serving; không chặn Phase 0 ingestion |
| DEC-05 | Alert channel, AI budget, seed maintenance và score/lifecycle thresholds. | Các ticket AI, discovery, scoring và alerts tương ứng; không phải một blocker chung |

`DEC-01` và `DEC-02` cần được chốt để hoàn tất schema/provider-specific ingestion. Có thể làm song song contract trung lập nguồn và control plane. Không bật live collection trước khi `DEC-02` và guardrails tối thiểu của `DEC-03` được duyệt. `DEC-04` để đến Phase 4. Alert channel chỉ cần trước khi bật alerts; score thresholds được version hóa ở ticket scoring/lifecycle.

## Phase 0 — Discovery và quyết định triển khai (P0)

Phase 0 là một **decision spike**, không phải giai đoạn xây pipeline. Mục tiêu là tạo ba artifact có người chịu trách nhiệm duyệt: (1) dataset scope matrix, (2) source feasibility matrix, (3) pilot operating guardrails. Spec hiện ghi phạm vi sản phẩm rộng hơn kiến trúc trend-only ở trao đổi trước; Phase 0 phải làm rõ MVP bao gồm phần nào, không tự suy diễn.

**Đề xuất mặc định để owner xem xét (chưa phải quyết định):** giữ mục tiêu bốn luồng Instagram/TikTok × VN/Global, nhưng MVP chỉ lưu trend observations và metadata mà nguồn trả trực tiếp; hoãn kho post/creator/sound đầy đủ, enrichment sâu và AI. Một luồng chỉ được tính vào coverage sau khi provider/mode xác minh được. Khi đầu vào popularity/growth không có, trả score/component là unavailable thay vì tạo giá trị giả.

### STI-001 — Chốt dataset scope và grain của MVP

**Mục tiêu:** Biến phạm vi sản phẩm trong spec thành danh sách dữ liệu có thể triển khai. **Phụ thuộc:** Không. **Owner quyết định:** Product/data owner.

- [ ] Với trend observations, posts/sample evidence, metrics snapshots, creators, hashtags và sounds, ghi `include / sample / defer`.
- [ ] Dataset được chọn có grain, observation timestamp/window, identity/dedup key, cadence và missing-value semantics.
- [ ] Ghi rõ score nào cần dataset nào; không để score phụ thuộc vào dữ liệu bị defer.
- [ ] Nêu phần khác nhau giữa scope sản phẩm trong spec (VN + Global, nhiều loại intelligence) và phạm vi MVP đã được duyệt.

**Artifact:** `MVP data scope matrix` được owner duyệt.  
**Xác minh:** Spec, data contract và backlog không mâu thuẫn; mọi metric/score MVP có đủ input được duyệt.

### STI-002 — Lập source feasibility matrix cho bốn luồng

**Mục tiêu:** Xác minh mode/provider nào có thể cung cấp từng luồng và nhãn market nào được phép dùng. **Phụ thuộc:** Chạy song song với STI-001 ở bước khảo sát; chốt lựa chọn sau khi scope rõ.

- [ ] Mỗi dòng ghi platform, market, source_type/mode, provider/actor version, input/output schema và fixture mẫu.
- [ ] Ghi bằng chứng về geo-scope, pagination/truncation, giới hạn, cadence khả dụng, error/auth behavior và đơn vị chi phí.
- [ ] Phân loại mỗi luồng là `supported`, `discovery-only`, hoặc `unsupported/deferred`; chỉ dùng `VN` khi có bằng chứng geo-scope, còn không dùng `VN_DISCOVERY`/nhãn phù hợp.
- [ ] Nếu một trong bốn luồng chưa có nguồn xác minh được, ghi rõ coverage MVP bị giới hạn; không tuyên bố đủ bốn pipeline live.

**Artifact:** `source feasibility matrix` kèm fixtures/evidence tham chiếu.  
**Xác minh:** Parser spike đọc fixtures; kiểm tra các field tùy chọn, null, pagination và truncation. Không yêu cầu E2E live test làm điều kiện CI.

### STI-003 — Chốt pilot guardrails, retention và ownership

**Mục tiêu:** Xác định điều kiện an toàn để bật pilot collection. **Phụ thuộc:** STI-002 để ước tính theo provider/mode. **Owner quyết định:** Data/platform owner và data/product owner.

- [ ] Có cadence theo source (hourly là mục tiêu spec, phụ thuộc khả năng/chi phí nguồn), maxItems, concurrency, spend cap và hành vi abort.
- [ ] Retry policy phân biệt transient errors với auth/input/schema errors; partial run không thay thế last-good snapshot.
- [ ] Tách retention Bronze raw phục vụ audit/replay khỏi retention captions, URLs, creator metadata hoặc media; có owner duyệt deletion/correction.
- [ ] Seed owner chỉ bắt buộc nếu dùng seed-based discovery; alert channel chỉ cần trước khi bật alerts; không ép chốt toàn bộ threshold scoring trong Phase 0.
- [ ] Cấu hình pilot được version hóa, không chứa secrets; chưa có cap/retention approval thì không chạy live collection.

**Artifact:** `pilot operating guardrails` và quyết định retention có owner.  
**Xác minh:** Có thể dựng secret-free config cho từng source; các giới hạn/retention có thể kiểm tra trước run.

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
| Canonical source/run envelope trung lập provider; PostgreSQL control-plane design/migration; MinIO/Bronze storage skeleton. | Chốt Silver entity tables và scoring inputs theo dataset scope; provider-specific production adapters; bật live collection. |
| Khảo sát provider docs, thu fixtures và kiểm tra contract ở chế độ bounded/offline. | Gắn market label chắc chắn, tuyên bố đủ bốn luồng hoặc chạy lịch hourly có chi phí thật khi chưa xác minh source/cap. |

**Rủi ro Phase 0:** Cao — scope MVP mơ hồ làm đổi schema/chi phí; geo-scope bị gắn nhãn quá mức. Trung bình — cố chốt serving API, alert channel và mọi score threshold quá sớm làm chậm ingestion dù không phụ thuộc trực tiếp.

## Phase 1 — Data foundation và ingestion (P0)

### STI-101 — Canonical source/run contract

**Mục tiêu:** Tạo hợp đồng chung độc lập provider. **Phụ thuộc:** STI-002.

- [ ] Có `run_id`, `source_id`, platform, source_type/mode, market scope, observation window, timestamps và schema version.
- [ ] Lưu provider/actor version, dataset ID, counts, cost estimate, secret-free config fingerprint và `market_confidence`.
- [ ] Định nghĩa rõ trạng thái `SUCCESS`, `PARTIAL`, `FAILED`.

**Xác minh:** Contract tests cho record hợp lệ, thiếu field và partial run.

### STI-102 — Control-plane metadata và migrations

**Mục tiêu:** Lưu source/config/run/errors trong PostgreSQL. **Phụ thuộc:** STI-101.

- [ ] Có cấu trúc tương đương `sources`, `source_configs`, `collection_runs`, `collection_errors`.
- [ ] Secret chỉ tham chiếu secret store; không lưu token trong DB/log.
- [ ] Có migration và repository thao tác được run/error.

**Xác minh:** Migration tạo schema sạch; test ghi/đọc record.

### STI-103 — Provider adapters và fixtures

**Mục tiêu:** Cô lập schema riêng của provider sau adapter. **Phụ thuộc:** STI-002, STI-101.

- [ ] Adapter xác thực input/output theo provider version và trả canonical records.
- [ ] Chuẩn hóa pagination, truncation, rate-limit, auth và transient errors.
- [ ] Fixture tests cover output hợp lệ, nullable fields và schema drift.

**Xác minh:** Tests chạy offline; drift tạo lỗi rõ ràng.

### STI-104 — Bronze raw objects và run manifest

**Mục tiêu:** Lưu raw để audit và replay. **Phụ thuộc:** STI-101, STI-103.

- [ ] Ghi append-only JSON/JSONL lên MinIO theo source/market/date/hour/run.
- [ ] Manifest lưu object key, checksum, item count, provider dataset ID, schema version và status.
- [ ] Giữ lại output partial/malformed có đánh dấu; không âm thầm bỏ raw.

**Xác minh:** Đọc lại object theo manifest; checksum/count khớp.

### STI-105 — Hourly collection orchestration

**Mục tiêu:** Chạy bốn pipeline độc lập theo cadence mục tiêu. **Phụ thuộc:** STI-102–104.

- [ ] DAG chạy độc lập theo source/mode/market; lỗi một nguồn không chặn nguồn khác.
- [ ] Chặn overlap trùng source/config/window; giới hạn concurrency và maxItems.
- [ ] Phân biệt empty result, failed, partial và stale; snapshot cả khi không có record mới.

**Xác minh:** DAG test với provider mock cho success, empty, partial và lỗi cô lập.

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

### STI-205 — Gold hourly trend snapshots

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

> Các ticket dưới đây phụ thuộc DEC-01. Nếu MVP trend-only, chuyển phase này ra sau MVP.

### STI-301 — Sampled public posts và metrics snapshots

**Mục tiêu:** Bổ sung content evidence có giới hạn. **Phụ thuộc:** STI-001/002/103/104/202.

- [ ] Sample size và cadence cấu hình riêng; không scrape toàn bộ post mặc định.
- [ ] Tách post identity khỏi metrics snapshot; metrics có `captured_at`, thiếu metric là NULL.
- [ ] Lưu source/provenance/scope; không thu thập private content hoặc credentials cá nhân.

**Xác minh:** Fixture qua Bronze/Silver; nhiều lần capture tạo nhiều snapshots.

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
