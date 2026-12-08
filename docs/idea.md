Khi chuyển bài toán sang thị trường **TikTok / Instagram Việt Nam**, bài toán kỹ thuật trở nên thách thức và thực tế hơn hẳn vì hai yếu tố: **rào cản thu thập dữ liệu (anti-bot/rate-limit)** và **đặc thù ngôn ngữ tiếng Việt** (teencode, tiếng lóng, cảm xúc mỉa mai/châm biếm).

Mô tả chi tiết kiến trúc, cách lấy dữ liệu hợp lệ và điểm nhấn kỹ thuật cho hệ thống **Vietnam Social Listening & Sentiment Lakehouse** (TikTok & Instagram Việt Nam):

---

### 1. Bài toán Nguồn Dữ liệu: Lấy dữ liệu TikTok & Instagram VN như thế nào để chạy mượt?

Khác với Bluesky có luồng Firehose mở miễn phí, TikTok và Instagram siết chặt API chính thức. Để demo chạy ổn định 24/7 mà không bị khóa IP giữa chừng, bạn cần áp dụng chiến lược **Hybrid Ingestion (Thu thập Lai)**:

* **Nguồn 1: TikTok Research / Unofficially Maintained Wrapper (`TikTokApi` / `yt-dlp`) & Apify/RapidAPI:**
* Sử dụng một **Collector Worker (Python Playwright / Async)** chạy định kỳ mỗi 5–10 phút để quét danh sách các **Hashtag / Từ khóa hạt giống (Seed Hashtags)** đang thịnh hành tại Việt Nam (ví dụ: `#xuhuong`, `#reviewcongnghe`, `#tiktoknews`, `#dulichvietnam`, hoặc theo dõi một thương hiệu/sự kiện cụ thể).
* Thu thập metadata của video/bài viết mới nhất (`video_id`, `caption`, `hashtags`, `music_id`, `play_count`, `comment_count`) và **Top 50 bình luận mới nhất** của mỗi bài (vì bình luận mới là nơi thể hiện rõ cảm xúc thật của người dùng Việt).

* **Nguồn 2: Bộ Dữ Liệu Bình Luận Mạng Xã Hội Việt Nam (UIT-VSFC / ViHSD) kết hợp Time-Shifting:**
* Để đảm bảo buổi demo luôn có dòng chảy dữ liệu liên tục hàng chục bình luận/giây (ngay cả khi TikTok/Instagram đang chặn request từ IP mạng nhà bạn), bạn chạy song song một **Stream Simulator** phát lại hàng chục nghìn bình luận tiếng Việt thực tế qua **Redpanda (Kafka)** theo thời gian thực.

---

### 2. Kiến trúc Hệ thống End-to-End

```text
[TikTok / IG Scraper] ──┐
                        ├──▶ [Redpanda (Kafka)] ──▶ [Micro-batch Consumer] ──▶ [MinIO: raw-vn-social/]
[VN Comment Replay] ────┘                                                               │
                                                                                        ▼ (Mỗi 15 phút)
┌─────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                      APACHE AIRFLOW 3 (Astro CLI)                                       │
│                                                                                                         │
│  1. Scan & Deduplicate ──▶ 2. Dynamic Task Mapping (.expand())                                          │
│                                      │                                                                  │
│                                      ▼                                                                  │
│           3. Text Normalization (Chuẩn hóa Teencode/Emoji tiếng Việt)                                   │
│                                      │                                                                  │
│                                      ▼                                                                  │
│           4. Deferrable Operator (Gọi LLM / PhoBERT API phân tích cảm xúc tiếng Việt)                   │
│                                      │                                                                  │
│                                      ▼                                                                  │
│           5. Apache Iceberg MERGE INTO (Silver) ──▶ Tính chỉ số Viral & Sentiment (Gold)                │
└─────────────────────────────────────────────────────────────────────────────────────────────────────────┘
                                                                                        │
                                                                                        ▼
                                                                          [Metabase / Superset Dashboard]

```

---

### 3. Các Điểm Nhấn Kỹ Thuật "Ăn Tiền" Đặc Thù Cho Thị Trường Việt Nam

Nếu chỉ chạy phân tích cảm xúc tiếng Anh thì khá phổ biến, nhưng xử lý dữ liệu mạng xã hội Việt Nam giúp bạn ghi điểm tuyệt đối ở khâu **Data Cleaning & Domain Logic**:

#### A. Pipeline Tiền Xử Lý Tiếng Việt Chuyên Sâu (Vietnamese Text Normalization)

