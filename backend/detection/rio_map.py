import math
import logging
import numpy as np
from collections import deque
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sklearn.neighbors import LocalOutlierFactor

from backend.detection.dynamic_baseline import DynamicBaselineEstimator
from backend.detection.changepoint import ChangePointAndTrendAnalyzer
from backend.detection.isolation_forest import MultivariateAnomalyDetector

logger = logging.getLogger("nexus.detection.rio_map")


class RIOMAPEngine:
    """
    RIO-MAP — Multivariate Adaptive Prediction Engine (Part 6).
    Combines 5 analytical layers without hardcoded single thresholds:
      1. Statistical: Rolling Median, MAD, IQR adaptive bounds, Modified Z-score, EWMA, CUSUM.
      2. Machine Learning: Scikit-Learn IsolationForest + LocalOutlierFactor (novelty=True).
      3. Temporal Forecasting: Linear trend slope & honest memory/disk exhaustion countdown.
      4. Multivariate Correlation: Cross-metric co-movement across CPU, Mem, Disk, Net, Err, Latency.
      5. Risk Synthesis: Calibrated composite anomaly_score (0..1) and risk_score (0..100) + evidence.
    """
    def __init__(self, sample_interval_seconds: float = 5.0):
        self.sample_interval_seconds = sample_interval_seconds
        self.baseline = DynamicBaselineEstimator(window_size=60)
        self.changepoint = ChangePointAndTrendAnalyzer(window_size=40, cusum_threshold=4.5)
        self.iforest = MultivariateAnomalyDetector(contamination=0.05)
        self.lof = LocalOutlierFactor(n_neighbors=12, novelty=True, contamination=0.05)
        self.lof_fitted = False
        self._lof_buffer: deque = deque(maxlen=150)
        self._ewma: Dict[str, float] = {}
        self._ewma_alpha = 0.25

    def fit_healthy_reference(self, vectors: np.ndarray) -> bool:
        """Fit both IsolationForest and LOF models on clean healthy multivariate baselines."""
        if len(vectors) < 20:
            return False
        ok_if = self.iforest.fit_baseline(vectors)
        try:
            k = max(5, min(12, len(vectors) - 2))
            self.lof = LocalOutlierFactor(n_neighbors=k, novelty=True, contamination=0.05)
            self.lof.fit(vectors)
            self.lof_fitted = True
        except Exception as e:
            logger.warning(f"LOF fit skipped: {e}")
            self.lof_fitted = False
        return ok_if

    def _update_ewma(self, key: str, val: float) -> float:
        prev = self._ewma.get(key)
        nxt = val if prev is None else (self._ewma_alpha * val + (1.0 - self._ewma_alpha) * prev)
        self._ewma[key] = nxt
        return round(nxt, 3)

    def evaluate_snapshot(self, host: str, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluate a live telemetry snapshot across all 5 RIO-MAP layers."""
        metric_map = {
            "cpu_utilization_pct": float(snapshot.get("cpu", 0.0)),
            "memory_utilization_pct": float(snapshot.get("memory", 0.0)),
            "disk_utilization_pct": float(snapshot.get("disk", 0.0)),
            "network_rate_kbps": float(snapshot.get("net_rate_kbps", 0.0)),
            "http_error_rate_pct": float(snapshot.get("error_rate_pct", 0.0)),
            "http_latency_p95_ms": float(snapshot.get("latency", 0.0)),
        }

        contributing_metrics: List[Dict[str, Any]] = []
        evidence: List[str] = []
        exhaustion_predictions: List[Dict[str, Any]] = []

        stat_scores: List[float] = []
        trend_risk = 0.0

        for mkey, val in metric_map.items():
            ewma_val = self._update_ewma(mkey, val)
            stat = self.baseline.update_and_evaluate(mkey, val)
            cp = self.changepoint.evaluate(mkey, val)

            z = float(stat.get("z_score") or 0.0)
            stat_norm = min(1.0, z / 6.0)
            stat_scores.append(stat_norm)

            slope = float(cp.get("trend_slope") or 0.0)
            if stat.get("is_anomalous") or cp.get("change_point_detected") or cp.get("drift_detected"):
                contributing_metrics.append({
                    "metric": mkey,
                    "observed": round(val, 2),
                    "ewma": ewma_val,
                    "baseline_median": stat.get("median"),
                    "z_score": round(z, 2),
                    "trend_slope": round(slope, 4),
                    "change_point": bool(cp.get("change_point_detected")),
                    "drift_detected": bool(cp.get("drift_detected")),
                })
                evidence.append(
                    f"{mkey}={round(val,2)} (ewma={ewma_val}, median={stat.get('median')}, Z={round(z,2)}, slope={round(slope,3)})"
                )

            # Layer 3: Honest exhaustion prediction only when slope shows genuine positive growth
            if mkey in ("memory_utilization_pct", "disk_utilization_pct") and slope > 0.08 and val < 95.0:
                samples_left = (95.0 - val) / slope
                mins_left = round((samples_left * self.sample_interval_seconds) / 60.0, 1)
                if 0.0 < mins_left <= 180.0:
                    trend_risk = max(trend_risk, 0.35 if mins_left > 15 else 0.7)
                    exhaustion_predictions.append({
                        "metric": mkey,
                        "current_pct": round(val, 2),
                        "slope_per_sample": round(slope, 3),
                        "predicted_threshold_pct": 95.0,
                        "estimated_minutes_to_threshold": mins_left
                    })

        # Layer 2: Multivariate IsolationForest + LOF
        vec = [
            metric_map["cpu_utilization_pct"],
            metric_map["memory_utilization_pct"],
            metric_map["disk_utilization_pct"],
            metric_map["network_rate_kbps"],
            float(snapshot.get("request_rate_rps", 0.0)),
            metric_map["http_error_rate_pct"],
            metric_map["http_latency_p95_ms"],
        ]
        if_res = self.iforest.score_vector(vec)
        if_score = float(if_res.get("anomaly_score") or 0.0) if if_res.get("model_status") == "ONLINE" else 0.0

        self._lof_buffer.append(vec)
        if not self.lof_fitted and len(self._lof_buffer) >= 25:
            self.fit_healthy_reference(np.array(self._lof_buffer))

        lof_outlier = False
        lof_score = 0.0
        if self.lof_fitted:
            try:
                pred_lof = self.lof.predict([vec])[0]
                raw_lof = float(self.lof.decision_function([vec])[0])
                lof_outlier = bool(pred_lof == -1 or raw_lof < 0.0)
                lof_score = round(float(np.clip(0.5 - raw_lof * 0.5, 0.0, 1.0)), 3)
            except Exception:
                pass

        if if_res.get("is_anomalous"):
            evidence.append(f"IsolationForest outlier (index={if_score}, top={ [f['feature'] for f in if_res.get('top_contributing_features', [])] })")
        if lof_outlier:
            evidence.append(f"LocalOutlierFactor novelty deviation detected (index={lof_score})")

        # Layer 4 & 5: Multivariate correlation + composite anomaly/risk score
        active_correlates = len(contributing_metrics)
        co_movement_bonus = min(0.25, active_correlates * 0.08)
        max_stat = max(stat_scores) if stat_scores else 0.0
        ml_blend = max(if_score, lof_score)
        anomaly_index = round(min(1.0, 0.45 * max_stat + 0.35 * ml_blend + 0.20 * max(trend_risk, co_movement_bonus)), 3)
        risk_score = round(anomaly_index * 100.0, 1)

        if risk_score >= 80:
            severity = "CRITICAL"
        elif risk_score >= 55:
            severity = "HIGH"
        elif risk_score >= 30:
            severity = "MEDIUM"
        else:
            severity = "LOW"

        rec = (
            f"Investigate {', '.join(c['metric'] for c in contributing_metrics[:3])} on '{host}'."
            if contributing_metrics
            else f"'{host}' operating within adaptive statistical & ML baseline envelope."
        )

        return {
            "engine": "RIO-MAP",
            "host": host,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "anomaly_score": anomaly_index,
            "risk_score": risk_score,
            "severity": severity,
            "is_anomalous": bool(contributing_metrics or if_res.get("is_anomalous") or lof_outlier),
            "iforest_score": if_score,
            "lof_score": lof_score,
            "lof_outlier": lof_outlier,
            "contributing_metrics": contributing_metrics,
            "exhaustion_predictions": exhaustion_predictions,
            "supporting_evidence": evidence,
            "recommended_investigation": rec
        }


rio_map_engine = RIOMAPEngine()
