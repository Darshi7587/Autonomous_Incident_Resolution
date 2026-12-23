import os
import logging
from typing import Dict, Any, List, Optional
import httpx
from backend.core.config import settings

logger = logging.getLogger("nexus.integrations.kubernetes")


class KubernetesClient:
    """
    Real Kubernetes API client.
    Uses configured KUBERNETES_API_URL or in-cluster ServiceAccount token.
    Never returns fabricated pods or worker nodes when disconnected.
    """
    def __init__(self, api_server: Optional[str] = None):
        self.token_path = "/var/run/secrets/kubernetes.io/serviceaccount/token"
        self.api_server = api_server or settings.KUBERNETES_API_URL
        if not self.api_server and os.path.exists(self.token_path):
            self.api_server = "https://kubernetes.default.svc"

    def _get_headers(self) -> Dict[str, str]:
        if os.path.exists(self.token_path):
            try:
                with open(self.token_path, "r", encoding="utf-8") as f:
                    return {"Authorization": f"Bearer {f.read().strip()}"}
            except Exception:
                pass
        return {}

    def check_health(self) -> Dict[str, Any]:
        """Check Kubernetes API server connectivity."""
        if not self.api_server:
            return {
                "connected": False,
                "api_server": "Not configured",
                "status": "DISCONNECTED",
                "cluster_type": "No KUBECONFIG or in-cluster API endpoint configured"
            }
        try:
            with httpx.Client(timeout=2.5, verify=False) as client:
                resp = client.get(f"{self.api_server.rstrip('/')}/healthz", headers=self._get_headers())
                connected = resp.status_code == 200
                return {
                    "connected": connected,
                    "api_server": self.api_server,
                    "status": "ONLINE" if connected else "UNREACHABLE",
                    "cluster_type": "Kubernetes API"
                }
        except Exception as e:
            return {
                "connected": False,
                "api_server": self.api_server,
                "status": "UNREACHABLE",
                "error": str(e)
            }

    def list_pods(self, namespace: str = "default") -> List[Dict[str, Any]]:
        """List real pods from Kubernetes API if connected, otherwise empty list."""
        if not self.api_server:
            return []
        try:
            with httpx.Client(timeout=4.0, verify=False) as client:
                resp = client.get(
                    f"{self.api_server.rstrip('/')}/api/v1/namespaces/{namespace}/pods",
                    headers=self._get_headers()
                )
                if resp.status_code != 200:
                    return []
                items = resp.json().get("items", [])
                pods = []
                for p in items:
                    meta = p.get("metadata", {})
                    status = p.get("status", {})
                    c_statuses = status.get("containerStatuses", [])
                    restarts = sum(cs.get("restartCount", 0) for cs in c_statuses)
                    ready_count = sum(1 for cs in c_statuses if cs.get("ready"))
                    pods.append({
                        "name": meta.get("name"),
                        "namespace": meta.get("namespace", namespace),
                        "status": status.get("phase", "Unknown"),
                        "restarts": restarts,
                        "ready": f"{ready_count}/{len(c_statuses)}",
                        "node": p.get("spec", {}).get("nodeName", "unscheduled"),
                        "age": meta.get("creationTimestamp")
                    })
                return pods
        except Exception as e:
            logger.debug(f"Failed to list Kubernetes pods: {e}")
            return []

    def check_node_pressure(self) -> List[Dict[str, Any]]:
        """Inspect real Kubernetes worker nodes for MemoryPressure, DiskPressure, and PIDPressure."""
        if not self.api_server:
            return []
        try:
            with httpx.Client(timeout=4.0, verify=False) as client:
                resp = client.get(
                    f"{self.api_server.rstrip('/')}/api/v1/nodes",
                    headers=self._get_headers()
                )
                if resp.status_code != 200:
                    return []
                nodes = []
                for n in resp.json().get("items", []):
                    name = n.get("metadata", {}).get("name")
                    conditions = {c["type"]: c["status"] == "True" for c in n.get("status", {}).get("conditions", [])}
                    nodes.append({
                        "node": name,
                        "ready": conditions.get("Ready", False),
                        "memory_pressure": conditions.get("MemoryPressure", False),
                        "disk_pressure": conditions.get("DiskPressure", False),
                        "pid_pressure": conditions.get("PIDPressure", False)
                    })
                return nodes
        except Exception as e:
            logger.debug(f"Failed to check Kubernetes nodes: {e}")
            return []
