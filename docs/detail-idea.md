Dưới đây là bản thiết kế kỹ thuật (Technical Design Document) chi tiết từ A đến Z cho dự án **Vietnam Social Listening & Sentiment Lakehouse (TikTok & Instagram VN)** để bạn có thể bắt tay vào code ngay và tự tin giải thích sâu trong phỏng vấn.

---

### 1. Chi tiết Luồng Dữ liệu & Thiết kế Schema (Data Modeling)

Hệ thống tổ chức dữ liệu theo 3 tầng **Medallion Architecture** lưu trữ trên **MinIO** dưới định dạng **Apache Iceberg**:

#### Tầng 1: Bronze (`iceberg.bronze.raw_social_events`)

* **Mục đích:** Lưu trữ nguyên bản dữ liệu thô thu thập được (Append-only) để đảm bảo không bao giờ mất dữ liệu gốc nếu sau này muốn chạy lại thuật toán AI mới.
* **Cấu trúc cột:**
* `event_id` (STRING): Mã định danh duy nhất của sự kiện (`platform + "_" + comment_id/post_id`).
* `platform` (STRING): `'tiktok'` hoặc `'instagram'`.
* `post_id` (STRING): ID của video TikTok hoặc bài đăng Reels/Post Instagram.
* `author_username` (STRING): Tài khoản người bình luận.
* `raw_text` (STRING): Nội dung bình luận gốc (còn nguyên teencode, emoji, khoảng trắng thừa).
* `metrics_json` (STRING): Chuỗi JSON lưu chỉ số tương tác tại thời điểm quét (`{"likes": 120, "replies": 5, "video_views": 45000}`).
* `event_timestamp` (TIMESTAMP): Thời gian người dùng đăng bình luận.
* `ingested_at` (TIMESTAMP): Thời gian hệ thống thu thập được.

#### Tầng 2: Silver (`iceberg.silver.enriched_comments`)

* **Mục đích:** Dữ liệu đã được khử trùng lặp, làm sạch tiếng Việt và làm giàu bằng AI (dùng cơ chế `MERGE INTO` để cập nhật lượt like/reply mới nhất).
* **Cấu trúc cột:**
* `comment_id` (STRING - Primary Key logic): Khóa chính để thực hiện `MERGE`.
* `platform` (STRING): `'tiktok'` / `'instagram'`.
* `post_id` (STRING): ID bài viết gốc.
* `hashtag_group` (STRING): Nhóm chủ đề theo dõi (ví dụ: `Tech_Review`, `Food_DaNang`, `ECommerce_Sale`).
* `cleaned_text` (STRING): Văn bản đã chuẩn hóa teencode và giải nghĩa emoji.
* `sentiment_label` (STRING): `POSITIVE` | `NEGATIVE` | `NEUTRAL` | `SARCASTIC` (Mỉa mai).
* `sentiment_score` (DOUBLE): Điểm số từ `-1.0` đến `+1.0`.
* `aspect_category` (STRING): Khía cạnh được nhắc đến (`Price`, `Quality`, `Service_Attitude`, `Content_Creator`, `Other`).
* `is_spam` (BOOLEAN): Cờ đánh dấu bình luận seeding/rác.
* `like_count` (BIGINT): Số lượt thích cập nhật mới nhất.
* `updated_at` (TIMESTAMP): Thời điểm cập nhật bản ghi.

#### Tầng 3: Gold (`iceberg.gold.hourly_trend_pulse`)

* **Mục đích:** Bảng tổng hợp phục vụ trực tiếp cho Dashboard BI (Metabase/Superset) truy vấn với tốc độ mili-giây.
* **Cấu trúc cột:**
* `window_hour` (TIMESTAMP): Khung giờ tổng hợp (làm tròn theo giờ).
* `platform` (STRING): Nền tảng.
* `hashtag_group` (STRING): Chủ đề/Thương hiệu.
* `total_comments` (BIGINT): Tổng số bình luận sạch trong giờ.
* `positive_ratio` (DOUBLE): Tỷ lệ % bình luận tích cực.
* `negative_ratio` (DOUBLE): Tỷ lệ % bình luận tiêu cực + mỉa mai.
* `viral_velocity_score` (DOUBLE): Chỉ số đo tốc độ bùng nổ thảo luận so với trung bình 24h trước.
* `top_negative_aspect` (STRING): Vấn đề bị phàn nàn nhiều nhất trong khung giờ đó.

---

### 2. Chi tiết Các Thành Phần Kỹ Thuật (Micro-Architecture)

