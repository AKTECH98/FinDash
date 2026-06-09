"""
main.py — FastAPI application entry point.

Run with:
  PYTHONPATH=. .venv/bin/uvicorn backend.api.main:app --reload --port 8000
"""

import os

from backend.paths import _ensure_env_loaded

_ensure_env_loaded()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routers import (
    overview,
    aum,
    portfolio,
    transactions,
    clients,
    schemes,
    arns,
    etl_router,
)

app = FastAPI(
    title="Financial Dashboard API",
    description="Broker dashboard API — CAMS + KFintech unified data warehouse",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

_DEFAULT_CORS = "http://localhost:3000,http://127.0.0.1:3000"
_cors_origins = [
    o.strip()
    for o in os.environ.get("CORS_ORIGINS", _DEFAULT_CORS).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(overview.router)
app.include_router(aum.router)
app.include_router(portfolio.router)
app.include_router(transactions.router)
app.include_router(clients.router)
app.include_router(schemes.router)
app.include_router(arns.router)
app.include_router(etl_router.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Financial Dashboard API"}
