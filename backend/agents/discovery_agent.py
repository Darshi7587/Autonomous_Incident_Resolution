import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.integrations.docker.client import DockerClient
from backend.monitoring.collector import telemetry_collector
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode

logger = logging.getLogger("nexus.agent.discovery")


class DiscoveryAgent:
    """Agent 1: Infrastructure Discovery Agent"""
    def __init__(self, docker_client: DockerClient):
        self.docker_client = docker_client
        self.agent_id = "agent-1"
        self.name = "Infrastructure Discovery Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Scanning real hosts, containers, and registered inventory...")
        discovered = []

        # 1. Real Host Discovery via psutil/socket/platform
        host_info = telemetry_collector.get_host_identity()
        discovered.append({
            "id": f"host-{host_info['hostname']}",
            "name": host_info["hostname"],
            "type": "host",
            "status": "ONLINE",
            "ip_address": host_info["ip_address"],
            "os": host_info["os"],
            "cpu_cores": host_info["cpu_cores"],
            "memory_total_gb": host_info["memory_total_gb"]
        })

        # 2. Live Docker Containers
        containers = await self.docker_client.list_containers(all_containers=True)
        for c in containers:
            discovered.append({
                "id": c["id"],
                "name": c["name"],
                "type": "container",
                "image": c["image"],
                "status": "ONLINE" if "up" in str(c["status"]).lower() or c["status"] == "running" else "DEGRADED",
                "restart_count": c["restart_count"],
                "ports": c["ports"]
            })

        # 3. Sync discovered nodes into DB inventory
        with SessionLocal() as db:
            for item in discovered:
                existing = db.query(InfrastructureNode).filter(InfrastructureNode.name == item["name"]).first()
                if existing:
                    existing.status = item["status"]
                    existing.last_seen = datetime.now(timezone.utc)
                    existing.metadata_json = item
                else:
                    db.add(InfrastructureNode(
                        name=item["name"],
                        node_type=item["type"],
                        status=item["status"],
                        ip_address=item.get("ip_address"),
                        metadata_json=item
                    ))
            # Also include registered nodes from DB
            all_db_nodes = db.query(InfrastructureNode).all()
            existing_names = {d["name"] for d in discovered}
            for db_n in all_db_nodes:
                if db_n.name not in existing_names:
                    discovered.append({
                        "id": db_n.id,
                        "name": db_n.name,
                        "type": db_n.node_type,
                        "status": db_n.status,
                        "ip_address": db_n.ip_address
                    })
            db.commit()

        state["discovered_nodes"] = discovered
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "DISCOVERY_COMPLETED",
            "tool_calls": ["psutil.host_identity", "docker.list_containers", "db.sync_inventory"],
            "summary": f"Discovered {len(discovered)} real infrastructure nodes ({len(containers)} containers)."
        })
        return state
