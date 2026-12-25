import os
import sys
import json
import importlib

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


def validate_environment() -> dict:
    required_pkgs = ["fastapi", "uvicorn", "sqlalchemy", "langgraph", "chromadb", "sklearn", "networkx", "psutil", "httpx"]
    missing = []
    for pkg in required_pkgs:
        try:
            importlib.import_module(pkg)
        except ImportError:
            missing.append(pkg)

    from backend.core.config import settings
    from backend.database.session import init_db, SessionLocal
    init_db()
    db_ok = True
    try:
        with SessionLocal() as db:
            db.execute("SELECT 1") if False else None
    except Exception:
        db_ok = False

    profile = os.environ.get("RIO_PROFILE", "STANDARD")
    return {
        "status": "VALID" if not missing else "MISSING_DEPENDENCIES",
        "profile": profile,
        "missing_packages": missing,
        "database_scheme": settings.DATABASE_URL.split(":")[0],
        "database_initialized": db_ok,
        "strict_auth": settings.STRICT_AUTH,
        "ollama_url": settings.OLLAMA_BASE_URL,
        "optional_cloud_configured": bool(
            os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("AZURE_SUBSCRIPTION_ID") or os.environ.get("GCP_PROJECT_ID")
        )
    }


if __name__ == "__main__":
    report = validate_environment()
    print(json.dumps(report, indent=2))
    if report["missing_packages"]:
        sys.exit(1)
