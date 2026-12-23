import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.integrations.kubernetes.client import KubernetesClient


def test_k8s_client():
    client = KubernetesClient()
    health = client.check_health()
    assert "status" in health
    pods = client.list_pods()
    assert isinstance(pods, list)
    nodes = client.check_node_pressure()
    assert isinstance(nodes, list)
    print(f"[PASS] Kubernetes API client verified (status={health['status']}, pods={len(pods)}).")


if __name__ == "__main__":
    test_k8s_client()
