import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.integrations.chaos.simulator import ChaosSimulator

def test_chaos_catalog():
    sim = ChaosSimulator()
    scenarios = sim.get_supported_scenarios()
    assert "cpu_saturation" in scenarios
    assert "memory_leak" in scenarios
    assert "database_timeout" in scenarios
    assert "cascading_failure" in scenarios
    print("[PASS] Chaos simulator scenarios catalog validated.")

if __name__ == "__main__":
    test_chaos_catalog()
