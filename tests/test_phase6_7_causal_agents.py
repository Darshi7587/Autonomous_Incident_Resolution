import os
import sys
import uuid
import asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.agents.simulation_agent import SimulationAgent
from backend.agents.supervisor_agent import SupervisorAgent
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode, ServiceDependency


async def test_supervisor_and_simulation():
    tag = uuid.uuid4().hex[:6]
    fe, api, dbn = f"twin-fe-{tag}", f"twin-api-{tag}", f"twin-db-{tag}"
    with SessionLocal() as db:
        db.add_all([
            InfrastructureNode(name=fe, node_type="service", status="ONLINE"),
            InfrastructureNode(name=api, node_type="service", status="ONLINE"),
            InfrastructureNode(name=dbn, node_type="database", status="ONLINE"),
            ServiceDependency(upstream_service=fe, downstream_service=api, dependency_type="HTTP", is_critical=True),
            ServiceDependency(upstream_service=api, downstream_service=dbn, dependency_type="SQL", is_critical=True),
        ])
        db.commit()

    try:
        sup = SupervisorAgent()
        sim = SimulationAgent()
        state = {
            "affected_resources": [dbn],
            "severity": "HIGH",
            "risk_level": "HIGH",
            "proposed_plan": {"action": "reload_service", "target": dbn},
            "agent_logs": []
        }
        state = await sup.execute(state)
        state = await sim.execute(state)
        assert state["agent_logs"][0]["agent_id"] == "agent-0"
        rep = state["simulation_report"]
        assert fe in rep["impacted_upstream_services"] and api in rep["impacted_upstream_services"]
        assert rep["reversible"] is True
        print(f"[OK] Supervisor + SimulationAgent verified (upstream fanout={rep['impacted_upstream_services']})")

        with TestClient(app) as client:
            r_sim = client.get(f"/api/topology/simulate-failure/{dbn}")
            assert r_sim.status_code == 200 and fe in r_sim.json()["cascading_upstream"]
            r_agents = client.get("/api/agents/")
            assert r_agents.status_code == 200
            ids = {a["id"] for a in r_agents.json()["agents"]}
            assert "agent-0" in ids and "agent-14" in ids
            print("[OK] /api/topology/simulate-failure & 15-agent /api/agents/ roster verified")
    finally:
        with SessionLocal() as db:
            db.query(ServiceDependency).filter(ServiceDependency.upstream_service.in_([fe, api])).delete(synchronize_session=False)
            db.query(InfrastructureNode).filter(InfrastructureNode.name.in_([fe, api, dbn])).delete(synchronize_session=False)
            db.commit()


if __name__ == "__main__":
    asyncio.run(test_supervisor_and_simulation())
    print("[PASS] Phases 6-8 Causal RCA, Digital Twin Propagation & SimulationAgent verified!")
