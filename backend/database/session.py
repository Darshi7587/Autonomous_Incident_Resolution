import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.core.config import settings
from backend.database.models import Base

os.makedirs("./data", exist_ok=True)


def _resolve_sync_db_url(raw_url: str) -> str:
    """Normalize configured DATABASE_URL for synchronous SQLAlchemy engine."""
    if raw_url.startswith("sqlite+aiosqlite:///"):
        raw_url = raw_url.replace("sqlite+aiosqlite:///", "sqlite:///")
    elif raw_url.startswith("postgresql+asyncpg://"):
        raw_url = raw_url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")

    if raw_url.startswith("sqlite:///./"):
        rel_path = raw_url.replace("sqlite:///./", "")
        abs_path = os.path.abspath(rel_path).replace("\\", "/")
        return f"sqlite:///{abs_path}"
    return raw_url


db_url = _resolve_sync_db_url(settings.DATABASE_URL)

connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """Create all tables in the configured database (SQLite or PostgreSQL)."""
    Base.metadata.create_all(bind=engine)


def get_db():
    """Dependency for obtaining database sessions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
