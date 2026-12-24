import os
import sys
import socket
import threading
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.integrations.databases.monitor import db_monitor
from backend.integrations.network.network_monitor import network_monitor
from backend.integrations.kubernetes.client import KubernetesClient


def test_db_k8s_network():
    # 1. Direct DatabaseMonitor probe on real SQLite
    sq = db_monitor.probe_target("sqlite", file_path="./data/nexus_ai.db")
    assert sq["available"] and sq["status"] == "HEALTHY"
    assert sq["storage_mb"] >= 0
    bad_sq = db_monitor.probe_target("sqlite", file_path="./data/does_not_exist_123.db")
    assert not bad_sq["available"]
    print(f"[PASS] DatabaseMonitor SQLite verified (size={sq['storage_mb']}MB, latency={sq['latency_ms']}ms).")

    # 2. Direct NetworkIntelligenceMonitor (interfaces, ping response structure, real TCP socket probe)
    nics = network_monitor.get_interfaces()
    assert len(nics) > 0
    ping_res = network_monitor.ping_host("127.0.0.1", count=1)
    assert "reachable" in ping_res and "packet_loss_pct" in ping_res

    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    t = threading.Thread(target=lambda: srv.accept()[0].close(), daemon=True)
    t.start()
    tcp_res = network_monitor.check_dns_and_tcp("127.0.0.1", port=port)
    srv.close()
    assert tcp_res["dns_resolved"] and tcp_res["tcp_connected"]
    print(f"[PASS] NetworkIntelligenceMonitor verified ({len(nics)} interfaces, TCP latency={tcp_res['tcp_latency_ms']}ms).")

    # 3. Kubernetes client extensions
    k8s = KubernetesClient()
    assert k8s.list_deployments() == []
    assert k8s.list_services() == []
    print("[PASS] KubernetesClient deployment/service endpoints verified.")

    # 4. API Integration checks
    with TestClient(app) as client:
        dbs = client.get("/api/databases/").json()
        assert len(dbs) >= 1
        assert all("password" not in str(d).lower() or "password_env_var" in d for d in dbs)

        ifaces = client.get("/api/network/interfaces").json()
        assert len(ifaces) > 0

        np_res = client.post("/api/network/probe", json={"target_host": "127.0.0.1", "port": 80})
        assert np_res.status_code == 200

        assert client.get("/api/infrastructure/kubernetes/deployments").status_code == 200
        assert client.get("/api/infrastructure/kubernetes/services").status_code == 200

    print("[PASS] Phase 5, 6 & 7 DB + K8s + Network API integration verified!")


if __name__ == "__main__":
    test_db_k8s_network()
