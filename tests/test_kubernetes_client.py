import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.integrations.kubernetes.client import KubernetesClient

def test_k8s_client():
    client = KubernetesClient()
    health = client.check_health()
    assert "status" in health
    pods = client.list_pods()
    assert len(pods) > 0
    nodes = client.check_node_pressure()
    assert len(nodes) > 0
    print("[PASS] Kubernetes API integration tests completed successfully.")

if __name__ == "__main__":
    test_k8s_client()
