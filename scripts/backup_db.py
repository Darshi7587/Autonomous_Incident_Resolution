import os
import sys
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from backend.core.config import settings
from backend.database.session import db_url


def backup_database(backup_dir: str = "./data/backups", retain_count: int = 7) -> dict:
    """Create a consistent backup of the relational DB (SQLite or PostgreSQL) and ChromaDB."""
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    artifacts = []

    if db_url.startswith("sqlite:///"):
        src_path = db_url.replace("sqlite:///", "")
        if os.path.exists(src_path):
            dst_path = os.path.join(backup_dir, f"nexus_ai_{ts}.db")
            src_conn = sqlite3.connect(src_path)
            dst_conn = sqlite3.connect(dst_path)
            with dst_conn:
                src_conn.backup(dst_conn)
            src_conn.close()
            dst_conn.close()
            artifacts.append(dst_path)
    elif db_url.startswith("postgresql"):
        pg_dump = shutil.which("pg_dump")
        if pg_dump:
            dst_path = os.path.join(backup_dir, f"nexus_ai_{ts}.sql")
            clean_url = db_url.replace("postgresql+psycopg2://", "postgresql://")
            proc = subprocess.run([pg_dump, clean_url, "-f", dst_path], capture_output=True, text=True)
            if proc.returncode == 0:
                artifacts.append(dst_path)

    chroma_dir = settings.CHROMA_PERSIST_DIRECTORY
    if os.path.exists(chroma_dir):
        archive_base = os.path.join(backup_dir, f"chroma_db_{ts}")
        zip_path = shutil.make_archive(archive_base, "zip", chroma_dir)
        artifacts.append(zip_path)

    # Retention cleanup
    for prefix in ("nexus_ai_", "chroma_db_"):
        matching = sorted(
            [os.path.join(backup_dir, f) for f in os.listdir(backup_dir) if f.startswith(prefix)],
            key=os.path.getmtime,
            reverse=True
        )
        for stale in matching[retain_count:]:
            try:
                os.remove(stale)
            except Exception:
                pass

    return {"timestamp": ts, "artifacts": artifacts}


if __name__ == "__main__":
    res = backup_database()
    print(f"Backup completed: {res}")
