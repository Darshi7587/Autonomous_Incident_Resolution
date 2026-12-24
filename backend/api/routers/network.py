from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import NetworkProbe
from backend.integrations.network.network_monitor import network_monitor

router = APIRouter(prefix="/network", tags=["Network Intelligence"])


@router.get("/interfaces")
def get_network_interfaces():
    """Retrieve live host network interfaces, link status, MTU, IPv4, and error/drop counters."""
    return network_monitor.get_interfaces()


@router.get("/probes")
def list_network_probes(db: Session = Depends(get_db)):
    """Retrieve saved node-to-target connectivity probes (latency, packet loss, DNS, TCP)."""
    rows = db.query(NetworkProbe).all()
    return [
        {
            "id": r.id,
            "target_host": r.target_host,
            "port": r.port,
            "reachable": r.reachable,
            "avg_latency_ms": r.avg_latency_ms,
            "packet_loss_pct": r.packet_loss_pct,
            "dns_resolved": r.dns_resolved,
            "tcp_connected": r.tcp_connected,
            "last_error": r.last_error,
            "last_checked": r.last_checked.isoformat() if r.last_checked else None
        }
        for r in rows
    ]


@router.post("/probe")
def run_network_probe(
    target_host: str = Body(..., embed=True),
    port: int = Body(default=80, embed=True),
    db: Session = Depends(get_db)
):
    """Execute real ICMP ping, DNS lookup, and TCP handshake probe against a target host/port."""
    ping_res = network_monitor.ping_host(target_host, count=2)
    dns_tcp = network_monitor.check_dns_and_tcp(target_host, port=port, timeout=3.0)

    row = db.query(NetworkProbe).filter(NetworkProbe.target_host == target_host).first()
    now = datetime.now(timezone.utc)
    if not row:
        row = NetworkProbe(target_host=target_host, port=port)
        db.add(row)

    row.port = port
    row.reachable = bool(ping_res.get("reachable") or dns_tcp.get("tcp_connected"))
    row.avg_latency_ms = ping_res.get("avg_latency_ms") or dns_tcp.get("tcp_latency_ms")
    row.packet_loss_pct = float(ping_res.get("packet_loss_pct", 0.0))
    row.dns_resolved = bool(dns_tcp.get("dns_resolved", False))
    row.tcp_connected = bool(dns_tcp.get("tcp_connected", False))
    row.last_error = dns_tcp.get("error") or ping_res.get("error")
    row.last_checked = now
    db.commit()
    db.refresh(row)

    return {
        "id": row.id,
        "target_host": row.target_host,
        "port": row.port,
        "ping": ping_res,
        "dns_tcp": dns_tcp,
        "reachable": row.reachable
    }


@router.post("/traceroute")
def run_traceroute(target_host: str = Body(..., embed=True)):
    """Run real OS traceroute / tracert path analysis."""
    return network_monitor.traceroute(target_host, max_hops=10)