#### Thành phần A: Bộ Thu Thập Dữ Liệu Lai (Hybrid Ingestion Service)

Chạy dưới dạng 1 container Python độc lập (`social-collector`) đẩy dữ liệu vào **Redpanda (Kafka)**:

1. **Luồng dữ liệu thật (Live Scraper):** Dùng thư viện `playwright` (chạy headless browser với stealth plugin) hoặc `TikTokApi` để lấy bình luận từ các video công khai thuộc danh sách 5 hashtag mục tiêu tại Việt Nam mỗi 5 phút.
2. **Luồng dữ liệu bổ trợ (Replay Simulator):** Đọc từ bộ dữ liệu bình luận tiếng Việt (như **UIT-VSFC** hoặc bộ review thương mại điện tử Việt Nam), thay thế timestamp thành thời gian hiện tại và đẩy vào Redpanda với tốc độ 2–5 bình luận/giây.

* *Lý do thiết kế:* Đảm bảo khi bạn demo trực tiếp cho nhà tuyển dụng, biểu đồ luôn nhảy số liên tục ngay cả khi mạng bị giới hạn truy cập TikTok/IG.

1. **Kafka-to-MinIO Consumer:** Gom mỗi 200 tin nhắn từ Redpanda (hoặc tối đa 3 phút) thành 1 file `.parquet` nén Snappy, đẩy vào đường dẫn `s3://raw-vn-social/year=2026/month=12/day=07/batch_<uuid>.parquet`.

#### Thành phần B: Pipeline Điều Phối trên Apache Airflow 3

DAG chính mang tên `vn_social_sentiment_lakehouse` chạy định kỳ mỗi **15 phút** gồm 5 bước liên hoàn:

1. **Task 1: `scan_and_register_batches` (TaskFlow `@task`)**

* Quét bucket `raw-vn-social` trên MinIO, lấy danh sách các file `.parquet` mới.
* Nếu không có file mới, sử dụng `ShortCircuitOperator` để dừng DAG ngay lập tức (tiết kiệm tài nguyên).

1. **Task 2: `preprocess_vn_text.expand(file_key=...)` (Dynamic Task Mapping)**

* Tự động sinh ra $N$ task chạy song song tương ứng với $N$ file vừa tìm thấy.
* **Logic làm sạch tiếng Việt:**
* Chuyển chữ thường, xóa URL, xóa ký tự lặp vô nghĩa (`"đẹpppp quáaaaa"` $\rightarrow$ `"đẹp quá"`).
* Thay thế từ điển Teencode (`"k/ko/khum"` $\rightarrow$ `"không"`, `"đc/dc"` $\rightarrow$ `"được"`, `"nv"` $\rightarrow$ `"nhân viên"`, `"sp"` $\rightarrow$ `"sản phẩm"`, `"gato"` $\rightarrow$ `"ghen tị"`).
* Chuyển đổi Emoji sang văn bản ngữ nghĩa (`"😭"` $\rightarrow$ `"[cười_khóc]"`, `"💀"` $\rightarrow$ `"[cạn_lời]"`, `"🔥"` $\rightarrow$ `"[xuất_sắc]"`).
* Lọc bỏ spam (bình luận chứa số điện thoại 10 số, từ khóa `"vay vốn"`, `"tuyển dụng"`, `"inbox"`).

* Băm nội dung đã làm sạch (`SHA256`) để loại bỏ các bình luận trùng lặp trong cùng lô.

1. **Task 3: `analyze_sentiment_async.expand(clean_batch=...)` (Deferrable Operator)**

* Đây là điểm nhấn kiến trúc: Thay vì giữ Worker chờ phản hồi từ LLM, task gửi toàn bộ lô bình luận (đã gom nhóm 50 câu/lần) sang **Gemini API** (hoặc mô hình **PhoBERT** phục vụ qua FastAPI), nhận về `job_id` / future promise, sau đó gọi `self.defer()`.
* **Triggerer** siêu nhẹ sẽ theo dõi tiến trình. Khi API xử lý xong và trả về JSON chứa `sentiment_label`, `sentiment_score` và `aspect_category`, Triggerer đánh thức Worker để ghi kết quả tạm ra vùng staging.

1. **Task 4: `merge_to_iceberg_silver` (Trino SQL Operator)**

