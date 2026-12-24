import logging
from typing import Dict, Any, Optional, List
import httpx
from backend.core.config import settings

logger = logging.getLogger("nexus.core.llm")


class LLMClient:
    """
    100% Free & Local LLM client powered by Ollama (Llama / Qwen / Gemma).
    Zero paid API dependencies. Enforces strict evidence-grounding prompts and
    falls back gracefully to deterministic evidence synthesis when offline.
    """
    def __init__(self):
        self.ollama_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.ollama_model = settings.OLLAMA_MODEL
        self.timeout_seconds = settings.OLLAMA_TIMEOUT_SECONDS

    async def check_ollama_health(self) -> Dict[str, Any]:
        """Verify if local Ollama daemon is running and list available models."""
        async with httpx.AsyncClient(timeout=2.0) as client:
            try:
                resp = await client.get(f"{self.ollama_url}/api/tags")
                if resp.status_code == 200:
                    models = [m.get("name") for m in resp.json().get("models", [])]
                    return {
                        "connected": True,
                        "url": self.ollama_url,
                        "status": "ONLINE",
                        "models": models
                    }
                return {"connected": False, "url": self.ollama_url, "status": "DOWN", "models": []}
            except Exception as e:
                return {"connected": False, "url": self.ollama_url, "status": "STANDBY", "models": [], "note": repr(e)}

    async def synthesize_rca(
        self,
        incident_title: str,
        affected_resources: List[str],
        supporting_evidence: List[Dict[str, Any]],
        matched_runbooks: List[Dict[str, Any]],
        blast_radius: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Invoke local Ollama to synthesize a concise, strictly evidence-backed RCA hypothesis.
        Returns None if Ollama is unreachable or times out so deterministic synthesis takes over.
        """
        health = await self.check_ollama_health()
        available_models = health.get("models") or []
        if not health.get("connected") or not available_models:
            return None

        evidence_lines = "\n".join(
            f"- [{ev.get('type')}] {ev.get('evidence')}" for ev in supporting_evidence
        ) or "- No anomalous telemetry lines provided."

        runbook_lines = "\n".join(
            f"- {rb.get('title')} (Action: {rb.get('recommended_action')})" for rb in matched_runbooks
        ) or "- None matched."

        prompt = (
            "You are an enterprise SRE Root Cause Analysis Engine.\n"
            "STRICT RULE: State ONLY facts directly supported by the OBSERVED EVIDENCE below. "
            "Do NOT invent any metrics, log lines, timestamps, or service names.\n\n"
            f"Incident: {incident_title}\n"
            f"Affected Resources: {', '.join(affected_resources)}\n"
            f"Blast Radius: {', '.join(blast_radius)}\n\n"
            f"OBSERVED EVIDENCE:\n{evidence_lines}\n\n"
            f"RETRIEVED RUNBOOKS:\n{runbook_lines}\n\n"
            "Provide a concise 2-3 sentence root cause hypothesis citing only the observed evidence."
        )

        # Select configured model if available, else fastest loaded local model
        model_to_use = self.ollama_model
        if model_to_use not in available_models:
            preferred_order = ("llama3.2:1b", "qwen2.5:1.5b", "gemma2:2b", "llama3.2:latest")
            chosen = next((m for m in preferred_order if m in available_models), available_models[0])
            model_to_use = chosen

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    f"{self.ollama_url}/api/generate",
                    json={"model": model_to_use, "prompt": prompt, "stream": False}
                )
                if resp.status_code == 200:
                    text = resp.json().get("response", "").strip()
                    if text:
                        return {"hypothesis": text, "model": f"ollama/{model_to_use}"}
        except Exception as e:
            logger.warning(f"Ollama RCA generation fallback triggered ({repr(e)}).")

        return None


llm_client = LLMClient()
