from typing import Optional, List
from pydantic import ConfigDict
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", extra="allow")

    # Application Server
    ENVIRONMENT: str = "development"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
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
    OLLAMA_TIMEOUT_SECONDS: float = 45.0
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
