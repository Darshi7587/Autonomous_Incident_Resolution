import os
import socket
from urllib.parse import urlparse, urlunparse
from typing import Optional, List
from pydantic import ConfigDict
from pydantic_settings import BaseSettings


def is_running_in_docker() -> bool:
    """Detect whether the current process is executing inside a container."""
    return os.path.exists("/.dockerenv") or os.environ.get("RUNNING_IN_DOCKER", "").lower() in ("1", "true", "yes")


def _can_resolve_host(hostname: str) -> bool:
    try:
        socket.getaddrinfo(hostname, None)
        return True
    except OSError:
        return False


def resolve_integration_url(configured_url: Optional[str], container_dns_host: str, fallback_local_port: int) -> str:
    """
    Resolve integration endpoints across Windows/Linux host execution and Docker Compose networks.
    - Converts Docker internal DNS names (e.g. nexus-prometheus) to 127.0.0.1 when running natively
      on the host and container DNS cannot be resolved.
    - Converts localhost to 127.0.0.1 to prevent Windows IPv6 connection stalls.
    - Converts 127.0.0.1/localhost inside Docker to container DNS when reachable.
    """
    if not configured_url or configured_url.strip().lower() in ("", "not configured", "none"):
        return configured_url or ""

    raw = configured_url.strip().rstrip("/")
    parsed = urlparse(raw)
    host = parsed.hostname
    if not host:
        return raw

    port = parsed.port or fallback_local_port
    in_docker = is_running_in_docker()

    if in_docker and host in ("localhost", "127.0.0.1") and _can_resolve_host(container_dns_host):
        target_host = container_dns_host
    elif not in_docker and host in (container_dns_host, "prometheus", "loki", "blackbox-exporter", "cadvisor", "node-exporter"):
        target_host = "127.0.0.1" if not _can_resolve_host(host) else host
    elif host == "localhost":
        target_host = "127.0.0.1"
    else:
        target_host = host

    netloc = f"{target_host}:{port}" if parsed.port or target_host != host else parsed.netloc
    return urlunparse((parsed.scheme or "http", netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)).rstrip("/")


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", extra="allow")

    # Application Server (default 8888 to avoid port 8000 conflicts with host services)
    ENVIRONMENT: str = "development"
    HOST: str = "0.0.0.0"
    PORT: int = 8888
    SECRET_KEY: str = "nexus-ai-enterprise-secret-key-change-in-production"
    DEBUG: bool = True

    # Database (SQLite default, PostgreSQL fully supported via postgresql+psycopg2:// or postgresql://)
    DATABASE_URL: str = "sqlite:///./data/nexus_ai.db"

    # ChromaDB Vector Store
    CHROMA_PERSIST_DIRECTORY: str = "./data/chroma_db"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # Observability Integrations
    PROMETHEUS_URL: str = "http://localhost:9090"
    PROMETHEUS_TIMEOUT_SECONDS: int = 5
    LOKI_URL: str = "http://localhost:3100"
    LOKI_TIMEOUT_SECONDS: int = 5
    DOCKER_HOST: Optional[str] = None
    OTEL_COLLECTOR_URL: str = "http://localhost:4318"
    BLACKBOX_EXPORTER_URL: str = "http://localhost:9115"
    KUBERNETES_API_URL: Optional[str] = None
    NEO4J_URI: Optional[str] = None
    SSH_KEY_PATH: Optional[str] = None
    ANSIBLE_PLAYBOOK_DIR: Optional[str] = None

    # LLM Settings (Ollama local first - 100% free FOSS)
    LLM_PROVIDER: str = "ollama"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_TIMEOUT_SECONDS: float = 12.0
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None

    # Security & Node Agent Policies
    STRICT_AUTH: bool = False  # Set True in production to reject unauthenticated requests without JWT
    NODE_HEARTBEAT_TIMEOUT_SECONDS: int = 30
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 300

    # Statistical & ML Anomaly Detection
    MONITOR_INTERVAL_SECONDS: int = 5
    ANOMALY_SENSITIVITY: float = 2.5
    DYNAMIC_BASELINE_WINDOW: int = 60
    ISOLATION_FOREST_CONTAMINATION: float = 0.05

    # Remediation & Security Policy
    AUTO_APPROVE_LOW_RISK: bool = True
    REQUIRE_HUMAN_APPROVAL_HIGH_RISK: bool = True
    REMEDIATION_TIMEOUT_SECONDS: int = 60
    DEFAULT_ADMIN_USER: str = "admin"
    DEFAULT_ADMIN_PASSWORD: str = "nexus_admin_2026"
    DEFAULT_OPERATOR_USER: str = "operator"
    DEFAULT_OPERATOR_PASSWORD: str = "operator_pass_2026"


settings = Settings()
