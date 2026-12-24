import platform
import re
import socket
import subprocess
import time
import logging
import psutil
from typing import Dict, Any, List, Optional

logger = logging.getLogger("nexus.integrations.network")


class NetworkIntelligenceMonitor:
    """
    Real network diagnostics using OS-native free tools and Python sockets:
    - ICMP ping (latency ms & packet loss %)
    - DNS resolution timing
    - TCP port connectivity latency
    - Traceroute / tracert path inspection
    - Local OS network interface status & counters via psutil
    """

    def get_interfaces(self) -> List[Dict[str, Any]]:
        """Inspect real OS network interfaces, link status, speed, and traffic counters."""
        stats = psutil.net_if_stats()
        io_counters = psutil.net_io_counters(pernic=True)
        addrs = psutil.net_if_addrs()

        results = []
        for nic, st in stats.items():
            io = io_counters.get(nic)
            ipv4 = next((a.address for a in addrs.get(nic, []) if a.family == socket.AF_INET), None)
            results.append({
                "interface": nic,
                "is_up": st.isup,
                "speed_mbps": st.speed,
                "mtu": st.mtu,
                "ipv4": ipv4,
                "bytes_sent_mb": round(io.bytes_sent / (1024 * 1024), 2) if io else 0.0,
                "bytes_recv_mb": round(io.bytes_recv / (1024 * 1024), 2) if io else 0.0,
                "errin": io.errin if io else 0,
                "errout": io.errout if io else 0,
                "dropin": io.dropin if io else 0,
                "dropout": io.dropout if io else 0
            })
        return results

    def ping_host(self, target_host: str, count: int = 3) -> Dict[str, Any]:
        """Execute real ICMP ping and parse latency & packet loss percentage."""
        # Sanitize target_host strictly (alphanumeric, dots, hyphens, colons only)
        if not re.match(r"^[a-zA-Z0-9\.\-:]+$", target_host):
            return {"target": target_host, "reachable": False, "error": "Invalid hostname/IP format"}

        is_win = platform.system() == "Windows"
        cmd = ["ping", "-n", str(count), "-w", "2000", target_host] if is_win else ["ping", "-c", str(count), "-W", "2", target_host]

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            out = proc.stdout + "\n" + proc.stderr

            # Parse packet loss
            loss_match = re.search(r"(\d+(?:\.\d+)?)%\s*(?:packet\s*)?loss", out, re.IGNORECASE)
            packet_loss = float(loss_match.group(1)) if loss_match else (0.0 if proc.returncode == 0 else 100.0)

            # Parse avg RTT
            avg_ms = None
            if is_win:
                m_avg = re.search(r"Average\s*=\s*(\d+)\s*ms", out, re.IGNORECASE)
                if m_avg:
                    avg_ms = float(m_avg.group(1))
            else:
                m_avg = re.search(r"min/avg/max(?:/\w+)?\s*=\s*[\d.]+/([\d.]+)/", out)
                if m_avg:
                    avg_ms = float(m_avg.group(1))

            return {
                "target": target_host,
                "reachable": proc.returncode == 0 and packet_loss < 100.0,
                "packet_loss_pct": packet_loss,
                "avg_latency_ms": avg_ms,
                "raw_summary": out.strip().splitlines()[-1] if out.strip() else ""
            }
        except Exception as e:
            return {"target": target_host, "reachable": False, "packet_loss_pct": 100.0, "error": str(e)}

    def check_dns_and_tcp(self, host: str, port: int = 80, timeout: float = 3.0) -> Dict[str, Any]:
        """Measure real DNS lookup duration and TCP handshake latency."""
        t0 = time.time()
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            dns_ms = round((time.time() - t0) * 1000.0, 2)
            resolved_ip = infos[0][4][0] if infos else None
        except Exception as e:
            return {
                "host": host,
                "port": port,
                "dns_resolved": False,
                "tcp_connected": False,
                "error": f"DNS resolution failed: {e}"
            }

        t1 = time.time()
        try:
            with socket.create_connection((host, port), timeout=timeout):
                tcp_ms = round((time.time() - t1) * 1000.0, 2)
                return {
                    "host": host,
                    "port": port,
                    "resolved_ip": resolved_ip,
                    "dns_resolved": True,
                    "dns_latency_ms": dns_ms,
                    "tcp_connected": True,
                    "tcp_latency_ms": tcp_ms
                }
        except Exception as e:
            return {
                "host": host,
                "port": port,
                "resolved_ip": resolved_ip,
                "dns_resolved": True,
                "dns_latency_ms": dns_ms,
                "tcp_connected": False,
                "error": f"TCP connect failed: {e}"
            }

    def traceroute(self, target_host: str, max_hops: int = 10) -> Dict[str, Any]:
        """Execute OS traceroute / tracert safely with strict hostname validation."""
        if not re.match(r"^[a-zA-Z0-9\.\-:]+$", target_host):
            return {"target": target_host, "hops": [], "error": "Invalid hostname/IP"}

        is_win = platform.system() == "Windows"
        cmd = ["tracert", "-d", "-h", str(max_hops), "-w", "1000", target_host] if is_win else ["traceroute", "-n", "-m", str(max_hops), "-w", "1", target_host]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
            lines = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
            return {"target": target_host, "hops": lines[:max_hops + 3], "exit_code": proc.returncode}
        except Exception as e:
            return {"target": target_host, "hops": [], "error": str(e)}


network_monitor = NetworkIntelligenceMonitor()
