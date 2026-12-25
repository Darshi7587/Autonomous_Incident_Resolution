# RIO Automated Testing Guide

See [TESTING_STRATEGY.md](TESTING_STRATEGY.md) and run all suites sequentially from the repository root:

```bash
python tests/run_tests.py
python tests/test_auth_rbac.py
python tests/test_chaos_simulator.py
python tests/test_kubernetes_client.py
python tests/test_telemetry.py
python tests/test_phase2_core.py
python tests/test_phase3_4_nodes_apps.py
python tests/test_phase3_connectors.py
python tests/test_phase5_riomap.py
python tests/test_phase5_6_7_db_k8s_net.py
python tests/test_phase6_7_causal_agents.py
python tests/test_phase8_9_ml_rca.py
python tests/test_phase10_remediation_rollback.py
python tests/test_phase11_chaos_benchmark.py
python tests/test_api_integration.py
python tests/test_e2e_pipeline.py
```

Frontend verification:
```bash
npm --prefix frontend run build
```
