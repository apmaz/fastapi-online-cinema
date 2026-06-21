from fastapi import FastAPI

from src.routes import (
    accounts_router,
    movies_router,
    carts_router,
    orders_router,
    payments_router,
    profiles_router,
)
from src.config.dependencies import get_settings

settings = get_settings()

app = FastAPI(
    title="FastAPI online cinema",
    description="This is a project for managing movies in an online cinema",
)

app.include_router(
    accounts_router,
    prefix=f"{settings.API_VERSION_PREFIX}/accounts",
    tags=["accounts"],
)

app.include_router(
    profiles_router,
    prefix=f"{settings.API_VERSION_PREFIX}/profiles",
    tags=["profiles"],
)

app.include_router(
    movies_router,
    prefix=f"{settings.API_VERSION_PREFIX}",
    tags=["movies"],
)

app.include_router(
    carts_router,
    prefix=f"{settings.API_VERSION_PREFIX}/carts",
    tags=["carts"],
)

app.include_router(
    orders_router,
    prefix=f"{settings.API_VERSION_PREFIX}/orders",
    tags=["orders"],
)

app.include_router(
    payments_router,
    prefix=f"{settings.API_VERSION_PREFIX}/payments",
    tags=["payments"],
)
