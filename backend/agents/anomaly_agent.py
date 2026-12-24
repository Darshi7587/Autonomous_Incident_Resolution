import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.detection.dynamic_baseline import DynamicBaselineEstimator
from backend.detection.isolation_forest import MultivariateAnomalyDetector
from backend.detection.changepoint import ChangePointAndTrendAnalyzer

logger = logging.getLogger("nexus.agent.anomaly")


class AnomalyDetectionAgent:
    """Agent 3: Statistical, Change-Point & ML Anomaly Detection Agent"""
    def __init__(
        self,
        baseline_estimator: DynamicBaselineEstimator,
        iforest_detector: MultivariateAnomalyDetector,
        changepoint_analyzer: ChangePointAndTrendAnalyzer = None
    ):
        self.baseline_estimator = baseline_estimator
        self.iforest_detector = iforest_detector
        self.changepoint_analyzer = changepoint_analyzer or ChangePointAndTrendAnalyzer()
        self.agent_id = "agent-3"
        self.name = "Anomaly Detection Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Evaluating real telemetry against dynamic IQR/MAD baselines and Isolation Forest...")
        active_metrics = state.get("active_metrics", {})
        snapshot = active_metrics.get("live_snapshot", {})
        anomalies = []

        # 1. Evaluate each real scalar telemetry stream via DynamicBaselineEstimator
        real_series_map = {
            "cpu_utilization_pct": snapshot.get("cpu"),
            "memory_utilization_pct": snapshot.get("memory"),
            "disk_utilization_pct": snapshot.get("disk"),
            "network_rate_kbps": snapshot.get("net_rate_kbps"),
            "http_request_rate_rps": snapshot.get("request_rate_rps"),
            "http_error_rate_pct": snapshot.get("error_rate_pct"),
            "http_latency_p95_ms": snapshot.get("latency")
        }

        for metric_key, val in real_series_map.items():
            if val is None:
                continue
            eval_result = self.baseline_estimator.update_and_evaluate(metric_key, float(val))
            cp_result = self.changepoint_analyzer.evaluate(metric_key, float(val))
            if eval_result.get("is_anomalous"):
                anomalies.append({
                    "type": "STATISTICAL_BASELINE_DEVIATION",
                    "metric": metric_key,
                    "value": round(float(val), 2),
                    "baseline_median": eval_result.get("median"),
                    "z_score": eval_result.get("z_score"),
                    "upper_bound": eval_result.get("upper_bound"),
                    "lower_bound": eval_result.get("lower_bound"),
                    "trend_slope": cp_result.get("trend_slope"),
                    "forecast_next": cp_result.get("forecast_next"),
                    "severity": eval_result.get("severity")
                })
            elif cp_result.get("change_point_detected") or cp_result.get("drift_detected"):
                anomalies.append({
                    "type": "CUSUM_CHANGE_POINT" if cp_result.get("change_point_detected") else "DISTRIBUTION_DRIFT",
                    "metric": metric_key,
                    "value": round(float(val), 2),
                    "trend_slope": cp_result.get("trend_slope"),
                    "forecast_next": cp_result.get("forecast_next"),
                    "drift_score": cp_result.get("drift_score"),
                    "severity": "MEDIUM"
                })

        # 2. Evaluate real 7-D Multivariate Vector via Isolation Forest
        if snapshot:
            real_vector = [
                float(snapshot.get("cpu", 0.0)),
                float(snapshot.get("memory", 0.0)),
                float(snapshot.get("disk", 0.0)),
                float(snapshot.get("net_rate_kbps", 0.0)),
                float(snapshot.get("request_rate_rps", 0.0)),
                float(snapshot.get("error_rate_pct", 0.0)),
                float(snapshot.get("latency", 0.0))
            ]
            ml_score = self.iforest_detector.score_vector(real_vector)
            if ml_score.get("is_anomalous"):
                anomalies.append({
                    "type": "MULTIVARIATE_ISOLATION_FOREST_OUTLIER",
                    "metric": "multivariate_telemetry_vector",
                    "anomaly_score": ml_score.get("anomaly_score"),
                    "model_version": ml_score.get("model_version"),
                    "features": ml_score.get("features"),
                    "top_contributing_features": ml_score.get("top_contributing_features", []),
                    "severity": "CRITICAL" if ml_score.get("anomaly_score", 0) > 0.85 else "HIGH"
                })

        # Preserve any anomaly findings passed in from trigger source if current instantaneous sample stabilized
        existing = state.get("anomaly_findings", [])
        merged = existing + [a for a in anomalies if a not in existing]

        state["anomaly_findings"] = merged
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "ANOMALIES_EVALUATED",
            "tool_calls": [
                "baseline.update_and_evaluate",
                "changepoint.evaluate",
                "isolation_forest.score_vector"
            ],
            "summary": f"Evaluated 7 metric streams (IQR/MAD + CUSUM/drift + Isolation Forest); {len(merged)} anomalies recorded."
        })
        return state
