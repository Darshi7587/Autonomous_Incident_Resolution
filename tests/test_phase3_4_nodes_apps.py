import os
import sys
import uuid
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode, NodeMetricsSnapshot
from node_agent.rio_agent import RioNodeAgent


def test_multi_node_and_applications():
    test_hostname = f"remote-win-node-{uuid.uuid4().hex[:6]}"
    with TestClient(app) as client:
        # 1. Authenticate as admin
        login = client.post("/api/auth/login", json={"username": "admin", "password": "nexus_admin_2026"})
        assert login.status_code == 200
        jwt_token = login.json()["access_token"]

        # 2. Register remote node
        reg = client.post(
            "/api/nodes/register",
            headers={"Authorization": f"Bearer {jwt_token}"},
            json={"hostname": test_hostname, "os_platform": "Windows 11", "ip_address": "10.0.0.42"}
        )
        assert reg.status_code == 200
        node_token = reg.json()["node_token"]
        assert node_token.startswith("rio_node_")

        # 2b. Verify newly registered node starts as AGENT NOT CONNECTED until handshake
        pre_nodes = client.get("/api/nodes/").json()
        assert any(n["name"] == test_hostname and n["status"] == "AGENT NOT CONNECTED" for n in pre_nodes)

        # 3. Verify unauthenticated telemetry push is rejected (401)
        unauth = client.post("/api/nodes/telemetry", json={"cpu_pct": 10, "memory_pct": 20, "disk_pct": 30})
        assert unauth.status_code == 401

        # 4. Collect real payload using RioNodeAgent and push via X-Node-Token
        agent = RioNodeAgent(controller_url="http://testserver", node_token=node_token)
        diag = agent.diagnose()
        assert diag["machine_id"] and diag["sampled_processes"] > 0
        payload = agent.collect_payload()
        assert len(payload["processes"]) > 0
        assert "event_id" in payload and "machine_id" in payload and "agent_health" in payload
        push = client.post("/api/nodes/telemetry", headers={"X-Node-Token": node_token}, json=payload)
        assert push.status_code == 200
        assert push.json()["status"] == "INGESTED"

        # 4b. Duplicate event_id prevention & remote config propagation
        dup = client.post("/api/nodes/telemetry", headers={"X-Node-Token": node_token}, json=payload)
        assert dup.status_code == 200 and dup.json()["status"] == "DUPLICATE_IGNORED"

        node_id = reg.json()["node_id"]
        cfg_res = client.put(
            f"/api/nodes/{node_id}/config",
            headers={"Authorization": f"Bearer {jwt_token}"},
            json={"collection_interval_seconds": 15}
        )
        assert cfg_res.status_code == 200 and cfg_res.json()["config"]["collection_interval_seconds"] == 15

        # 4c. Offline buffering & replay verification
        agent._buffer_offline(agent.collect_payload())
        assert agent._count_buffered() >= 1
        agent._flush_offline_buffer(client)
        assert agent._count_buffered() == 0

        # 5. Heartbeat check returns updated remote config
        hb = client.post("/api/nodes/heartbeat", headers={"X-Node-Token": node_token})
        assert hb.status_code == 200
        assert hb.json()["status"] == "ACK"
        assert hb.json()["config"]["collection_interval_seconds"] == 15

        # 6. Verify node listing & history
        nodes = client.get("/api/nodes/").json()
        assert any(n["name"] == test_hostname and n["status"] == "ONLINE" for n in nodes)
        hist = client.get(f"/api/nodes/{test_hostname}/history").json()
        assert len(hist) >= 1

        # 7. Application & Process monitoring endpoints (incl. Phase 1 grouped/tree/detail)
        procs = client.get("/api/applications/processes").json()
        assert len(procs) > 0
        first_proc = procs[0]
        assert "ppid" in first_proc and "start_time" in first_proc and "hostname" in first_proc
        grouped = client.get("/api/applications/grouped").json()
        assert len(grouped) > 0 and "baseline_cpu_percent" in grouped[0]
        tree = client.get("/api/applications/tree").json()
        assert isinstance(tree, list)
        det = client.get(f"/api/applications/processes/detail/{first_proc['pid']}").json()
        assert det["pid"] == first_proc["pid"]
        phist = client.get(f"/api/applications/processes/{first_proc['process_name']}/history").json()
        assert phist["process_name"] == first_proc["process_name"]
        svcs = client.get("/api/applications/services").json()
        assert isinstance(svcs, list)

        # 8. Cleanup test remote node
        with SessionLocal() as db:
            db.query(NodeMetricsSnapshot).filter(NodeMetricsSnapshot.node_name == test_hostname).delete()
            db.query(InfrastructureNode).filter(InfrastructureNode.name == test_hostname).delete()
            db.commit()

    print("[PASS] Phase 3 & 4 Multi-Node Agent + Application/Process Monitoring verified!")


if __name__ == "__main__":
    test_multi_node_and_applications()
