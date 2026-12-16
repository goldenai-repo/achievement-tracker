from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    firebase_uid: Mapped[str] = mapped_column(String(128), primary_key=True)
    email: Mapped[Optional[str]] = mapped_column(String(320), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CatalogEntity(Base):
    __tablename__ = "catalog_entities"
    __table_args__ = (
        UniqueConstraint("kind", "code", name="uq_catalog_kind_code"),
        UniqueConstraint("source", "source_id", name="uq_catalog_source_id"),
    )

    id: Mapped[str] = mapped_column(String(160), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    name_ascii: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    parent_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source_version: Mapped[str] = mapped_column(String(64), nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    # Search helpers added for the multi-category catalog. Older rows may have
    # NULL values; the API falls back to name/name_ascii/code matching.
    search_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rank_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=0.0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserCheckin(Base):
    __tablename__ = "user_checkins"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    visited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class UserUnlock(Base):
    __tablename__ = "user_unlocks"

    user_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(160), primary_key=True)
    first_checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    visit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _create_engine():
    settings = get_settings()
    connect_args = {}

    if settings.instance_unix_socket:
        missing = [
            name
            for name, value in (
                ("DB_USER", settings.db_user),
                ("DB_PASSWORD", settings.db_password),
                ("DB_NAME", settings.db_name),
            )
            if not value
        ]
        if missing:
            raise RuntimeError(
                "Cloud SQL configuration is incomplete; missing " + ", ".join(missing)
            )

        # psycopg accepts the Cloud Run socket directory as host and appends
        # the PostgreSQL socket filename itself. URL.create safely handles
        # special characters in passwords.
        database_url = URL.create(
            drivername="postgresql+psycopg",
            username=settings.db_user,
            password=settings.db_password,
            database=settings.db_name,
        )
        connect_args["host"] = settings.instance_unix_socket.rstrip("/")
    else:
        database_url = settings.database_url
        if database_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False

    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


engine = _create_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


# Columns added after the first production deployment. create_all() does not
# alter existing tables, so add them in place; every change here is additive.
_ADDITIVE_COLUMNS = {
    "catalog_entities": {
        "search_text": "TEXT",
        "rank_score": "FLOAT",
    },
}


def _add_missing_columns(bind) -> None:
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())
    for table, columns in _ADDITIVE_COLUMNS.items():
        if table not in existing_tables:
            continue
        present = {column["name"] for column in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name not in present:
                with bind.begin() as connection:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def init_db(bind=None) -> None:
    bind = bind or engine
    Base.metadata.create_all(bind=bind)
    _add_missing_columns(bind)
    with bind.begin() as connection:
        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_catalog_kind_parent "
                "ON catalog_entities (kind, parent_id)"
            )
        )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def upsert_user(
    db: Session,
    *,
    firebase_uid: str,
    email: Optional[str],
    display_name: Optional[str],
) -> User:
    now = datetime.now(timezone.utc)
    user = db.get(User, firebase_uid)
    if user is None:
        user = User(
            firebase_uid=firebase_uid,
            email=email,
            display_name=display_name,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
    else:
        # A Firebase token may not contain a display name, and it must not
        # overwrite a username that the user explicitly saved in Profile.
        if email is not None:
            user.email = email
        if not user.display_name and display_name:
            user.display_name = display_name
        user.updated_at = now
    db.commit()
    db.refresh(user)
    return user
