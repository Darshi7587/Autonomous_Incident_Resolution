import os
from sqlalchemy import create_engine, inspect, text, event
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
connect_args = {"check_same_thread": False, "timeout": 15} if db_url.startswith("sqlite") else {}

engine = create_engine(
    db_url,
    connect_args=connect_args,
    pool_pre_ping=True
)

if db_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=15000;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _migrate_existing_tables():
    """Safely add newly introduced columns on existing databases without data loss."""
    inspector = inspect(engine)
    if "infrastructure_nodes" in inspector.get_table_names():
        existing_cols = {col["name"] for col in inspector.get_columns("infrastructure_nodes")}
        migrations = {
            "os_platform": "VARCHAR(128)",
            "agent_version": "VARCHAR(32)",
            "is_remote": "BOOLEAN DEFAULT 0" if db_url.startswith("sqlite") else "BOOLEAN DEFAULT FALSE",
            "node_token_hash": "VARCHAR(128)",
            "last_heartbeat": "DATETIME" if db_url.startswith("sqlite") else "TIMESTAMP",
            "host_group": "VARCHAR(64) DEFAULT 'default'",
            "labels_json": "JSON"
        }
        with engine.begin() as conn:
            for col_name, col_def in migrations.items():
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE infrastructure_nodes ADD COLUMN {col_name} {col_def}"))

    if "rca_reports" in inspector.get_table_names():
        rca_cols = {col["name"] for col in inspector.get_columns("rca_reports")}
        with engine.begin() as conn:
            if "structured_rca_json" not in rca_cols:
                conn.execute(text("ALTER TABLE rca_reports ADD COLUMN structured_rca_json JSON"))
            if "alternative_hypotheses_json" not in rca_cols:
                conn.execute(text("ALTER TABLE rca_reports ADD COLUMN alternative_hypotheses_json JSON"))


def init_db():
    """Create all tables and apply safe column migrations."""
    Base.metadata.create_all(bind=engine)
    _migrate_existing_tables()


def get_db():
    """Dependency for obtaining database sessions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
