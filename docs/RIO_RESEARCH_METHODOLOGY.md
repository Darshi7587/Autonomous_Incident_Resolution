# RIO Research Methodology & Empirical Evaluation

## Research Direction
*Dependency-Aware, Risk-Constrained Autonomous Incident Detection and Self-Healing in Distributed Infrastructure.*

## Evaluated Configurations ([evaluation/run_benchmark.py](../evaluation/run_benchmark.py))
1. **Static Threshold Baseline** (`CPU > 80%`, `Mem > 85%`, `Latency > 400ms`, `Err > 10%`)
2. **Statistical + ML Detection** (`IQR/MAD` + `CUSUM` + `IsolationForest`)
3. **Dependency-Aware RCA** (ML detection + `NetworkX` topological root-cause ranking + `alternative_hypotheses`)
4. **Complete RIO Workflow** (Dependency RCA + RAG retrieval + Risk/Simulation gates + Allowlisted execution + Recovery verification)

## Measured Results Summary
See [RESEARCH_RESULTS.md](RESEARCH_RESULTS.md) for current reproducible dataset output (`Precision`, `Recall`, `F1`, `FPR`, `RCA Top-1 Accuracy`, `Eval Runtime`). All numbers are strictly measured on clearly labeled reproducible test waveforms (`CONTROLLED_LABELED_BENCHMARK`).
