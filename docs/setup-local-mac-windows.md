# Hướng dẫn cài đặt & chạy Local (macOS & Windows)

## 1. Yêu cầu môi trường
- **Python 3.12+**
- **Docker Desktop** (đang chạy)
- **Git**

---

## 2. Tạo Virtual Environment & cài đặt thư viện

### Trên macOS / Linux
```bash
git clone <repo-url>
cd streaming-socials
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Trên Windows (PowerShell)
```powershell
git clone <repo-url>
cd streaming-socials
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### Trên Windows (Git Bash)
```bash
git clone <repo-url>
cd streaming-socials
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
```

---

## 3. Cấu hình `.env`

### macOS / Git Bash
```bash
cp .env.example .env
```

### Windows (PowerShell)
```powershell
Copy-Item .env.example .env
```

Mở `.env` và điền `APIFY_API_TOKEN` (nếu chạy `--live`) và `DATABASE_URL` (nếu nối Supabase Postgres).

---

## 4. Khởi động Docker (Trino + Iceberg REST + Airflow)

Chạy giống nhau trên cả **macOS** và **Windows**:
```bash
docker compose up -d iceberg-rest trino airflow
```

Khởi tạo bảng Silver & Gold trên Trino (chạy 1 lần khi mới dựng):
- **macOS / Git Bash:**
  ```bash
  cat sql/iceberg/silver/V001__init_silver_tables.sql | docker exec -i sti-trino trino --catalog iceberg
  cat sql/iceberg/silver/V002__init_quarantine_table.sql | docker exec -i sti-trino trino --catalog iceberg
  cat sql/iceberg/gold/V001__init_taxonomy_tables.sql | docker exec -i sti-trino trino --catalog iceberg
  cat sql/iceberg/gold/V002__init_trend_snapshots.sql | docker exec -i sti-trino trino --catalog iceberg
  cat sql/iceberg/gold/V003__init_intelligence_tables.sql | docker exec -i sti-trino trino --catalog iceberg
  ```
- **Windows (PowerShell):** Thay `cat` bằng `Get-Content` (ví dụ: `Get-Content sql\iceberg\silver\V001__init_silver_tables.sql | docker exec -i sti-trino trino --catalog iceberg`).

---

## 5. Chạy Pipeline & FastAPI Swagger UI

```bash
# 1. Kéo dữ liệu thật (Global + VN) và ghi vào Trino
python -m scripts.verify-local-pipeline --live --market both --write-trino

# 2. Bật FastAPI + Swagger UI (http://localhost:8000/docs)
python -m uvicorn src.sti.api.main:app --reload --port 8000
```

- **Swagger UI:** `http://localhost:8000/docs`
- **Airflow UI:** `http://localhost:8081`
- **Trino Web UI:** `http://localhost:8082`
