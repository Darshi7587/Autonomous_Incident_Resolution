# RIO / NEXUS AI 2.0 — Experimental Evaluation Results

- **Generated At**: `2026-12-24T17:33:15.830638+00:00`
- **Dataset Classification**: Controlled Labeled Test Scenarios (Reproducible Diurnal + Subtle Creep + Step Change + Multi-Hop Cascade Topologies; seeded RNG `2026`). **Not** fabricated production numbers.
- **Evaluated Telemetry Samples**: `65` (`22` positive anomalies, `43` healthy baseline)

## Comparative Configuration Matrix

| Configuration | Precision | Recall | F1-Score | False Positive Rate | RCA Top-1 Accuracy | Eval Runtime (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 1. Static Threshold Detection | 1.0 | 0.4545 | 0.625 | 0.0 | 0.0% | 0.05 |
| 2. Statistical + ML Anomaly Detection (IQR/MAD + CUSUM + IForest) | 0.7857 | 1.0 | 0.88 | 0.1395 | 0.0% | 1662.71 |
| 3. Dependency-Aware RCA (ML Detection + NetworkX Graph Ranking) | 0.7857 | 1.0 | 0.88 | 0.1395 | 100.0% | 1682.78 |
| 4. Complete RIO Autonomous Workflow (ML + Dependency RCA + Risk-Gated Self-Healing) | 0.7857 | 1.0 | 0.88 | 0.1395 | 100.0% | 1682.78 |

## Key Empirical Findings

1. **Anomaly Recall Gain**: Dynamic IQR/MAD + CUSUM + Isolation Forest improved recall from **0.4545** (Static Thresholds) to **1.0** by catching subtle creeping degradation before static limits tripped.
2. **Root-Cause Precision**: Topological dependency ranking raised RCA Top-1 root-cause identification across cascading multi-hop failures from **0.0%** (first-symptom alert) to **100.0%**.
