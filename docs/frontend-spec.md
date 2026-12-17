# Đặc tả Frontend: Social Trend Intelligence (STI)

**Trạng thái:** Ready for UI implementation  
**Tài liệu gốc:** [instagram-trend-intelligence-spec.md](instagram-trend-intelligence-spec.md), [schemas.py](../src/sti/api/schemas.py)

---

## 1. Tổng quan & Nguyên tắc hiển thị cốt lõi

Ứng dụng web phục vụ 3 năng lực chính: **Trend Radar** (phát hiện/giám sát), **Trend Intelligence** (phân tích vòng đời & động lực), và **Content Opportunity Engine** (cơ hội Global → VN & gợi ý nội dung).

### Quy tắc bắt buộc trên mọi màn hình (Data Integrity Rules)
1. **Luôn hiển thị Provenance & Freshness:** Mọi màn hình/bảng dữ liệu phải hiển thị `observation_window` (khung thời gian quan sát), `source_id` / `source_type`, `freshness_utc` (lần chạy thành công gần nhất), và `is_truncated`.
2. **Không đánh đồng lỗi nguồn với "Không có trend":** Nếu `meta.status` là `partial`, `stale`, hoặc `is_truncated = true`, UI phải hiện banner cảnh báo rõ ràng, tuyệt đối không hiển thị "No trends found".
3. **Phân biệt rõ độ tin cậy thị trường (`market_confidence`):** Không gộp `GLOBAL`, `VN` (official/regional) và `VN_DISCOVERY` (seed/locale search) thành một bảng xếp hạng chung.
4. **Không so sánh trực tiếp raw views giữa Instagram và TikTok:** Chỉ so sánh dựa trên điểm chuẩn hóa (`popularity_score`, `growth_score`, percentile).

---

## 2. Tech Stack & Kiến trúc FE

- **Framework:** Next.js 15+ (App Router), React 19, TypeScript 5.x.
- **Rendering & Data Fetching:** **Next.js Server Components (SSR)** làm mặc định.
  - Toàn bộ dữ liệu từ FastAPI được fetch trực tiếp từ Server Components (`page.tsx`) thông qua `fetch` với `cache: "no-store"` (hoặc `next: { revalidate: ... }` tùy màn hình).
  - Bộ lọc, sắp xếp và phân trang (`market`, `platform`, `stage`, `sort`, `limit`, `offset`) được đồng bộ qua **URL Search Params** (`searchParams` trong `page.tsx`).
  - Dùng `loading.tsx` và `<Suspense>` của Next.js để hiển thị skeleton mượt mà khi chuyển trang/đổi filter.
  - Không dùng TanStack Query hay client-side state management phức tạp. Chỉ dùng Client Components (`"use client"`) cho các thành phần tương tác UI (Filter bar cập nhật URL, Popover, Chart, hoặc `router.refresh()` định kỳ ở trang `/health`).
- **Styling & UI:** Tailwind CSS, shadcn/ui (hoặc Radix UI) đảm bảo WCAG 2.1 AA.
- **Charts:** Recharts hoặc ECharts (bọc trong Client Component).

### Cấu trúc thư mục đề xuất
```text
src/
├── app/
│   ├── layout.tsx              # App shell, Sidebar/Navbar
│   ├── loading.tsx             # Global loading skeleton
│   ├── page.tsx                # 1. Overview (Server Component)
│   ├── trends/
│   │   ├── global/page.tsx     # 2. Global Trends
│   │   ├── vietnam/page.tsx    # 3. Vietnam Trends
│   │   └── [id]/page.tsx       # 7. Trend Detail
│   ├── compare/page.tsx        # 4. Market Comparison & Opportunities
│   ├── analytics/
│   │   ├── instagram/page.tsx  # 5a. Instagram Analytics
│   │   └── tiktok/page.tsx     # 5b. TikTok Analytics
│   ├── explorer/page.tsx       # 6. Trend Explorer
│   ├── insights/page.tsx       # 8. AI Insights & Content Ideas
│   └── health/page.tsx         # 9. Data Health & Collection Runs
├── components/
│   ├── ui/                     # shadcn/ui primitives
│   ├── sti/                    # Shared STI components (FreshnessBanner, MarketBadge, ...)
│   └── charts/                 # Client-side chart wrappers
├── lib/
│   ├── api/                    # Server-only API client gọi FastAPI
│   └── formatters.ts           # Format UTC -> Asia/Ho_Chi_Minh, số liệu, điểm số
└── types/
    └── api.ts                  # TypeScript interfaces khớp với schemas.py
```

---

## 3. API Contract & Data Mapping

Mọi response từ Backend ([schemas.py](../src/sti/api/schemas.py)) đều tuân theo wrapper chuẩn `ApiResponse<T>`:

