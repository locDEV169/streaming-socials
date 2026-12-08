# Đặc tả Social Trend Intelligence (Instagram + TikTok)

**Trạng thái:** Đặc tả đã hợp nhất theo lựa chọn trong shared chat; chờ xác nhận chi tiết triển khai và ngân sách.  
**Phạm vi đã chốt:** Instagram + TikTok; Việt Nam + Global; lịch thu thập mục tiêu mỗi giờ; không gồm YouTube.  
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
| Instagram Global | `yugenox/instagram-trends-scraper` | Instagram Trends Board chung; keyword, rank, post count, featured reel, profiles/categories và top posts tùy cấu hình. Không có country input. Dùng làm `GLOBAL` board proxy, không đại diện mọi quốc gia. |
| Instagram Vietnam | Keyword/hashtag/Reels discovery bằng Actor Instagram scraper; có thể bổ sung `agentx/instagram-trending-scraper` với `country: Vietnam` | Đây là discovery theo seed/locale và tín hiệu nội dung, không phải bảng xếp hạng quốc gia chính thức. Country ảnh hưởng locale/ranking nhưng không đảm bảo nội dung/creator ở Việt Nam. |
| TikTok Global | TikTok discovery Actor cho `trending_feed`, global chart hoặc hashtag/topic search | Lưu riêng loại feed/chart/search. Search theo keyword không mặc nhiên là ranking Global. |
| TikTok Vietnam | TikTok Creative Center region `VN` và/hoặc Actor hỗ trợ feed/hashtag/creator theo `region: VN` | Ưu tiên nguồn Creative Center cho trend hashtag khu vực khi khả dụng. Với Actor, xác minh chính xác mode nào được geo-scope; query/search mode có thể không lọc quốc gia. |

