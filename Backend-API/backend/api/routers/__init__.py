"""API routers package."""
from backend.api.routers import (
    overview,
    aum,
    portfolio,
    transactions,
    clients,
    schemes,
    etl_router,
)

__all__ = [
    "overview", "aum", "portfolio", "transactions",
    "clients", "schemes", "etl_router",
]
