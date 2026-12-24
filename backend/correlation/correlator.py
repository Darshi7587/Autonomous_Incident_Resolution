import logging
import uuid
from typing import Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from backend.database.models import Alert, Incident, IncidentEvent, ServiceDependency

logger = logging.getLogger("nexus.correlation")

OPEN_STATUSES = ("NEW", "INVESTIGATING", "RCA_COMPLETED", "AWAITING_APPROVAL", "REMEDIATING", "VERIFYING")


class IncidentCorrelator:
    """
    Intelligent Alert Correlation and Incident Synthesis Engine.
    Correlates and deduplicates alerts across:
    1. Existing open/unresolved incidents on the same target resource (prevents incident storms).
    2. Topological dependency traversal (upstream/downstream cascading failures within correlation window).
    """
    def __init__(self, correlation_window_seconds: int = 300):
        self.correlation_window_seconds = correlation_window_seconds

    def correlate_alert(self, alert_data: Dict[str, Any], session: Session) -> Dict[str, Any]:
        """
        Process a newly detected anomaly or probe failure.
        Attaches to an existing open incident if one exists for the resource/dependency chain,
        or initializes a new correlated incident.
        """
        now = datetime.now(timezone.utc)
        cutoff_time = now - timedelta(seconds=self.correlation_window_seconds)
        target_service = alert_data.get("service") or alert_data.get("resource", "cluster")
        metric_name = alert_data.get("metric_name", "unknown_metric")

        # 1. Fetch ALL currently open/unresolved incidents (dedup against ongoing incidents)
        open_incidents = session.query(Incident).filter(
            Incident.status.in_(OPEN_STATUSES)
        ).order_by(Incident.detection_time.desc()).all()

        # 2. Build topological neighbors from ServiceDependency
        dependencies = session.query(ServiceDependency).all()
        related_services = {target_service}
        for dep in dependencies:
            if dep.upstream_service == target_service:
                related_services.add(dep.downstream_service)
            elif dep.downstream_service == target_service:
                related_services.add(dep.upstream_service)

        correlated_incident = None
        for inc in open_incidents:
            inc_resources = set(inc.affected_resources or [])
            # Same resource open anytime -> deduplicate into existing open incident
            if target_service in inc_resources:
                correlated_incident = inc
                break
            # Dependency-chain neighbor open within sliding correlation window -> correlate cascade
            det_time = inc.detection_time
            if det_time and det_time.tzinfo is None:
                det_time = det_time.replace(tzinfo=timezone.utc)
            if det_time and det_time >= cutoff_time and inc_resources.intersection(related_services):
                correlated_incident = inc
                break

        # 3. Attach to existing open incident
        if correlated_incident:
            # Avoid duplicate identical alert spam within 60 seconds
            recent_same_metric = session.query(Alert).filter(
                Alert.incident_id == correlated_incident.id,
                Alert.metric_name == metric_name,
                Alert.timestamp >= now - timedelta(seconds=60)
            ).first()
            if recent_same_metric:
                return {
                    "action": "DEDUPLICATED_OPEN_INCIDENT",
                    "incident_id": correlated_incident.id,
                    "incident_title": correlated_incident.title,
                    "severity": correlated_incident.severity,
                    "affected_resources": correlated_incident.affected_resources
                }

            alert = Alert(
                fingerprint=alert_data.get("fingerprint", str(uuid.uuid4())),
                incident_id=correlated_incident.id,
                title=alert_data.get("title", f"Anomaly detected on {target_service}"),
                severity=alert_data.get("severity", "WARNING"),
                metric_name=metric_name,
                current_value=float(alert_data.get("current_value", 0.0)),
                baseline_value=float(alert_data.get("baseline_value", 0.0)) if alert_data.get("baseline_value") is not None else None,
                anomaly_score=float(alert_data.get("anomaly_score", 0.0)) if alert_data.get("anomaly_score") is not None else None,
                source=alert_data.get("source", "MonitorLoop"),
                status="CORRELATED"
            )
            session.add(alert)

            current_resources = list(correlated_incident.affected_resources or [])
            if target_service not in current_resources:
                current_resources.append(target_service)
                correlated_incident.affected_resources = current_resources

            if alert_data.get("severity") == "CRITICAL" and correlated_incident.severity != "CRITICAL":
                correlated_incident.severity = "CRITICAL"
                correlated_incident.priority = "P1"

            session.add(IncidentEvent(
                incident_id=correlated_incident.id,
                event_type="CORRELATED_ALERT_ATTACHED",
                message=f"Correlated alert '{alert.title}' to open incident ({target_service}).",
                agent_name="Incident Correlation Agent",
                payload_json={"alert_id": alert.id, "metric": metric_name, "value": alert.current_value}
            ))
            session.commit()
            session.refresh(correlated_incident)

            return {
                "action": "ATTACHED_TO_EXISTING_INCIDENT",
                "incident_id": correlated_incident.id,
                "incident_title": correlated_incident.title,
                "severity": correlated_incident.severity,
                "affected_resources": correlated_incident.affected_resources
            }

        # 4. Create new correlated incident
        new_incident_id = str(uuid.uuid4())
        severity = alert_data.get("severity", "MEDIUM")
        priority = "P1" if severity == "CRITICAL" else ("P2" if severity in ("HIGH", "WARNING") else "P3")

        title = alert_data.get("title") or f"Anomaly Detected: {metric_name} on {target_service}"
        desc = (
            f"Telemetry deviation detected on {target_service}. "
            f"Metric: {metric_name} observed={alert_data.get('current_value')} "
            f"(baseline={alert_data.get('baseline_value', 'N/A')}, z={alert_data.get('z_score', 'N/A')})."
        )

        new_incident = Incident(
            id=new_incident_id,
            title=title,
            description=desc,
            severity=severity,
            priority=priority,
            status="NEW",
            source=alert_data.get("source", "Statistical Anomaly Detector"),
            affected_resources=[target_service],
            detection_time=now,
            first_alert_time=now,
            assigned_agent="Incident Correlation Agent"
        )
        session.add(new_incident)

        alert = Alert(
            id=str(uuid.uuid4()),
            fingerprint=alert_data.get("fingerprint", str(uuid.uuid4())),
            incident_id=new_incident_id,
            title=title,
            severity=severity,
            metric_name=metric_name,
            current_value=float(alert_data.get("current_value", 0.0)),
            baseline_value=float(alert_data.get("baseline_value", 0.0)) if alert_data.get("baseline_value") is not None else None,
            anomaly_score=float(alert_data.get("anomaly_score", 0.0)) if alert_data.get("anomaly_score") is not None else None,
            source=alert_data.get("source", "MonitorLoop"),
            status="ACTIVE"
        )
        session.add(alert)

        session.add(IncidentEvent(
            incident_id=new_incident_id,
            event_type="INCIDENT_INITIALIZED",
            message=f"Incident synthesized from {metric_name} anomaly on {target_service}.",
            agent_name="Incident Correlation Agent",
            payload_json={"initial_alert": alert.title, "resources": [target_service]}
        ))

        session.commit()
        session.refresh(new_incident)

        return {
            "action": "CREATED_NEW_INCIDENT",
            "incident_id": new_incident.id,
            "incident_title": new_incident.title,
            "severity": new_incident.severity,
            "affected_resources": new_incident.affected_resources
        }
