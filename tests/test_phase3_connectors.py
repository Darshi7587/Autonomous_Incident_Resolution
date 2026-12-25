import os
import sys
import asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.integrations.databases.monitor import db_monitor
from backend.core.event_bus import event_bus


async def test_event_bus_and_mssql():
    # 1. EventBus pub/sub verification
    received = []
    async def _sub(ev):
        received.append(ev)
    event_bus.subscribe("test_topic", _sub)
    await event_bus.publish("test_topic", {"metric": "cpu", "value": 42.0}, source="unit_test")
    assert len(received) == 1
    assert event_bus.recent_events(topic="test_topic", limit=5)[0]["payload"]["value"] == 42.0
    print("[OK] TelemetryEventBus pub/sub + ring buffer verified")

    # 2. MSSQL unreachable port test (honest UNREACHABLE)
    ms_res = db_monitor.probe_target("mssql", host="127.0.0.1", port=59433)
    assert ms_res["available"] is False and ms_res["status"] == "UNREACHABLE"
    print(f"[OK] MSSQL probe reported honest status={ms_res['status']}")


def test_plugin_registry_apis():
    with TestClient(app) as client:
        # 1. List plugins
        r_list = client.get("/api/integrations/plugins")
        assert r_list.status_code == 200
        plugins = {p["id"]: p for p in r_list.json()["plugins"]}
        for expected in ("os_host", "docker_runtime", "kubernetes", "web_app_runtimes", "databases", "cloud_providers", "security_events"):
            assert expected in plugins
        assert plugins["os_host"]["connected"] is True
        assert plugins["cloud_providers"]["status"] == "UNCONFIGURED"
        print(f"[OK] CollectorRegistry returned {len(plugins)} modular plugins (cloud=UNCONFIGURED honestly)")

        # 2. Toggle & test plugin
        r_test = client.post("/api/integrations/plugins/web_app_runtimes/test")
        assert r_test.status_code == 200 and r_test.json()["connected"] is True

        r_tog = client.put("/api/integrations/plugins/cloud_providers/toggle", json={"enabled": False})
        assert r_tog.status_code == 200 and r_tog.json()["enabled"] is False
        client.put("/api/integrations/plugins/cloud_providers/toggle", json={"enabled": True})

        # 3. Failed login security event detection
        client.post("/api/auth/login", json={"username": "admin", "password": "wrong_password_probe"})
        r_sec = client.get("/api/integrations/security-events")
        assert r_sec.status_code == 200 and r_sec.json()["failed_logins_15m"] >= 1
        print("[OK] SecurityMonitorPlugin captured real AUTH_LOGIN_FAILED audit event")

        # 4. EventBus endpoint
        r_eb = client.get("/api/integrations/event-bus")
        assert r_eb.status_code == 200 and "events" in r_eb.json()

    print("[PASS] Phase 3 & 4 Universal Connectors, Security Monitor, MSSQL & EventBus verified!")


if __name__ == "__main__":
    asyncio.run(test_event_bus_and_mssql())
    test_plugin_registry_apis()
