# System Architecture: Vietnam Social Listening & Sentiment Lakehouse

## 1. End-to-End Architecture

```mermaid
flowchart LR
    subgraph Ingestion ["1. Hybrid Ingestion (social-collector)"]
        LS["Live Scraper (live_ prefix)"] -->|"JSON events"| RP["Redpanda (Kafka)"]
        RS["Replay Simulator (sim_ prefix)"] -->|"2-3 msg/s"| RP
        DS["Demo Script (60 neg comments)"] -->|"Inject"| RP
        RP -->|"Micro-batch (200 msg / 3m)"| K2M["kafka_to_minio.py"]
        K2M -->|"Snappy .parquet"| M_RAW["MinIO: s3://raw-vn-social/"]
    end

    subgraph Orchestration ["2. Apache Airflow 3 (Astro CLI)"]
        T1["Task 1: scan_and_register_batches\n(ShortCircuit + Manifest)"]
        T2["Task 2: preprocess_vn_text\n(Dynamic Task Mapping)"]
        T3["Task 3: analyze_sentiment_async\n(Deferrable + AsyncTrigger)"]
        T4["Task 4: merge_to_iceberg_silver\n(Trino MERGE INTO)"]
        T5["Task 5: build_gold_and_check_crisis\n(Gold Agg + Telegram)"]
        T1 --> T2 --> T3 --> T4 --> T5
    end

    subgraph Storage ["3. Lakehouse & BI"]
        M_RAW --> T1
        T3 <-->|"Async HTTP (50/batch)"| AI["Gemini API / Mock"]
        T4 -->|"Iceberg REST"| TRINO["Trino + Iceberg\n(Ops / Bronze / Silver / Gold)"]
        T5 -->|"Crisis Alert"| TG["Telegram Bot"]
        TRINO --> MB["Metabase Dashboard"]
    end
```

## 2. Airflow 3 Deferrable Execution Flow

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant W as Worker
    participant T as Triggerer
    participant M as MinIO / Iceberg
    participant G as Gemini API

    S->>W: Task 1: scan_and_register_batches
    W->>M: Check iceberg.ops.ingestion_manifest
    alt No new .parquet files
        W-->>S: ShortCircuit (Skip downstream)
    else New files found
        W->>M: Register files as PROCESSING
        W-->>S: Return list of file_keys
        S->>W: Task 2: preprocess_vn_text.expand(file_key)
        W->>M: Read Parquet, normalize VN text, flag spam/empty
        W-->>S: Return cleaned batches
        S->>W: Task 3: analyze_sentiment_async
        W->>T: Defer to AsyncSentimentTrigger (Worker freed)
        T->>G: Async HTTP batches (retries=1 on error)
        G-->>T: Sentiment + Aspect JSON
        T-->>S: Resume Task 3 (SUCCESS)
        S->>W: Task 4: merge_to_iceberg_silver (Trino MERGE INTO)
        S->>W: Task 5: build_gold_and_check_crisis -> Telegram Alert
    end
```

## 3. Lakehouse Data Model (UTC+7)

```mermaid
erDiagram
    INGESTION_MANIFEST {
        string file_key
        string status
        bigint record_count
        timestamp processed_at
    }
    RAW_SOCIAL_EVENTS {
        string event_id
        string platform
        string hashtag_group
        string raw_text
        timestamp event_timestamp
        timestamp ingested_at
    }
    ENRICHED_COMMENTS {
        string comment_id
        string platform
        string hashtag_group
        string raw_text
        string cleaned_text
        boolean is_spam
        string sentiment_label
        double sentiment_score
        string aspect_category
        bigint like_count
        timestamp event_timestamp
    }
    HOURLY_TREND_PULSE {
        timestamp window_hour
        string platform
        string hashtag_group
        bigint total_comments
        double negative_ratio
        double viral_velocity
        boolean alert_triggered
    }
    INGESTION_MANIFEST ||--o{ ENRICHED_COMMENTS : "tracks"
    RAW_SOCIAL_EVENTS ||--o{ ENRICHED_COMMENTS : "normalizes_to"
    ENRICHED_COMMENTS ||--o{ HOURLY_TREND_PULSE : "aggregates_to"
```
