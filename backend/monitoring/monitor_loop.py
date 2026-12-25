import os
import asyncio
import logging
import socket
import time
from datetime import datetime, timezone, timedelta
from backend.core.config import settings
from backend.core.telemetry import live_telemetry_store
from backend.core.event_bus import event_bus
from backend.monitoring.collector import telemetry_collector
from backend.monitoring.process_monitor import process_monitor
from backend.integrations.databases.monitor import db_monitor
from backend.correlation.correlator import IncidentCorrelator
from backend.detection.changepoint import ChangePointAndTrendAnalyzer
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode, MonitoredEndpoint, NodeMetricsSnapshot, DatabaseTarget
from backend.api.websocket_hub import ws_hub

logger = logging.getLogger("nexus.monitoring.loop")


class ContinuousMonitorLoop:
    """
    Continuous background observability & statistical anomaly detection engine.
    Polls real host, Prometheus, Docker, OTel, and Blackbox endpoint telemetry,
    flushes trace spans to SQL, evaluates dynamic IQR/MAD baselines and Isolation Forest vectors,
    correlates & deduplicates alerts, and triggers the LangGraph cognitive pipeline.
    """
    def __init__(self):
        self._running = False
        self._task = None
        self.correlator = IncidentCorrelator(correlation_window_seconds=300)
        self.changepoint_analyzer = ChangePointAndTrendAnalyzer()
        self._last_trigger_ts: dict = {}
        self._cooldown_seconds = 120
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
        from backend.workflows.orchestrator import get_orchestrator
        host_name = socket.gethostname()
        while self._running:
            try:
                self._cycle_count += 1
                orchestrator = get_orchestrator()
                snapshot = await telemetry_collector.collect_snapshot()

                # Persist captured OTel HTTP spans into trace_spans table off event loop
                def _flush_spans():
                    with SessionLocal() as db:
                        live_telemetry_store.flush_spans_to_db(db)
                await asyncio.to_thread(_flush_spans)

                # Collect live host OS processes & check watched apps every 4th cycle (~20s) to keep GIL/event-loop responsive
                if self._cycle_count == 1 or self._cycle_count % 4 == 0:
                    await asyncio.to_thread(process_monitor.collect_local_processes, 500, 15.0)
                    crashed_apps = await asyncio.to_thread(process_monitor.check_watched_applications, host_name)
                    for app_c in crashed_apps:
                        await self._handle_anomalies(
                            target=app_c["process_name"],
                            snapshot={"source": "ProcessMonitor"},
                            detected_anomalies=[{
                                "type": "APPLICATION_PROCESS_CRASHED",
                                "metric": "process_liveness",
                                "value": 0.0,
                                "baseline_value": 1.0,
                                "severity": "CRITICAL"
                            }],
                            orchestrator=orchestrator
                        )

                # Broadcast real telemetry tick to connected WebSocket clients and EventBus
                await event_bus.publish("telemetry_tick", {
                    "host": host_name,
                    "cpu": snapshot["cpu"],
                    "memory": snapshot["memory"],
                    "disk": snapshot["disk"],
                    "source": snapshot["source"]
                }, source="monitor_loop")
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

                # Evaluate Contamination-Free Dynamic Statistical Baselines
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
                    cp = self.changepoint_analyzer.evaluate(metric_name, float(val))
                    if res.get("is_anomalous"):
                        detected_anomalies.append({
                            "type": "STATISTICAL_BASELINE_DEVIATION",
                            "metric": metric_name,
                            "value": float(val),
                            "baseline_value": res.get("median"),
                            "z_score": res.get("z_score"),
                            "trend_slope": cp.get("trend_slope"),
                            "forecast_next": cp.get("forecast_next"),
                            "severity": res.get("severity", "WARNING")
                        })
                    elif cp.get("change_point_detected"):
                        detected_anomalies.append({
                            "type": "CUSUM_CHANGE_POINT",
                            "metric": metric_name,
                            "value": float(val),
                            "baseline_value": cp.get("forecast_next"),
                            "trend_slope": cp.get("trend_slope"),
                            "severity": "MEDIUM"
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
                        "top_contributing_features": ml_res.get("top_contributing_features", []),
                        "severity": "HIGH" if ml_res.get("anomaly_score", 0) > 0.78 else "MEDIUM"
                    })

                if detected_anomalies:
                    await self._handle_anomalies(host_name, snapshot, detected_anomalies, orchestrator)

                # Every 3rd cycle (~15s): probe monitored HTTP endpoints, sync host & detect offline remote nodes
                if self._cycle_count % 3 == 0:
                    await self._probe_endpoints_and_sync_nodes(host_name, snapshot, orchestrator)

                # Every 12th cycle (~60s): persist top process samples & refresh OS services list off event loop
                if self._cycle_count % 12 == 0:
                    await asyncio.to_thread(process_monitor.collect_local_services, 40)
                    await asyncio.to_thread(process_monitor.persist_top_process_samples, host_name, 8)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in continuous monitoring cycle: {e}")

            await asyncio.sleep(settings.MONITOR_INTERVAL_SECONDS)

    async def _handle_anomalies(self, target: str, snapshot: dict, detected_anomalies: list, orchestrator):
        now_ts = time.time()
        primary = detected_anomalies[0]
        dedup_key = f"{target}:{primary['metric']}"
        if now_ts - self._last_trigger_ts.get(dedup_key, 0) < self._cooldown_seconds:
            return
        self._last_trigger_ts[dedup_key] = now_ts

        alert_payload = {
            "service": target,
            "title": f"Anomaly Detected: {primary['metric']} ({primary['type']})",
            "severity": primary.get("severity", "HIGH"),
            "metric_name": primary["metric"],
            "current_value": primary["value"],
            "baseline_value": primary.get("baseline_value"),
            "anomaly_score": primary.get("anomaly_score"),
            "z_score": primary.get("z_score"),
            "source": snapshot.get("source", "MonitorLoop")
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

    async def _probe_endpoints_and_sync_nodes(self, host_name: str, snapshot: dict, orchestrator):
        failed_probes = []
        offline_nodes = []
        failed_dbs = []
        now = datetime.now(timezone.utc)
        hb_cutoff = now - timedelta(seconds=settings.NODE_HEARTBEAT_TIMEOUT_SECONDS)

        # Phase 1: Snapshot endpoints & DB specs quickly (NO network awaits inside SQLite transaction!)
        with SessionLocal() as db:
            endpoint_specs = [(ep.id, ep.name, ep.url) for ep in db.query(MonitoredEndpoint).all()]
            db_specs = [
                (dbt.id, dbt.name, dbt.db_type, dbt.host, dbt.port, dbt.db_name, dbt.username, dbt.password_env_var, dbt.file_path)
                for dbt in db.query(DatabaseTarget).all()
            ]

        # Phase 2: Execute HTTP & database probes concurrently OUTSIDE DB lock
        async def _probe_ep(ep_id, ep_name, ep_url):
            probe = await telemetry_collector.blackbox_prober.probe_http(ep_url, timeout=3.0)
            return (ep_id, ep_name, ep_url, probe)

        async def _probe_db(spec):
            dbt_id, dbt_name, db_type, host, port, db_name, username, pwd_var, file_path = spec
            pwd = os.environ.get(pwd_var) if pwd_var else None
            d_res = await asyncio.to_thread(
                db_monitor.probe_target,
                db_type=db_type,
                host=host,
                port=port,
                db_name=db_name,
                username=username,
                password=pwd,
                file_path=file_path
            )
            return (dbt_id, dbt_name, db_type, d_res)

        ep_results = await asyncio.gather(*[_probe_ep(*sp) for sp in endpoint_specs], return_exceptions=True) if endpoint_specs else []
        db_results = await asyncio.gather(*[_probe_db(sp) for sp in db_specs], return_exceptions=True) if db_specs else []

        # Phase 3: Persist updated node, endpoint, and DB states in a sub-5ms SQLite transaction
        with SessionLocal() as db:
            host_node = db.query(InfrastructureNode).filter(InfrastructureNode.name == host_name).first()
            if host_node:
                host_node.status = "ONLINE"
                host_node.last_seen = now
                host_node.last_heartbeat = now
                host_node.metadata_json = {
                    **(host_node.metadata_json or {}),
                    "cpu_percent": snapshot["cpu"],
                    "memory_percent": snapshot["memory"],
                    "disk_percent": snapshot["disk"]
                }
            db.add(NodeMetricsSnapshot(
                node_name=host_name,
                cpu_pct=snapshot["cpu"],
                memory_pct=snapshot["memory"],
                disk_pct=snapshot["disk"],
                net_kbps=snapshot["net_rate_kbps"],
                process_count=snapshot.get("host_details", {}).get("process_count", 0),
                timestamp=now
            ))

            remote_nodes = db.query(InfrastructureNode).filter(InfrastructureNode.is_remote == True).all()
            for rn in remote_nodes:
                if rn.last_heartbeat:
                    hb = rn.last_heartbeat if rn.last_heartbeat.tzinfo else rn.last_heartbeat.replace(tzinfo=timezone.utc)
                    if hb < hb_cutoff and rn.status != "OFFLINE":
                        rn.status = "OFFLINE"
                        offline_nodes.append(rn.name)

            ep_by_id = {ep.id: ep for ep in db.query(MonitoredEndpoint).all()}
            for res in ep_results:
                if isinstance(res, Exception):
                    continue
                ep_id, ep_name, ep_url, probe = res
                ep = ep_by_id.get(ep_id)
                if not ep:
                    continue
                ep.last_status_code = probe.get("status_code")
                ep.last_latency_ms = probe.get("latency_ms")
                ep.ssl_days_remaining = probe.get("ssl_days_remaining")
                ep.dns_resolved = probe.get("dns_resolved", True)
                ep.is_healthy = probe.get("is_healthy", False)
                ep.error_message = probe.get("error_message")
                ep.last_checked = now
                if not ep.is_healthy:
                    failed_probes.append((ep_name, ep_url, ep.last_status_code, ep.error_message, ep.last_latency_ms))

            dbt_by_id = {dbt.id: dbt for dbt in db.query(DatabaseTarget).all()}
            for res in db_results:
                if isinstance(res, Exception):
                    continue
                dbt_id, dbt_name, db_type, d_res = res
                dbt = dbt_by_id.get(dbt_id)
                if not dbt:
                    continue
                dbt.status = d_res.get("status", "UNKNOWN")
                dbt.latency_ms = d_res.get("latency_ms")
                dbt.active_connections = d_res.get("active_connections")
                dbt.max_connections = d_res.get("max_connections")
                dbt.pool_utilization_pct = d_res.get("pool_utilization_pct")
                dbt.storage_mb = d_res.get("storage_mb")
                dbt.details_json = d_res.get("details") or ({"error": d_res.get("error")} if d_res.get("error") else {})
                dbt.last_checked = now
                if not d_res.get("available"):
                    failed_dbs.append((dbt_name, db_type, d_res.get("error", "Unavailable")))
            db.commit()

        for node_name in offline_nodes:
            await ws_hub.broadcast("node_status", {"node": node_name, "status": "OFFLINE"})
            await self._handle_anomalies(
                target=node_name,
                snapshot={"source": "HeartbeatMonitor"},
                detected_anomalies=[{
                    "type": "NODE_HEARTBEAT_LOST",
                    "metric": "node_heartbeat_liveness",
                    "value": 0.0,
                    "baseline_value": 1.0,
                    "severity": "CRITICAL"
                }],
                orchestrator=orchestrator
            )

        # Generate correlated incident if an external monitored endpoint failed health check
        for ep_name, ep_url, status_code, err_msg, lat_ms in failed_probes:
            await self._handle_anomalies(
                target=ep_name,
                snapshot={"source": "BlackboxProber"},
                detected_anomalies=[{
                    "type": "ENDPOINT_HEALTH_FAILURE",
                    "metric": "http_endpoint_availability",
                    "value": float(status_code or 0),
                    "baseline_value": 200.0,
                    "severity": "CRITICAL"
                }],
                orchestrator=orchestrator
            )

        for db_name, db_type, db_err in failed_dbs:
            await self._handle_anomalies(
                target=db_name,
                snapshot={"source": f"DatabaseMonitor:{db_type}"},
                detected_anomalies=[{
                    "type": "DATABASE_UNAVAILABLE",
                    "metric": "database_availability",
                    "value": 0.0,
                    "baseline_value": 1.0,
                    "severity": "CRITICAL"
                }],
                orchestrator=orchestrator
            )


monitor_loop = ContinuousMonitorLoop()
