import os
import hashlib
import numpy as np
import logging
from typing import Dict, Any, List, Optional
import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from backend.core.config import settings

logger = logging.getLogger("nexus.knowledge.chroma")


class RobustEmbeddingFunction(EmbeddingFunction):
    """
    Embedding function for ChromaDB it_runbooks collection.
    Uses local SentenceTransformer ('all-MiniLM-L6-v2') if cached offline on disk,
    and seamlessly uses deterministic 384-d n-gram token hashing when model weights are absent.
    """
    def __init__(self, dim: int = 384, model_name: str = "all-MiniLM-L6-v2"):
        self.dim = dim
        self.model_name = model_name
        self._st_model = None
        hf_cache = os.path.expanduser(f"~/.cache/huggingface/hub/models--sentence-transformers--{model_name}")
        if os.path.isdir(hf_cache):
            try:
                from sentence_transformers import SentenceTransformer
                self._st_model = SentenceTransformer(model_name, local_files_only=True)
                logger.info(f"Loaded local cached SentenceTransformer model: {model_name}")
            except Exception:
                self._st_model = None

    def name(self) -> str:
        return "robust_offline"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.dim}

    def __call__(self, input: Documents) -> Embeddings:
        if self._st_model is not None:
            try:
                vecs = self._st_model.encode(list(input), normalize_embeddings=True)
                return vecs.tolist()
            except Exception as e:
                logger.warning(f"SentenceTransformer encoding failed, using token hashing: {e}")

        embeddings = []
        for doc in input:
            vec = np.zeros(self.dim, dtype=np.float32)
            text = doc.lower()
            tokens = text.split()
            # Unigrams + bigrams for stronger semantic matching
            features = tokens + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
            for token in features:
                h = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16)
                idx = h % self.dim
                sign = 1.0 if ((h >> 8) & 1) else -1.0
                vec[idx] += sign
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            embeddings.append(vec.tolist())
        return embeddings


DEFAULT_RUNBOOKS = [
    {
        "id": "runbook-cpu-saturation",
        "title": "CPU Resource Contention and Process Starvation",
        "category": "infrastructure",
        "service_type": "host",
        "risk_level": "LOW",
        "content": (
            "Symptoms: System CPU utilization consistently exceeds dynamic upper boundary (>2.5 sigma). "
            "High throttle rates or elevated load averages on worker processes or containers. "
            "Remediation Procedure: "
            "1. Inspect top CPU-consuming processes and active stress loops. "
            "2. Stop runaway compute tasks or trigger controlled container/service reload. "
            "3. Scale worker replicas if legitimate traffic surge persists. "
            "Rollback: Restore previous concurrency settings if CPU load remains unstable."
        ),
        "recommended_action": "stop_stress_task",
        "verification_criteria": "CPU utilization returns within dynamic baseline envelope (< upper bound) within 30 seconds."
    },
    {
        "id": "runbook-memory-leak-oom",
        "title": "Memory Leak and Out-Of-Memory (OOM) Mitigation",
        "category": "application",
        "service_type": "container",
        "risk_level": "MEDIUM",
        "content": (
            "Symptoms: Monotonic working-set memory growth without garbage collection release. "
            "Container OOM kills (exit code 137) or sustained memory pressure above dynamic baseline. "
            "Remediation Procedure: "
            "1. Clear transient in-memory buffers and trigger Python/runtime garbage collection via reload_service. "
            "2. Perform graceful container restart if container memory stays elevated. "
            "3. Flush expired disk/memory caches. "
            "Rollback: Revert to previous container image version if a recent deployment introduced a memory leak."
        ),
        "recommended_action": "reload_service",
        "verification_criteria": "Working set memory stabilizes within dynamic baseline envelope."
    },
    {
        "id": "runbook-db-connection-exhaustion",
        "title": "Database Connection Pool Saturation and Connection Leaks",
        "category": "database",
        "service_type": "database",
        "risk_level": "HIGH",
        "content": (
            "Symptoms: Applications log connection pool exhaustion or timeout errors. "
            "Active database connections saturate configured limits and query latency spikes. "
            "Remediation Procedure: "
            "1. Identify and terminate orphaned idle-in-transaction connections. "
            "2. Reload connection pooler or restart cache layer. "
            "3. Increase max_connections temporarily if memory headroom allows. "
            "Rollback: Restore prior pool sizing if connection storm impacts database CPU."
        ),
        "recommended_action": "reload_service",
        "verification_criteria": "Database query latency and connection utilization return to healthy baseline."
    },
    {
        "id": "runbook-api-latency-spike",
        "title": "HTTP 500 Spike and P95 Latency Degradation",
        "category": "application",
        "service_type": "service",
        "risk_level": "MEDIUM",
        "content": (
            "Symptoms: HTTP 5xx error rate spikes above baseline; P95 response latency degrades sharply. "
            "Thread pool exhaustion or upstream gateway timeouts (504). "
            "Remediation Procedure: "
            "1. Inspect service dependency graph and OpenTelemetry trace spans for slow downstream hops. "
            "2. Clear ephemeral disk/app caches and reload affected worker pool. "
            "3. Restart unhealthy container if latency persists. "
            "Rollback: Restore prior worker pool configuration and route traffic to standby instances."
        ),
        "recommended_action": "reload_service",
        "verification_criteria": "P95 latency returns within dynamic baseline and HTTP 5xx error rate drops to baseline."
    },
    {
        "id": "runbook-disk-saturation",
        "title": "Disk Volume Space Saturation and Cache Exhaustion",
        "category": "infrastructure",
        "service_type": "host",
        "risk_level": "LOW",
        "content": (
            "Symptoms: Root or data partition utilization climbs anomalously toward capacity limits. "
            "Remediation Procedure: "
            "1. Purge expired temporary cache artifacts in workspace cache directories. "
            "2. Rotate oversized diagnostic logs. "
            "Rollback: Restore archived logs if needed for forensic audit."
        ),
        "recommended_action": "clear_disk_cache",
        "verification_criteria": "Disk utilization decreases and free disk capacity improves."
    }
]