* Thực thi câu lệnh `MERGE INTO iceberg.silver.enriched_comments` thông qua **Trino**.
* Nếu `comment_id` đã tồn tại, cập nhật lại `like_count` mới nhất; nếu chưa tồn tại, chèn bản ghi mới. Sau đó chạy `ALTER TABLE ... EXECUTE optimize` để gộp các file Parquet nhỏ.

1. **Task 5: `build_gold_and_check_crisis` (Data Quality & Alerting)**

* Tổng hợp dữ liệu sang bảng `iceberg.gold.hourly_trend_pulse`.
* **Cơ chế Cảnh báo Khủng hoảng (Circuit Breaker / Alert):** Kiểm tra nếu `negative_ratio > 0.45` (trên 45% bình luận tiêu cực/mỉa mai) và `total_comments >= 50` trong 1 giờ qua, Airflow tự động gọi Webhook bắn tin nhắn cảnh báo đỏ kèm Top 3 bình luận tiêu cực nhất vào nhóm **Telegram**.

---

### 3. Cấu trúc Thư mục Dự án Chuẩn Production

```text
vn-social-lakehouse/
├── docker-compose.override.yml      # MinIO, Redpanda, Iceberg-REST, Trino, Metabase, Collector
├── Dockerfile                       # Airflow image cài sẵn trino, boto3, underthesea/regex, google-genai
├── dags/
│   └── vn_social_lakehouse_dag.py   # DAG chính dùng TaskFlow, Dynamic Mapping & Deferrable Operator
├── plugins/
│   └── operators/
│       └── async_llm_sentiment.py   # Custom Deferrable Operator + AsyncTrigger gọi API phân tích cảm xúc
├── collector/
│   ├── Dockerfile
│   ├── tiktok_scraper.py            # Thu thập dữ liệu thực tế từ TikTok/IG theo hashtag
│   ├── vn_comment_replayer.py       # Phát lại dữ liệu bình luận tiếng Việt theo thời gian thực
│   └── kafka_to_minio.py            # Gom lô micro-batch đẩy lên MinIO
├── include/
│   ├── dictionaries/
│   │   ├── vn_teencode.json         # Từ điển 300+ từ viết tắt/tiếng lóng mạng xã hội VN
│   │   └── emoji_sentiment.json     # Từ điển ánh xạ ngữ nghĩa emoji kiểu Việt Nam
│   └── sql/
│       ├── ddl_iceberg_tables.sql   # Script khởi tạo các bảng Bronze, Silver, Gold
│       ├── merge_silver.sql         # Câu lệnh MERGE INTO chuẩn Iceberg
│       └── aggregate_gold.sql       # Tính chỉ số Viral Velocity & Sentiment Ratio
└── README.md

```

---

### 4. Kịch bản Trình diễn (Live Demo Flow) trong 4 Phút

Để người xem thấy rõ giá trị của từng công nghệ trong hệ thống, bạn trình diễn theo đúng trình tự sau:

* **Phút 1 – Chứng minh luồng dữ liệu sống:** Mở màn hình chia đôi (Terminal chạy `collector` và giao diện **Redpanda Console**). Chỉ cho người xem thấy bình luận tiếng Việt đang đổ về từng giây và tự động đóng gói thành file Parquet trên **MinIO Console**.
* **Phút 2 – Trình diễn Airflow 3 hiện đại:** Mở **Airflow UI**, kích hoạt DAG. Chỉ rõ trên biểu đồ Graph:

1. Cách `preprocess_vn_text` tự động nhân bản thành nhiều task con theo số file trên MinIO (*Dynamic Task Mapping*).
2. Cách `analyze_sentiment_async` chuyển sang trạng thái **Deferred (màu tím)** để giải phóng tài nguyên Worker trong lúc chờ AI xử lý.

* **Phút 3 – So sánh dữ liệu & Time-Travel trên Trino:** Chạy câu query trên **DBeaver / Trino UI** so sánh cột `raw_text` (teencode khó hiểu) với cột `cleaned_text` và `sentiment_label` (đã bắt đúng sắc thái mỉa mai). Sau đó chạy thử lệnh `FOR TIMESTAMP AS OF` để minh họa tính năng quay ngược thời gian của Iceberg.
* **Phút 4 – Tình huống Khủng hoảng Truyền thông & Dashboard:** Chạy một script nhỏ bơm 60 bình luận chê bai sản phẩm vào hệ thống. Sau 1 chu kỳ chạy, điện thoại/máy tính của bạn nhận được **tin nhắn cảnh báo từ Telegram Bot**, đồng thời biểu đồ trên **Metabase** chuyển sang vùng báo động đỏ.
