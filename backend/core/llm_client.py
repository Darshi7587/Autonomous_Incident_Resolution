import logging
from typing import Dict, Any, Optional, List
import httpx
from backend.core.config import settings

logger = logging.getLogger("nexus.core.llm")


class LLMClient:
    """
    Asynchronous LLM client supporting local Ollama models and optional hosted providers.
    Enforces strict evidence-grounding prompts so RCA output never invents supporting telemetry.
    """
    def __init__(self):
        self.provider = settings.LLM_PROVIDER.lower()
        self.ollama_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.ollama_model = settings.OLLAMA_MODEL

    async def check_ollama_health(self) -> Dict[str, Any]:
        """Verify if local Ollama daemon is running and list available models."""
        async with httpx.AsyncClient(timeout=2.5) as client:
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
                return {"connected": False, "url": self.ollama_url, "status": "STANDBY", "models": [], "note": str(e)}

    async def synthesize_rca(
        self,
        incident_title: str,
        affected_resources: List[str],
        supporting_evidence: List[Dict[str, Any]],
        matched_runbooks: List[Dict[str, Any]],
        blast_radius: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Invoke Ollama (or OpenAI if configured) to synthesize a concise, strictly evidence-backed RCA hypothesis.
        Returns None if no LLM server is reachable so the RCA agent uses deterministic evidence synthesis.
        """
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

        # 1. Try local Ollama first
        if self.provider == "ollama" or not settings.OPENAI_API_KEY:
            health = await self.check_ollama_health()
            if health.get("connected") and health.get("models"):
                model_to_use = self.ollama_model
                if model_to_use not in health["models"] and health["models"]:
                    model_to_use = health["models"][0]
                try:
                    async with httpx.AsyncClient(timeout=20.0) as client:
                        resp = await client.post(
                            f"{self.ollama_url}/api/generate",
                            json={"model": model_to_use, "prompt": prompt, "stream": False}
                        )
                        if resp.status_code == 200:
                            text = resp.json().get("response", "").strip()
                            if text:
                                return {"hypothesis": text, "model": f"ollama/{model_to_use}"}
                except Exception as e:
                    logger.warning(f"Ollama RCA generation failed: {e}")

        # 2. Optional OpenAI fallback if API key configured
        if settings.OPENAI_API_KEY:
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                        json={
                            "model": "gpt-4o-mini",
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.1
                        }
                    )
                    if resp.status_code == 200:
                        text = resp.json()["choices"][0]["message"]["content"].strip()
                        if text:
                            return {"hypothesis": text, "model": "openai/gpt-4o-mini"}
            except Exception as e:
                logger.warning(f"OpenAI RCA generation failed: {e}")

        return None


llm_client = LLMClient()
