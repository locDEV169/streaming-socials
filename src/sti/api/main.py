"""Phase 4 (STI-401..404): FastAPI application entrypoint with Swagger UI (/docs)."""

from __future__ import annotations

from fastapi import FastAPI

from src.sti.api.routers import health, intelligence, trends

app = FastAPI(
    title="Social Trend Intelligence API",
    version="1.0.0",
    description="Data-serving API for Silver/Gold Iceberg tables via Trino.",
)

app.include_router(health.router)
app.include_router(trends.router)
app.include_router(intelligence.router)
