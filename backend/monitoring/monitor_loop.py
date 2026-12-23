import asyncio
import logging
import socket
import time
from datetime import datetime, timezone
from backend.core.config import settings
from backend.monitoring.collector import telemetry_collector
from backend.correlation.correlator import IncidentCorrelator
from backend.workflows.orchestrator import get_orchestrator
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode, MonitoredEndpoint, IntegrationConfig
from backend.api.websocket_hub import ws_hub

logger = logging.getLogger("nexus.monitoring.loop")


class ContinuousMonitorLoop:
    """
    Continuous background observability & statistical anomaly detection engine.
    Polls real host, Prometheus, Docker, OTel, and Blackbox endpoint telemetry,
    evaluates dynamic IQR/MAD baselines and Isolation Forest vectors,
    correlates alerts, and automatically triggers the 13-agent LangGraph pipeline.
    """
    def __init__(self):
        self._running = False
        self._task = None
        self.correlator = IncidentCorrelator(correlation_window_seconds=180)
        self._last_trigger_ts: dict = {}
        self._cooldown_seconds = 90
        self._cycle_count = 0

    async def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("Continuous real-time monitoring loop started.")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Continuous real-time monitoring loop stopped.")

    async def _run_loop(self):
        host_name = socket.gethostname()
        while self._running:
            try:
                self._cycle_count += 1
                orchestrator = get_orchestrator()
                snapshot = await telemetry_collector.collect_snapshot()

                # Broadcast real telemetry tick to connected WebSocket clients
                await ws_hub.broadcast("telemetry_tick", {
                    "time": snapshot["time"],
                    "timestamp": snapshot["timestamp"],
                    "cpu": snapshot["cpu"],
                    "memory": snapshot["memory"],
                    "disk": snapshot["disk"],
                    "net_rate_kbps": snapshot["net_rate_kbps"],
                    "request_rate_rps": snapshot["request_rate_rps"],
                    "error_rate_pct": snapshot["error_rate_pct"],
                    "latency": snapshot["latency"],
                    "source": snapshot["source"]
                })

                # Evaluate Dynamic Statistical Baselines (no hardcoded static thresholds)
                tracked_metrics = {
                    "cpu_utilization_pct": snapshot["cpu"],
                    "memory_utilization_pct": snapshot["memory"],
                    "disk_utilization_pct": snapshot["disk"],
                    "http_error_rate_pct": snapshot["error_rate_pct"],
                    "http_latency_p95_ms": snapshot["latency"]
                }

                detected_anomalies = []
                for metric_name, val in tracked_metrics.items():
                    if val is None:
                        continue
                    res = orchestrator.baseline_estimator.update_and_evaluate(metric_name, float(val))
                    if res.get("is_anomalous"):
                        detected_anomalies.append({
                            "type": "STATISTICAL_BASELINE_DEVIATION",
                            "metric": metric_name,
                            "value": float(val),
                            "baseline_value": res.get("median"),
                            "z_score": res.get("z_score"),
                            "severity": res.get("severity", "WARNING")
                        })

                # Evaluate 7-D Multivariate Isolation Forest Vector
                vec = [
                    float(snapshot.get("cpu", 0.0)),
                    float(snapshot.get("memory", 0.0)),
                    float(snapshot.get("disk", 0.0)),
                    float(snapshot.get("net_rate_kbps", 0.0)),
                    float(snapshot.get("request_rate_rps", 0.0)),
                    float(snapshot.get("error_rate_pct", 0.0)),
                    float(snapshot.get("latency", 0.0))
                ]
                ml_res = orchestrator.iforest_detector.score_vector(vec)
                if ml_res.get("is_anomalous"):
                    detected_anomalies.append({
                        "type": "MULTIVARIATE_ISOLATION_FOREST_OUTLIER",
                        "metric": "multivariate_telemetry_vector",
                        "value": ml_res.get("anomaly_score"),
                        "anomaly_score": ml_res.get("anomaly_score"),
                        "severity": "HIGH" if ml_res.get("anomaly_score", 0) > 0.78 else "MEDIUM"
                    })

                # Correlate & trigger 13-agent LangGraph investigation if anomaly detected outside cooldown
                if detected_anomalies:
                    now_ts = time.time()
                    last_ts = self._last_trigger_ts.get(host_name, 0)
                    if now_ts - last_ts >= self._cooldown_seconds:
                        self._last_trigger_ts[host_name] = now_ts
                        primary = detected_anomalies[0]
                        alert_payload = {
                            "service": host_name,
                            "title": f"Anomaly Detected: {primary['metric']} ({primary['type']})",
                            "severity": primary.get("severity", "HIGH"),
                            "metric_name": primary["metric"],
                            "current_value": primary["value"],
                            "baseline_value": primary.get("baseline_value"),
                            "anomaly_score": primary.get("anomaly_score"),
                            "z_score": primary.get("z_score"),
                            "source": snapshot["source"]
                        }
                        with SessionLocal() as db:
                            corr = self.correlator.correlate_alert(alert_payload, db)

                        if corr["action"] == "CREATED_NEW_INCIDENT":
                            await ws_hub.broadcast("new_incident", {
                                "incident_id": corr["incident_id"],
                                "title": corr["incident_title"],
                                "severity": corr["severity"]
                            })
                            asyncio.create_task(
                                orchestrator.run_investigation_and_persist(
                                    corr["incident_id"],
                                    seed_anomalies=detected_anomalies
                                )
                            )

                # Every 3rd cycle (~15s): probe monitored HTTP endpoints & refresh host node heartbeat
                if self._cycle_count % 3 == 0:
                    await self._probe_endpoints_and_sync_nodes(host_name, snapshot)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in continuous monitoring cycle: {e}")

            await asyncio.sleep(settings.MONITOR_INTERVAL_SECONDS)

    async def _probe_endpoints_and_sync_nodes(self, host_name: str, snapshot: dict):
        with SessionLocal() as db:
            host_node = db.query(InfrastructureNode).filter(InfrastructureNode.name == host_name).first()
            if host_node:
                host_node.status = "ONLINE"
                host_node.last_seen = datetime.now(timezone.utc)
                host_node.metadata_json = {
                    **(host_node.metadata_json or {}),
                    "cpu_percent": snapshot["cpu"],
                    "memory_percent": snapshot["memory"],
                    "disk_percent": snapshot["disk"]
                }

            endpoints = db.query(MonitoredEndpoint).all()
            for ep in endpoints:
                probe = await telemetry_collector.blackbox_prober.probe_http(ep.url, timeout=3.0)
                ep.last_status_code = probe.get("status_code")
                ep.last_latency_ms = probe.get("latency_ms")
                ep.ssl_days_remaining = probe.get("ssl_days_remaining")
                ep.dns_resolved = probe.get("dns_resolved", True)
                ep.is_healthy = probe.get("is_healthy", False)
                ep.error_message = probe.get("error_message")
                ep.last_checked = datetime.now(timezone.utc)
            db.commit()


monitor_loop = ContinuousMonitorLoop()
