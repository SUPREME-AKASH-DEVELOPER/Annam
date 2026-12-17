"""Engine and session factory.

SQLite is the zero setup default. Any PostgreSQL URL switches the project to
a pooled connection without further changes.
"""
from __future__ import annotations

import os
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.pool import NullPool
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _build_engine() -> Engine:
    if settings.is_sqlite:
        return create_engine(
            settings.database_url,
            echo=settings.sql_echo,
            future=True,
            connect_args={"check_same_thread": False},
        )
    if os.getenv("VERCEL"):
        # A serverless invocation is its own short lived process, so a pool
        # held in it is never reused and only takes a connection slot the
        # next invocation needs. Postgres on a free tier runs out of those
        # long before it runs out of anything else, so hand each request a
        # fresh connection and close it. Point DATABASE_URL at the pooled
        # endpoint (Neon offers one) to keep the handshake cheap.
        return create_engine(
            settings.database_url,
            echo=settings.sql_echo,
            future=True,
            poolclass=NullPool,
            pool_pre_ping=True,
        )
    return create_engine(
        settings.database_url,
        echo=settings.sql_echo,
        future=True,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        pool_recycle=1800,
    )


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, connection_record):  # pragma: no cover
    """Foreign keys are off by default in SQLite, which would let the tenant
    scoping constraints pass silently."""
    if settings.is_sqlite:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
