from collections.abc import Generator
import psycopg
from psycopg_pool import ConnectionPool

from app.core.config import settings

pool = ConnectionPool(
    conninfo=settings.database_url,
    min_size=1,
    max_size=10,
    open=False,
)


def open_pool() -> None:
    pool.open()


def close_pool() -> None:
    pool.close()


def get_db() -> Generator[psycopg.Connection, None, None]:
    with pool.connection() as conn:
        yield conn