```typescript
export interface ApiMeta {
  total: number;
  limit: number;
  offset: number;
  freshness_utc: string | null;
  observation_window: {
    start_utc: string | null;
    end_utc: string | null;
  } | null;
  source_id: string | null;
  market_scope: "GLOBAL" | "VN" | "VN_DISCOVERY" | null;
  market_confidence: number | null; // 0.0 - 1.0
  is_truncated: boolean;
  status: "ok" | "empty" | "stale" | "partial";
}

export interface ApiResponse<T> {
  data: T;
  meta: ApiMeta;
}
```

### Mapping Endpoints hiện có ([src/sti/api/routers/](../src/sti/api/routers/trends.py))
| Chức năng | Endpoint | Ghi chú |
|---|---|---|
| Danh sách Trends | `GET /api/v1/trends` | Filter: `market`, `platform`, `stage`, `period`, `sort`, `limit`, `offset` |
| Chi tiết Trend | `GET /api/v1/trends/{trend_id}` | Metadata, scores, lifecycle |
| Lịch sử Trend | `GET /api/v1/trends/{id}/history` | Dữ liệu vẽ biểu đồ theo thời gian |
| Bằng chứng (Posts/Reels/Videos) | `GET /api/v1/trends/{id}/evidence` | Danh sách bài viết công khai gắn với trend |
| Cross-platform Relationships | `GET /api/v1/relationships` | Trend chung, dẫn đầu hoặc dịch chuyển giữa IG & TikTok |
| Cơ hội Global → VN | `GET /api/v1/opportunities` | Danh sách `opportunity candidate` kèm điểm thành phần |
| AI Insights & Content Ideas | `GET /api/v1/insights` | Tóm tắt trend, gợi ý content (tắt khi `AI_ANALYST_ENABLED=false`) |
| System Health | `GET /api/v1/health` | Trạng thái hệ thống |
| Collection Runs | `GET /api/v1/runs` | Lịch sử chạy 4 pipelines, `execution_status`, `is_truncated` |

---

## 4. Shared UI Components (Design System)

1. **`<FreshnessBanner meta={meta} />`** (Server/Client):
   - Hiển thị `Last updated: {freshness_utc}` (convert sang `Asia/Ho_Chi_Minh` kèm tooltip UTC).
   - `status === "stale"` → Banner vàng: *"Dữ liệu có thể đã cũ so với lịch chạy."*
   - `status === "partial"` hoặc `is_truncated === true` → Banner cam: *"Dữ liệu bị giới hạn/cắt ngắn trong lần thu thập này."*
2. **`<MarketBadge scope={market_scope} confidence={market_confidence} />`**:
   - `GLOBAL`: Badge xanh dương (`Global Board`).
   - `VN`: Badge xanh lá (`VN Official/Regional`).
   - `VN_DISCOVERY`: Badge tím/xám (`VN Seed Discovery` — kèm tooltip giải thích đây là tín hiệu tìm kiếm theo seed, không phải BXH quốc gia).
   - `market_confidence`: `< 0.4` (Low - đỏ), `0.4–0.75` (Medium - vàng), `>= 0.75` (High - xanh).
3. **`<LifecycleBadge stage={lifecycle_stage} />`**:
   - Màu sắc phân biệt 5 giai đoạn: `EMERGING` → `GROWING` → `PEAK` → `DECLINING` → `EVERGREEN`.
4. **`<ScoreBreakdownPopover />`** (Client Component):
   - Hover/click vào điểm số để xem thành phần cấu thành:
     - **Popularity (`P`):** `V` (Volume), `E` (Engagement), `R` (Rank), `C` (Creator coverage).
     - **Growth (`G`):** `velocity`, `acceleration`, `consistency` (hiển thị `"N/A - Chưa đủ lịch sử"` nếu null).
     - **Opportunity (`O`):** `G_global`, `N_VN` (novelty), `F` (relevance), `L` (localization), `D` (diversity).
5. **`<UrlFilterBar />`** (Client Component):
   - Cập nhật URL Search Params bằng `useRouter().push()` / `useTransition()` để trigger Server Component re-render.

---

## 5. Chi tiết các Màn hình (Screens Specification)

### 5.1. Overview (`/`)
- **KPI Cards (4 thẻ):** Tổng số Trends đang theo dõi, Số Emerging Trends mới (24h), Số Global → VN Opportunity Candidates, Trạng thái 4 Pipelines (`x/4 Healthy`).
- **Growth Chart:** Biểu đồ đường thể hiện tốc độ tăng trưởng trend theo thời gian, tách biệt theo `platform` (`instagram` vs `tiktok`).
- **Platform Distribution:** Tỷ trọng trend theo `platform` và `lifecycle_stage`.
- **Emerging Trends List:** Top 5–10 trend ở giai đoạn `EMERGING` có `growth_score` cao nhất.
- **Global → VN Candidates:** Top 5 cơ hội nổi bật kèm nút xem chi tiết.
- **Collection Health Summary:** Trạng thái lần chạy gần nhất (15:00 hàng ngày).

