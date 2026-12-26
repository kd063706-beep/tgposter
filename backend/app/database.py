from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_dir(url: str) -> None:
    if url.startswith("sqlite") and ":///" in url:
        db_path = url.split(":///", 1)[1]
        if db_path and db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)


def _prepare_engine_args(raw_url: str) -> tuple[str, dict]:
    url = raw_url.strip()
    connect_args: dict = {}

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+asyncpg" not in url:
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    if url.startswith("postgresql+asyncpg://"):
        parts = urlsplit(url)
        query_items = parse_qsl(parts.query, keep_blank_values=True)
        filtered: list[tuple[str, str]] = []
        for k, v in query_items:
            if k == "sslmode":
                if v in ("require", "verify-ca", "verify-full"):
                    connect_args["ssl"] = "require"
            elif k == "channel_binding":
                continue
            else:
                filtered.append((k, v))
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(filtered), parts.fragment))

    return url, connect_args


_db_url, _connect_args = _prepare_engine_args(settings.database_url)
_ensure_sqlite_dir(_db_url)

engine = create_async_engine(
    _db_url,
    echo=False,
    future=True,
    connect_args=_connect_args,
    pool_pre_ping=True,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def init_db() -> None:
    # Ensure all models are imported before creating tables
    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Safe lightweight migration: add file_data column to existing post_media table
        dialect = conn.dialect.name
        try:
            if dialect == "postgresql":
                await conn.execute(text("ALTER TABLE post_media ADD COLUMN IF NOT EXISTS file_data BYTEA"))
            else:
                cols = (await conn.execute(text("PRAGMA table_info(post_media)"))).fetchall()
                col_names = {row[1] for row in cols}
                if "file_data" not in col_names:
                    await conn.execute(text("ALTER TABLE post_media ADD COLUMN file_data BLOB"))
        except Exception:
            pass


async def get_db():
    async with async_session_factory() as session:
        yield session