Actor adapters phải thay thế được mà không đổi schema/dashboard. Tài liệu, input, output, giới hạn, giá và khả năng theo vùng thay đổi; kiểm tra lại trước mỗi lần nâng phiên bản. Tham khảo: [Yugenox Instagram Trends](https://apify.com/yugenox/instagram-trends-scraper), [AgentX Instagram Explore](https://apify.com/agentx/instagram-trending-scraper), [Coregent TikTok discovery](https://apify.com/coregent/tiktok-trend-discovery-scraper), [Unseenuser TikTok trends](https://apify.com/unseenuser/tiktok-search-scraper), [TikTok Creative Center VN](https://ads.tiktok.com/creative/creativeCenter/trends?region=VN).

### Gắn nhãn thị trường

- `GLOBAL`: board/chart thật sự global hoặc global feed/chart được nguồn chỉ rõ.
- `VN`: nguồn/endpoint có filter Vietnam hoặc Creative Center region VN.
- `VN_DISCOVERY`: query/hashtag/locale discovery nhằm nghiên cứu Việt Nam nhưng không có ranking theo quốc gia được bảo đảm.
- `market_confidence`: mức tin cậy về địa lý nguồn, không phải độ chính xác của nội dung. Confidence phải đi cùng `source_type` và không được dùng để khẳng định quốc tịch/vị trí creator.

## 3. Lịch thu thập và quản lý chi phí

**Mục tiêu lịch:** hourly cho bốn luồng chính: TikTok VN, TikTok Global, Instagram Global, Instagram VN. Các job tốn kém hơn chạy thưa hơn để kiểm soát chi phí:

| Job | Lịch mục tiêu | Ghi chú |
| --- | --- | --- |
| TikTok VN/Global trend feed hoặc hashtag ranking | 1 giờ | Chọn mode có market scope rõ; snapshot kể cả khi không có record mới. |
| Instagram Global Trends Board | 1 giờ | Bắt đầu `TRENDING_NOW`, postsPerKeyword thấp; mở rộng sections sau khi tính budget. |
| Instagram VN seed/hashtag discovery | 1 giờ | Theo dõi tập seed có quản lý, snapshot kết quả; ranking nội bộ, không phải ranking Instagram chính thức. |
| Instagram VN Reels enrichment | 3 giờ | Không lấy toàn bộ bài của mọi keyword mỗi giờ. |
| TikTok sounds và creator enrichment | 3–6 giờ | Chỉ enrich trend/creator đáng chú ý. |
| AI deep analysis | 6 giờ hoặc theo yêu cầu | Phân tích batch những xu hướng mới/tăng nhanh, tránh gọi LLM mỗi record. |
| Daily trend report | 24 giờ | Tóm tắt có dẫn chứng và freshness. |

Incremental scraping nghĩa là giảm enrichment lặp lại; vẫn cần snapshot định kỳ để đo biến động. Deduplicate theo platform + external ID + snapshot/run. Chặn concurrent run trùng nguồn/mode; cấu hình concurrency, `maxItems`, Apify budget limit và cảnh báo chi phí trước production.

## 4. Bốn pipeline thu thập

### A. Instagram Global

Input khởi điểm (xác nhận lại schema Actor khi triển khai):

```json
{
  "sections": ["TRENDING_NOW"],
  "postsPerKeyword": 3,
  "newerThan": "7 days",
  "maxItems": 1000
}
```

Workflow: lấy board → lưu trend rows/rank/post count → lấy sample posts theo keyword → enrich caption, hashtag và engagement khi nguồn trả về → tạo snapshot mỗi run. Không lấy toàn bộ 400 entries × nhiều posts trong mọi giờ nếu chưa phê duyệt chi phí.

### B. Instagram Vietnam

Instagram không cung cấp cùng loại board quốc gia đáng tin cậy trong Actor Global. Dùng discovery nhiều nguồn:

1. Seed keyword tiếng Việt/Anh theo taxonomy và ngành hàng.
2. Seed hashtag (ví dụ beauty, fashion, food, travel, technology) có version/config và lịch rà soát.
3. Thu thập public Reels/posts từ keyword/hashtag; ưu tiên bài 24–72 giờ gần nhất nếu Actor hỗ trợ lọc ngày.
4. Tính thứ hạng nội bộ từ freshness, tốc độ tăng engagement, độ phủ creator và mức phù hợp ngôn ngữ/nội dung Việt Nam.
5. Gắn nhãn `VN_DISCOVERY` và mô tả kết quả là quan sát thị trường theo seed, không phải ranking chính thức.

`agentx/instagram-trending-scraper` có thể bổ sung Explore locale Vietnam; lưu `source_type=explore_locale` và không thay thế discovery/market validation.

### C. TikTok Global

Dùng Actor hỗ trợ global trending feed/chart cho loại dữ liệu đó. Keyword/hashtag search được lưu riêng dưới `source_type=keyword_search`/`hashtag_search`; không gắn nhãn Global trending board nếu nguồn chỉ trả kết quả search. Có thể thu video, hashtag, sounds và creator theo giai đoạn.

### D. TikTok Vietnam

Ưu tiên Creative Center với region `VN` cho hashtag trends chính thức theo khu vực. Dùng Actor hỗ trợ `region=VN` cho trending feed/popular hashtags/creators khi mode xác nhận có geo-scope. Search-by-keyword/hashtag phải được lưu là discovery, vì input region không nhất thiết lọc search results.

### Chu trình thực thi chung

1. Scheduler tạo job có `run_id`, source, market, mode, window và input đã bỏ secret.
2. Actor adapter start run → poll status có backoff → lấy dataset sau khi hoàn tất.
3. Validate schema, item count, market/source labels; ghi raw payload và run manifest.
4. Chạy normalize/dedup/enrichment và tính snapshot score.
5. Lỗi ở nguồn nào thì đánh dấu nguồn đó; các nguồn khác tiếp tục cập nhật.

## 5. Chuẩn hóa và ghép trend

- Chuẩn hóa Unicode, lowercase, khoảng trắng, punctuation và hashtag prefix; giữ `display_name` nguyên bản.
- Chuẩn hóa ngôn ngữ: tiếng Việt có dấu/không dấu, tiếng Anh xen kẽ, slang và hashtag viết liền. Không xoá bản gốc.
- Taxonomy đề xuất: Entertainment, Lifestyle, Beauty, Fashion, Food, Travel, Technology, Education, Business, Fitness; hỗ trợ category chính + tags phụ.
- Tách `trend_entity` (chủ đề chuẩn) khỏi các alias/hashtag/keyword và bài thành viên.
- Cross-platform matching kết hợp normalized keyword, embedding/semantic similarity, caption similarity, hashtag co-occurrence và topic classification. Lưu confidence/method; trường hợp confidence thấp cần review, không gộp tự động.
- Không so trực tiếp số view giữa Instagram và TikTok như cùng một thước đo. Chuẩn hóa percentile theo platform + market + source type.

## 6. Data model

Tài liệu repo hiện dùng Airflow + MinIO + Iceberg/Trino cho lakehouse. Đề xuất mở rộng catalog hiện có và tạo serving API riêng; không ép trend data vào bảng comments/sentiment. Nếu chọn PostgreSQL làm transactional serving store thì cần chốt đồng bộ và source of truth trước migration.

### Collection/monitoring

- `sources`: platform, actor/source name, source_type, version, active state.
- `source_configs`: mode, market, schedule, seed set, limits; secret chỉ tham chiếu secret store.
- `collection_runs`: run_id, source_id, market, status, started/finished_at, dataset_id, rows, cost estimate, schema version.
- `collection_errors`: run_id, stage, error class/message, retry count, occurred_at.

### Raw and normalized

- Bronze `raw_trend_items`: append-only raw JSON, source/run provenance, collected_at, external ID.
- Silver `social_posts`: platform, external_id, creator_id, caption, URL, language, market/source_type.
- Silver `post_metrics_snapshots`: post_id, views/plays, likes, comments, shares, saves, captured_at.
- Silver `creators` + `creator_metrics_snapshots`: creator identity and time-varying public counts.
- Silver `hashtags` + `post_hashtags`: normalized hashtag and membership.

### Trend intelligence

- `trend_entities`: canonical name, category, language, created_at.
- `trend_aliases`: trend_id, alias, normalized_alias, platform, match_method, confidence.
- `trend_members`: trend_id, post_id/hashtag_id, membership confidence and evidence.
- Gold `trend_snapshots`: trend_id, platform, market, source_type, volume, score, rank, lifecycle, captured_at, source_confidence.
- `trend_relationships`: cross-platform/market links, similarity, relationship type and evidence.
- `trend_classifications`, `ai_insights`, `content_recommendations`, `trend_predictions` (prediction tables reserved for later phase).
- `alerts`, `alert_rules`, `system_health`, `api_usage`.

Logical unique keys: `platform + external_id` for posts; `source_id + run_id + item_id` for raw items; `trend_id + platform + market + source_type + captured_at` for snapshots. Missing metrics remain NULL, not zero.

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

Suggested FastAPI service boundary (implementation stack can follow repo conventions):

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
  → raw object storage (MinIO)
  → normalization + deduplication + enrichment
  → Iceberg Silver / Gold (Trino)
  → STI API (FastAPI or repo-standard API)
  → dashboard (existing BI/shared UI shell; product choice TBD)
```

The current repo already documents Airflow, MinIO, Iceberg and Trino. Reuse these for ingestion/history unless implementation review shows otherwise. Keep the STI schema and API boundary separate from sentiment/comment workflows. The linked chat suggested PostgreSQL + FastAPI + Redis + n8n + Next.js and a separate backend/database with shared UI shell; this remains an alternative deployment shape, not a confirmed repo change. Avoid introducing both Iceberg and PostgreSQL as competing sources of truth without a defined serving/sync strategy.

Suggested modules: `collectors/instagram`, `collectors/tiktok`, `processors/normalize`, `trend_engine`, `ai`, `api`, `dashboard`, `monitoring`. Actor-specific fields stay inside adapters; shared schema is platform-neutral with nullable platform-specific extensions.

## 12. Data quality, retries and monitoring

Track Last Successful Run, success rate, records, duplicate rate, missing metrics, source latency, cost, market coverage and schema version.

- Retry transient network/5xx errors up to 3 times with exponential backoff/jitter.
- Do not retry invalid input, auth failure or schema drift indefinitely; quarantine/dead-letter and alert.
- No overlapping duplicate collection job for the same source/config/window.
- Preserve partial runs as `PARTIAL`; don't overwrite latest successful snapshot.
- Alert after repeated missing/stale runs; isolate failures by actor/source.
- Detect sudden count/schema shifts and cost-limit overruns.
- Dashboard marks data stale after two missed hourly windows, configurable by source.

## 13. Security and data use

Store `APIFY_TOKEN` and AI credentials only in backend secret storage. Exclude secrets from inputs/logs/client bundle. Collect public data consistent with source terms and applicable policies. Decide retention for captions, creator metadata, post URLs and media before production; prefer storing metadata/URLs over downloading media unless needed and permitted. Record provenance for deletion/correction workflows.

## 14. Delivery phases

| Phase | Priority | Deliverable |
| --- | --- | --- |
| 1. Data foundation | P0 | Apify adapters, four market/platform pipelines, hourly schedule, raw storage, run manifests, cost/health metrics. |
| 2. Trend engine | P0 | Normalize/deduplicate, schema, taxonomy, snapshots, growth and lifecycle calculations. |
| 3. Intelligence | P1 | Cross-platform matching, Global → VN opportunities, creator analysis, batch AI insights, alerts. |
| 4. Dashboard/API | P1 | Overview, Global/VN, comparison, explorer/detail, data health. |
| 5. Optimization | P2 | Forecast backtesting, anomaly detection, cost tuning, model evaluation, trend migration analysis. |

Start with hourly trend history and source quality. Do not ship AI forecasting before sufficient history and evaluation.

## 15. Acceptance criteria

1. Instagram and TikTok each produce isolated Global and Vietnam-scoped/discovery pipelines with truthful `source_type` and market labels.
2. Main collection jobs target hourly cadence; slower enrichment is separately scheduled/configurable.
3. Each run is auditable and raw snapshots are retained; reruns are idempotent.
4. A failed source does not block other pipelines and dashboard freshness exposes the failure.
5. Growth/rank comparisons only use comparable source, platform, market and time windows.
6. Cross-platform/entity merges include matching method and confidence; uncertain matches are not silently merged.
7. Global → VN list distinguishes “not observed” from “no data” and includes evidence/components.
8. API and dashboard expose filters, provenance, freshness, confidence and pagination.
9. No secrets are exposed; cost and retry limits are enforced.

## 16. Decisions still open

These do not change the confirmed product scope, but should be resolved before production:

1. Collection strategy: **Hybrid (recommended in shared chat)**—Apify plus official regional sources where useful—or 100% Apify/custom collectors.
2. Content depth: full Trends + Posts + Creators + Hashtags + Sounds, or phase/limit costly enrichments.
3. UI integration: separate workspace, integrated existing dashboard, or shared UI shell with independent backend/data model. Shared UI shell + separate STI backend is the linked-chat recommendation.
4. Final serving stack/API deployment and whether existing Iceberg/Trino remains source of truth or a separate PostgreSQL serving store is introduced.
5. Monthly Apify/AI budget, retention policy, alert channels, seed owners and score thresholds.

## Repo impact

Current architecture reference: [architecture/architecture.md](../architecture/architecture.md). Existing Airflow DAGs, DDL and collector directories should be reviewed during implementation. This document is the product/technical spec only; it does not implement collectors, schema migrations, API or UI.