### 5.2. Global Trends (`/trends/global`) & Vietnam Trends (`/trends/vietnam`)
- **Filter Bar:** `platform` (All / Instagram / TikTok), `source_type`, `category` (10 categories trong taxonomy), `lifecycle_stage`, `sort` (`popularity_score`, `growth_score`, `source_rank`).
- **Data Table:** Tên Trend (`display_name`), Platform, Market & Confidence Badge, Lifecycle, Popularity (`P`), Growth (`G`), Observations/Creators count, Freshness.
- **Lưu ý riêng cho Vietnam Trends:** Làm nổi bật sự khác biệt giữa nguồn `VN` và `VN_DISCOVERY`.

### 5.3. Market Comparison (`/compare`)
- **Tab 1: Opportunity Candidates (`GET /api/v1/opportunities`):** Bảng xếp hạng theo điểm `O`. Phân biệt rõ **"Not observed in VN"** (đã tìm nhưng chưa thấy) với **"No data"** (pipeline VN lỗi/chưa chạy). Gắn nhãn *"Opportunity Candidate"* (không dùng từ "Forecast").
- **Tab 2: Cross-Platform Overlap (`GET /api/v1/relationships`):** Hiển thị các trend xuất hiện ở cả IG và TikTok, kèm `matching_method` và `confidence`.

### 5.4. Trend Explorer (`/explorer`)
- Tìm kiếm sâu theo `topic`, `hashtag`, `sound`, `creator`, `content_format`, `language`, `date_range`, `min_confidence`.
- Hỗ trợ Pagination (`limit`, `offset`) qua URL Search Params.

### 5.5. Trend Detail (`/trends/[id]`)
- **Header:** `display_name`, `category`, `LifecycleBadge`, `MarketBadge`, nút quay lại.
- **Score Cards:** Popularity (`P`), Growth (`G`), Observation count, Content count, Creator count (kèm `<ScoreBreakdownPopover />`).
- **History Chart (`GET /api/v1/trends/{id}/history`):** Biểu đồ đa trục thể hiện `popularity_score`, `growth_score`, `observation_count` qua các `window_end`.
- **Evidence Posts/Reels/Videos (`GET /api/v1/trends/{id}/evidence`):** Grid hiển thị các bài viết công khai mẫu (caption, hashtag, audio, creator, metrics công khai; metric thiếu hiển thị `—`).
- **AI Explanation & Insights:** Hiển thị tóm tắt từ AI nếu có, bắt buộc kèm `model`, `prompt_version`, `generated_at`, và danh sách `evidence_ids` trích dẫn. Nếu thiếu dữ liệu, hiển thị `"Insufficient data"`.

### 5.6. AI Insights & Content Ideas (`/insights`)
- Hiển thị các gợi ý nội dung (hooks, format, ý tưởng theo từng nền tảng) từ AI Strategist.
- Nếu hệ thống trả về empty do `AI_ANALYST_ENABLED=false`, hiển thị Empty State giải thích tính năng AI Analyst đang tắt để tối ưu chi phí POC.

### 5.7. Data Health & Collection Runs (`/health`)
- **Auto-refresh nhẹ:** Client Component nhỏ dùng `setInterval` gọi `router.refresh()` mỗi 30 giây khi có job đang `RUNNING`.
- **Pipeline Status Cards:** 4 card đại diện cho 4 logical pipelines (`Instagram Global`, `Instagram VN_DISCOVERY`, `TikTok Global`, `TikTok VN`).
- **Runs Table (`GET /api/v1/runs`):** Hiển thị `run_id`, `source_id`, `market_scope`, `execution_status` (`PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLED`), `result_state`, `is_truncated`, `started_at`, `finished_at`, `records_collected`.

---

## 6. Yêu cầu phi chức năng (Non-Functional Requirements)

- **Responsive:** Hỗ trợ tốt trên Desktop (màn hình phân tích chính) và Tablet/Mobile (xem nhanh Overview & Trend Detail).
- **Accessibility:** Tuân thủ WCAG 2.1 AA, hỗ trợ điều hướng bàn phím cho bảng dữ liệu, filter và popover.
- **Security:** Toàn bộ lời gọi FastAPI thực hiện từ Next.js Server; không lộ internal URL, credentials hay raw Bronze payloads ra browser.
