from typing import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from src.config.dependencies import get_settings

settings = get_settings()


SQLITE_DATABASE_URL = f"sqlite+aiosqlite:///{settings.PATH_TO_DB}"
async_sqlite_engine = create_async_engine(SQLITE_DATABASE_URL, echo=False)
AsyncSQLiteSessionLocal = sessionmaker(  # type: ignore
    bind=async_sqlite_engine, class_=AsyncSession, expire_on_commit=False
)

sync_database_url = SQLITE_DATABASE_URL.replace("sqlite+aiosqlite", "sqlite")
sync_sqlite_engine = create_engine(sync_database_url, echo=False)
SyncSQLiteSessionLocal = sessionmaker(
    bind=sync_sqlite_engine,
    autocommit=False,
    autoflush=False,
)


async def get_sqlite_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Provide an asynchronous database session.

    This function returns an async generator yielding a new database session.
    It ensures that the session is properly closed after use.

    :return: An asynchronous generator yielding an AsyncSession instance.
    """
    async with AsyncSQLiteSessionLocal() as session:
        yield session
