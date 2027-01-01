from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, MetaData, String, Table, Text, create_engine, false, func, text, true
from sqlalchemy.engine import Engine

from app.config import get_settings


metadata = MetaData()

users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("nickname", String(80), nullable=False),
    Column("normalized_nickname", String(80), nullable=False, unique=True, index=True),
    Column("password_hash", String(255), nullable=True),
    Column("is_admin", Boolean, nullable=False, server_default=false()),
    Column("role", String(24), nullable=False, server_default="fighter"),
    Column("is_active", Boolean, nullable=False, server_default=true()),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()),
)

whats_new_reads = Table(
    "whats_new_reads",
    metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("seen_at", DateTime(timezone=True), nullable=False),
)

dev_blog_posts = Table(
    "dev_blog_posts",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("title", String(140), nullable=False),
    Column("content", Text, nullable=False),
    Column("published_at", DateTime(timezone=True), nullable=False),
    sqlite_autoincrement=True,
)

soldiers_cache = Table(
    "soldiers_cache",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("sheet_row_id", String(20), nullable=False),
    Column("nickname", String(120), nullable=False),
    Column("normalized_nickname", String(120), nullable=False, unique=True, index=True),
    Column("rank", String(80), nullable=False, server_default=""),
    Column("number", String(80), nullable=False, server_default=""),
    Column("combat_deployments", String(80), nullable=False, server_default=""),
    Column("service_time", String(80), nullable=False, server_default=""),
    Column("unit", String(120), nullable=False, server_default=""),
    Column("position", String(120), nullable=False, server_default=""),
    Column("status", String(120), nullable=False, server_default=""),
    Column("raw", JSON, nullable=False),
    Column("synced_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

competencies_sheet_cache = Table(
    "competencies_sheet_cache",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("rows", JSON, nullable=False),
    Column("synced_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

online_sheet_cache = Table(
    "online_sheet_cache",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("rows", JSON, nullable=False),
    Column("synced_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

medals_sheet_cache = Table(
    "medals_sheet_cache",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("rows", JSON, nullable=False),
    Column("synced_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

refresh_sessions = Table(
    "refresh_sessions",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("token_hash", String(64), nullable=False, unique=True, index=True),
    Column("nickname", String(120), nullable=False, index=True),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

rate_limits = Table(
    "rate_limits",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("key_hash", String(64), nullable=False, unique=True, index=True),
    Column("hits", JSON, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()),
)

audit_events = Table(
    "audit_events",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("actor", String(120), nullable=False, index=True),
    Column("action", String(120), nullable=False, index=True),
    Column("target", String(255), nullable=False, server_default=""),
    Column("details", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

verification_codes = Table(
    "verification_codes",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("normalized_nickname", String(120), nullable=False, index=True),
    Column("discord_id", String(32), nullable=False, index=True),
    Column("code_hash", String(64), nullable=False),
    Column("code_plain", String(6), nullable=True),
    Column("send_count", Integer, nullable=False, server_default="1"),
    Column("attempt_count", Integer, nullable=False, server_default="0"),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("last_sent_at", DateTime(timezone=True), nullable=False),
    Column("locked_until", DateTime(timezone=True), nullable=True),
    Column("used_at", DateTime(timezone=True), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


def _connect_args(database_url: str) -> dict[str, object]:
    if database_url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


def create_db_engine() -> Engine:
    database_url = get_settings().database_url
    # SQLAlchemy 2.0 defaults to psycopg2, but the image ships psycopg 3.
    scheme, separator, rest = database_url.partition("://")
    if separator and scheme in {"postgres", "postgresql", "postgresql+psycopg2"}:
        database_url = f"postgresql+psycopg://{rest}"
    if database_url.startswith("postgresql"):
        return create_engine(database_url, pool_size=2, max_overflow=3, pool_pre_ping=True)
    return create_engine(database_url, connect_args=_connect_args(database_url))


engine = create_db_engine()


def init_db() -> None:
    metadata.create_all(engine)
    with engine.begin() as connection:
        if engine.dialect.name == "sqlite":
            verification_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(verification_codes)"))}
            if verification_columns and "locked_until" not in verification_columns:
                connection.execute(text("ALTER TABLE verification_codes ADD COLUMN locked_until DATETIME"))
            if verification_columns and "code_plain" not in verification_columns:
                connection.execute(text("ALTER TABLE verification_codes ADD COLUMN code_plain VARCHAR(6)"))


@contextmanager
def db_session() -> Generator:
    with engine.begin() as connection:
        yield connection