Trước khi đưa vào mô hình AI/LLM, một task trong Airflow thực hiện làm sạch dữ liệu đặc thù của Gen Z / người dùng TikTok Việt Nam:

* **Ánh xạ Teencode & Viết tắt:** Chuyển đổi từ điển tiếng lóng sang tiếng Việt chuẩn để tăng độ chính xác cho mô hình (`"ko/k/khum" -> "không"`, `"đc/dc" -> "được"`, `"vkl/vl" -> "rất"`, `"oke/okela" -> "tốt"`, `"gato" -> "ghen tị"`).
* **Chuyển đổi Emoji thành ngữ nghĩa:** Biến các biểu tượng cảm xúc đặc trưng trên TikTok (`😭`, `🤡`, `🔥`, `❤️`, `💀`) thành thẻ ngữ cảnh vì người Việt thường dùng `😭` hoặc `💀` để thể hiện sự buồn cười chứ không phải buồn bã.
* **Lọc bình luận rác (Spam/Seeding):** Loại bỏ các bình luận chứa số điện thoại, link affiliate, hoặc các câu seeding lặp lại hàng loạt (`"xin vía"`, `"hóng"`, `"chấm"`).

#### B. Phân Tích Cảm Xúc & Phát Hiện Khủng Hoảng Truyền Thông (Crisis Detection)

* Sử dụng **Deferrable Operator** trong Airflow để gửi các lô bình luận (batch 100 comments/request) sang **Gemini API** (với System Prompt hiểu sâu văn hóa mạng Việt Nam, nhận diện được cả câu nói **mỉa mai/cà khịa**) hoặc mô hình **PhoBERT** chạy local.
* Kết quả trả về cấu trúc chuẩn:
* `sentiment`: `POSITIVE` | `NEGATIVE` | `NEUTRAL` | `SARCASTIC` (Mỉa mai).
* `aspect` (Khía cạnh nhắc đến): `Chất lượng sản phẩm`, `Giá cả`, `Thái độ phục vụ / KOL`, `Drama / Tranh cãi`.

#### C. Công Thức Tính Độ "Nóng" (Viral Velocity) & Cập Nhật Bảng Iceberg (`MERGE INTO`)

* Số lượt xem (`views`) và bình luận (`comments`) của một video TikTok thay đổi liên tục theo từng giờ.
* Airflow dùng câu lệnh **`MERGE INTO` của Apache Iceberg** để cập nhật lại chỉ số tương tác mới nhất của các video cũ, đồng thời tính **Tốc độ tăng trưởng (Engagement Velocity)**:

$$\text{Viral Score} = \frac{\Delta \text{Comments} \times 3 + \Delta \text{Likes}}{\Delta \text{Time (hours)}}$$

* Nếu một chủ đề/hashtag có lượng bình luận `NEGATIVE` tăng đột biến hơn 40% trong vòng 30 phút, Airflow kích hoạt **Telegram Alert** cảnh báo ngay lập tức nguy cơ khủng hoảng truyền thông (Social Crisis).

---

### 4. Kịch Bản Demo Trực Quan Cho Nhà Tuyển Dụng

1. **Cho xem dữ liệu thô vs dữ liệu sạch:** Mở một bảng mẫu trên Trino cho người xem thấy một bình luận gốc cực kỳ khó hiểu trên TikTok (ví dụ: *"quán này bán đắt vãi chưởng, nv thái độ lồi lõm 💀 không bao giờ quay lại"*) được pipeline tự động chuẩn hóa và gắn nhãn chính xác: `Sentiment: NEGATIVE`, `Aspect: Thái độ phục vụ`.
2. **Trình diễn sức mạnh của Dynamic Task Mapping + Deferrable Operator:** Chạy một lô 500 bình luận qua Airflow UI, chỉ ra cách các task xử lý song song và giải phóng tài nguyên Worker trong lúc chờ API phân tích cảm xúc.
3. **Dashboard "Nhịp Đập Mạng Xã Hội Việt Nam" (Metabase):**

* **Top Hashtag / Âm thanh (Trending Audio) tăng trưởng nhanh nhất trong ngày** trên TikTok VN.
* **Biểu đồ phân bổ cảm xúc theo thời gian thực:** Theo dõi phản ứng của cộng đồng mạng trước một sự kiện/chiến dịch cụ thể (ví dụ: tỷ lệ khen/chê thay đổi theo từng khung giờ).
* **Bảng cảnh báo Drama / Tiêu cực nổi bật:** Liệt kê các bài đăng có tỷ lệ bình luận tiêu cực cao nhất để đội ngũ Marketing/Vận hành xử lý.