_shared_chroma_store = None


class ChromaKnowledgeStore:
    """
    RAG semantic knowledge store powered by ChromaDB.
    Maintains operational runbooks, historical RCA records, and incident troubleshooting documentation.
    """
    def __init__(self, persist_directory: Optional[str] = None):
        self.persist_dir = persist_directory or settings.CHROMA_PERSIST_DIRECTORY
        os.makedirs(self.persist_dir, exist_ok=True)
        self.client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        self.embedding_function = RobustEmbeddingFunction(model_name=settings.EMBEDDING_MODEL)
        self.collection_name = "it_runbooks"

        try:
            self.collection = self.client.get_or_create_collection(
                name=self.collection_name,
                embedding_function=self.embedding_function,
                metadata={"description": "IT Operations Runbooks and Incident RCA Knowledge"}
            )
        except Exception as e:
            logger.warning(f"Recreating ChromaDB collection due to embedding config update: {e}")
            try:
                self.client.delete_collection(self.collection_name)
            except Exception:
                pass
            self.collection = self.client.create_collection(
                name=self.collection_name,
                embedding_function=self.embedding_function,
                metadata={"description": "IT Operations Runbooks and Incident RCA Knowledge"}
            )
        self._seed_default_runbooks()

    def _seed_default_runbooks(self):
        """Seed baseline operational runbooks only when the collection is empty."""
        try:
            if self.collection.count() == 0:
                logger.info("Seeding ChromaDB it_runbooks collection with baseline IT runbooks...")
                ids = [r["id"] for r in DEFAULT_RUNBOOKS]
                documents = [f"{r['title']}\n{r['content']}" for r in DEFAULT_RUNBOOKS]
                metadatas = [
                    {
                        "title": r["title"],
                        "category": r["category"],
                        "service_type": r["service_type"],
                        "risk_level": r["risk_level"],
                        "recommended_action": r["recommended_action"],
                        "verification_criteria": r["verification_criteria"]
                    }
                    for r in DEFAULT_RUNBOOKS
                ]
                self.collection.add(ids=ids, documents=documents, metadatas=metadatas)
                logger.info(f"Seeded {len(ids)} runbooks into ChromaDB.")
        except Exception as e:
            logger.error(f"Error seeding ChromaDB: {e}")

    def list_all_documents(self) -> List[Dict[str, Any]]:
        """Retrieve all stored runbooks and indexed historical incidents directly from ChromaDB."""
        try:
            data = self.collection.get(include=["documents", "metadatas"])
            docs = []
            for doc_id, doc, meta in zip(data.get("ids", []), data.get("documents", []), data.get("metadatas", [])):
                meta = meta or {}
                docs.append({
                    "id": doc_id,
                    "title": meta.get("title", doc_id),
                    "category": meta.get("category", "general"),
                    "service_type": meta.get("service_type", "service"),
                    "risk_level": meta.get("risk_level", "MEDIUM"),
                    "recommended_action": meta.get("recommended_action", "reload_service"),
                    "verification_criteria": meta.get("verification_criteria", ""),
                    "content": doc
                })
            return docs
        except Exception as e:
            logger.error(f"Error listing ChromaDB documents: {e}")
            return []

    def add_runbook(
        self,
        runbook_id: str,
        title: str,
        category: str,
        service_type: str,
        risk_level: str,
        content: str,
        recommended_action: str,
        verification_criteria: str
    ) -> Dict[str, Any]:
        """Add or update a runbook document in ChromaDB."""
        doc = f"{title}\n{content}"
        meta = {
            "title": title,
            "category": category,
            "service_type": service_type,
            "risk_level": risk_level.upper(),
            "recommended_action": recommended_action,
            "verification_criteria": verification_criteria
        }
        self.collection.upsert(ids=[runbook_id], documents=[doc], metadatas=[meta])
        return {"id": runbook_id, **meta, "content": doc}

    def record_feedback(self, runbook_id: str, success: bool) -> Dict[str, Any]:
        """Track remediation outcome feedback per runbook for effectiveness ranking."""
        existing = self.collection.get(ids=[runbook_id], include=["documents", "metadatas"])
        if not existing or not existing.get("ids"):
            raise KeyError(f"Runbook '{runbook_id}' not found")
        doc = existing["documents"][0]
        meta = dict(existing["metadatas"][0] or {})
        succ = int(meta.get("success_count", 0)) + (1 if success else 0)
        fail = int(meta.get("failure_count", 0)) + (0 if success else 1)
        total = succ + fail
        eff = round((succ / total) * 100.0, 1) if total > 0 else 0.0
        meta["success_count"] = succ
        meta["failure_count"] = fail
        meta["effectiveness_rate"] = eff
        self.collection.upsert(ids=[runbook_id], documents=[doc], metadatas=[meta])
        return {"id": runbook_id, **meta}

    def query_runbooks(self, query_text: str, n_results: int = 3, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """Perform semantic similarity search over runbooks and historical RCAs."""
        try:
            total = self.collection.count()
            if total == 0:
                return []
            where_filter = {"category": category} if category else None
            results = self.collection.query(
                query_texts=[query_text],
                n_results=min(n_results, total),
                where=where_filter
            )

            matched_docs = []
            if results and results.get("documents"):
                docs = results["documents"][0]
                metadatas = results["metadatas"][0]
                distances = results["distances"][0] if results.get("distances") else [0.0] * len(docs)
                ids = results["ids"][0]

                for doc_id, doc, meta, dist in zip(ids, docs, metadatas, distances):
                    similarity = round(max(0.0, 1.0 - (dist / 2.0)), 3)
                    eff_boost = (float(meta.get("effectiveness_rate", 0.0)) / 100.0) * 0.08
                    matched_docs.append({
                        "id": doc_id,
                        "title": meta.get("title", "Runbook"),
                        "category": meta.get("category", "general"),
                        "service_type": meta.get("service_type", "service"),
                        "risk_level": meta.get("risk_level", "MEDIUM"),
                        "recommended_action": meta.get("recommended_action", "reload_service"),
                        "verification_criteria": meta.get("verification_criteria", ""),
                        "success_count": int(meta.get("success_count", 0)),
                        "failure_count": int(meta.get("failure_count", 0)),
                        "effectiveness_rate": float(meta.get("effectiveness_rate", 0.0)),
                        "similarity_score": round(min(1.0, similarity + eff_boost), 3),
                        "document": doc
                    })
                matched_docs.sort(key=lambda x: x["similarity_score"], reverse=True)
            return matched_docs
        except Exception as e:
            logger.error(f"Error querying ChromaDB: {e}")
            return []

    def index_historical_incident(self, incident_id: str, title: str, rca_hypothesis: str, resolution_action: str):
        """Index verified resolved incidents into ChromaDB for self-improving RAG."""
        try:
            doc = f"Historical Incident: {title}\nVerified Root Cause: {rca_hypothesis}\nVerified Resolution: {resolution_action}"
            self.collection.upsert(
                ids=[f"historical-{incident_id}"],
                documents=[doc],
                metadatas=[{
                    "title": f"Historical Resolution: {title}",
                    "category": "historical_incident",
                    "service_type": "general",
                    "risk_level": "LOW",
                    "recommended_action": resolution_action,
                    "verification_criteria": "Verified baseline recovery from prior incident"
                }]
            )
            logger.info(f"Indexed historical incident {incident_id} into ChromaDB.")
        except Exception as e:
            logger.error(f"Error indexing historical incident: {e}")


def get_chroma_store() -> ChromaKnowledgeStore:
    global _shared_chroma_store
    if _shared_chroma_store is None:
        _shared_chroma_store = ChromaKnowledgeStore()
    return _shared_chroma_store
