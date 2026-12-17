# Local Testing & Verification Runbook

## 1. Khởi động hạ tầng local (Trino + Iceberg REST)

```bash
docker compose up -d iceberg-rest trino
```

*(Chỉ cần chạy 1 lần khi tạo mới hoặc reset volume để khởi tạo các bảng Silver & Gold):*

```bash
cat sql/iceberg/silver/V001__init_silver_tables.sql | docker exec -i sti-trino trino --catalog iceberg
cat sql/iceberg/silver/V002__init_quarantine_table.sql | docker exec -i sti-trino trino --catalog iceberg
cat sql/iceberg/gold/V001__init_taxonomy_tables.sql | docker exec -i sti-trino trino --catalog iceberg
cat sql/iceberg/gold/V002__init_trend_snapshots.sql | docker exec -i sti-trino trino --catalog iceberg
cat sql/iceberg/gold/V003__init_intelligence_tables.sql | docker exec -i sti-trino trino --catalog iceberg
```

## 2. Kéo dữ liệu thật từ Apify & ghi vào Trino

```bash
# Chạy cả Global (yugenox) và Việt Nam (apify search) với dữ liệu thật + MERGE INTO Trino
python -m scripts.verify-local-pipeline --live --market both --write-trino
```

Các tùy chọn khác:
- Chỉ chạy Global: `--market global`
- Chỉ chạy Việt Nam: `--market vn`
- Chạy offline bằng fixture mẫu (không gọi Apify): bỏ cờ `--live`

## 3. Kiểm tra API qua Swagger UI

```bash
python -m uvicorn src.sti.api.main:app --reload --port 8000
```

Mở trình duyệt: `http://localhost:8000/docs`

## 4. Xóa dữ liệu test trong Trino

```bash
# Xóa toàn bộ dữ liệu test ở Silver & Gold
python -m scripts.clear-trino-test-data --all
```

## 5. Chạy Unit Tests

```bash
python -m unittest discover -s tests -v
```
