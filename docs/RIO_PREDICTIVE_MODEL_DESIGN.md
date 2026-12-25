# RIO-MAP Predictive Model Design

## Overview
**RIO-MAP** (`backend/detection/rio_map.py`) is RIO's 5-layer Multivariate Adaptive Prediction Engine:
1. **Layer 1 (Statistical)**: Rolling median, MAD, adaptive IQR fences, Modified Z-score, EWMA (`alpha=0.25`), and two-sided CUSUM shift detection.
2. **Layer 2 (Unsupervised ML)**: Persisted `IsolationForest` (`v1`) + `LocalOutlierFactor(novelty=True)` trained on clean baseline samples (`_lof_buffer`).
3. **Layer 3 (Temporal & Exhaustion Forecasting)**: Linear regression slope across recent window and honest time-to-threshold countdown (`95%` utilization) emitted strictly when positive upward growth `slope > 0.08` exists.
4. **Layer 4 (Multivariate Correlation)**: Correlates co-moving deviations across CPU, memory, disk, network throughput, HTTP error rate, and P95 latency.
5. **Layer 5 (Risk Calibration)**: Emits normalized `anomaly_score` (`0..1`), `risk_score` (`0..100`), calibrated `severity` (`LOW`/`MEDIUM`/`HIGH`/`CRITICAL`), contributing metrics, evidence strings, and recommended investigation steps. Note: `anomaly_score` and `risk_score` are empirical composite indices, not calibrated posterior probabilities.
