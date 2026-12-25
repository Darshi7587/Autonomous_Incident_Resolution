import os
import time
import socket
import sqlite3
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.integrations.databases")


class DatabaseMonitor:
    """
    Real read-only database & storage health monitor supporting:
    - SQLite (native)
    - PostgreSQL (via psycopg2 if installed, plus TCP latency)
    - Redis (native RESP protocol over TCP socket - zero extra deps)
    - MySQL / MariaDB (via pymysql if installed, plus TCP latency)
    - MongoDB (via pymongo if installed, plus TCP latency)
    Never exposes or logs database passwords.
    """

    def probe_target(
        self,
        db_type: str,
        host: str = "127.0.0.1",
        port: Optional[int] = None,
        db_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        file_path: Optional[str] = None
    ) -> Dict[str, Any]:
        dtype = db_type.lower().strip()
        if dtype == "sqlite":
            return self._probe_sqlite(file_path or db_name or "./data/nexus_ai.db")
        if dtype == "redis":
            return self._probe_redis(host, port or 6379, password)
        if dtype in ("postgresql", "postgres"):
            return self._probe_postgres(host, port or 5432, db_name or "postgres", username, password)
        if dtype in ("mysql", "mariadb"):
            return self._probe_mysql(host, port or 3306, db_name, username, password)
        if dtype == "mongodb":
            return self._probe_mongodb(host, port or 27017, db_name, username, password)
        if dtype in ("mssql", "sqlserver"):
            return self._probe_mssql(host, port or 1433, db_name or "master", username, password)
        return {"available": False, "status": "UNSUPPORTED_TYPE", "error": f"Unknown db_type '{db_type}'"}

    def _probe_sqlite(self, path: str) -> Dict[str, Any]:
        t0 = time.time()
        abs_path = os.path.abspath(path)
        if not os.path.exists(abs_path):
            return {"available": False, "status": "FILE_NOT_FOUND", "latency_ms": 0.0, "error": f"Path missing: {abs_path}"}
        try:
            conn = sqlite3.connect(f"file:{abs_path}?mode=ro", uri=True, timeout=3.0)
            cur = conn.cursor()
            cur.execute("SELECT 1")
            page_count = cur.execute("PRAGMA page_count").fetchone()[0]
            page_size = cur.execute("PRAGMA page_size").fetchone()[0]
            conn.close()
            latency_ms = round((time.time() - t0) * 1000.0, 2)
            size_mb = round((page_count * page_size) / (1024.0 * 1024.0), 3)
            return {
                "available": True,
                "status": "HEALTHY",
                "latency_ms": latency_ms,
                "storage_mb": size_mb,
                "active_connections": 1,
                "max_connections": 1,
                "pool_utilization_pct": 0.0,
                "details": {"engine": "SQLite", "path": abs_path}
            }
        except Exception as e:
            return {"available": False, "status": "ERROR", "latency_ms": round((time.time() - t0) * 1000.0, 2), "error": str(e)}

    def _probe_redis(self, host: str, port: int, password: Optional[str] = None) -> Dict[str, Any]:
        t0 = time.time()
        try:
            with socket.create_connection((host, port), timeout=3.0) as sock:
                if password:
                    sock.sendall(f"*2\r\n$4\r\nAUTH\r\n${len(password)}\r\n{password}\r\n".encode())
                    auth_resp = sock.recv(1024).decode(errors="replace")
                    if not auth_resp.startswith("+OK"):
                        return {"available": False, "status": "AUTH_FAILED", "latency_ms": round((time.time() - t0) * 1000, 2), "error": "Redis AUTH failed"}
                sock.sendall(b"*1\r\n$4\r\nPING\r\n")
                pong = sock.recv(1024).decode(errors="replace")
                latency_ms = round((time.time() - t0) * 1000.0, 2)
                if "+PONG" not in pong:
                    return {"available": False, "status": "UNHEALTHY", "latency_ms": latency_ms, "error": pong.strip()}

                # Fetch INFO stats
                sock.sendall(b"*1\r\n$4\r\nINFO\r\n")
                info_raw = b""
                sock.settimeout(1.0)
                while True:
                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        info_raw += chunk
                        if len(chunk) < 4096:
                            break
                    except socket.timeout:
                        break
                info_text = info_raw.decode(errors="replace")
                info_map = {}
                for line in info_text.splitlines():
                    if ":" in line and not line.startswith("#"):
                        k, v = line.split(":", 1)
                        info_map[k.strip()] = v.strip()

                used_mem_bytes = float(info_map.get("used_memory", 0))
                connected_clients = int(info_map.get("connected_clients", 0))
                maxclients = int(info_map.get("maxclients", 10000) or 10000)
                return {
                    "available": True,
                    "status": "HEALTHY",
                    "latency_ms": latency_ms,
                    "storage_mb": round(used_mem_bytes / (1024 * 1024), 3),
                    "active_connections": connected_clients,
                    "max_connections": maxclients,
                    "pool_utilization_pct": round((connected_clients / maxclients) * 100.0, 2),
                    "details": {
                        "engine": "Redis",
                        "version": info_map.get("redis_version"),
                        "role": info_map.get("role", "master")
                    }
                }
        except Exception as e:
            return {"available": False, "status": "UNREACHABLE", "latency_ms": round((time.time() - t0) * 1000.0, 2), "error": str(e)}

    def _probe_postgres(self, host: str, port: int, db_name: str, username: Optional[str], password: Optional[str]) -> Dict[str, Any]:
        t0 = time.time()
        try:
            import psycopg2
            conn = psycopg2.connect(
                host=host, port=port, dbname=db_name,
                user=username, password=password, connect_timeout=3
            )
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = %s", (db_name,))
            active_conns = int(cur.fetchone()[0])
            cur.execute("SHOW max_connections")
            max_conns = int(cur.fetchone()[0])
            cur.execute("SELECT pg_database_size(%s)", (db_name,))
            size_bytes = float(cur.fetchone()[0])
            cur.execute("SELECT count(*) FROM pg_stat_activity WHERE state = 'active' AND now() - query_start > interval '2 seconds'")
            slow_queries = int(cur.fetchone()[0])
            conn.close()
            latency_ms = round((time.time() - t0) * 1000.0, 2)
            pool_pct = round((active_conns / max(1, max_conns)) * 100.0, 2)
            return {
                "available": True,
                "status": "DEGRADED" if pool_pct > 85 or slow_queries > 5 else "HEALTHY",
                "latency_ms": latency_ms,
                "storage_mb": round(size_bytes / (1024 * 1024), 2),
                "active_connections": active_conns,
                "max_connections": max_conns,
                "pool_utilization_pct": pool_pct,
                "details": {"engine": "PostgreSQL", "slow_queries": slow_queries}
            }
        except ImportError:
            return self._probe_tcp_fallback("PostgreSQL", host, port, t0, "psycopg2 not installed; TCP reachability checked")
        except Exception as e:
            return {"available": False, "status": "UNREACHABLE", "latency_ms": round((time.time() - t0) * 1000.0, 2), "error": str(e)}

    def _probe_mysql(self, host: str, port: int, db_name: Optional[str], username: Optional[str], password: Optional[str]) -> Dict[str, Any]:
        t0 = time.time()
        try:
            import pymysql
            conn = pymysql.connect(host=host, port=port, user=username, password=password, database=db_name, connect_timeout=3)
            with conn.cursor() as cur:
                cur.execute("SHOW STATUS LIKE 'Threads_connected'")
                row = cur.fetchone()
                conns = int(row[1]) if row else 0
            conn.close()
            return {
                "available": True,
                "status": "HEALTHY",
                "latency_ms": round((time.time() - t0) * 1000.0, 2),
                "active_connections": conns,
                "details": {"engine": "MySQL/MariaDB"}
            }
        except ImportError:
            return self._probe_tcp_fallback("MySQL/MariaDB", host, port, t0, "pymysql not installed; TCP reachability checked")
        except Exception as e:
            return {"available": False, "status": "UNREACHABLE", "latency_ms": round((time.time() - t0) * 1000.0, 2), "error": str(e)}

    def _probe_mongodb(self, host: str, port: int, db_name: Optional[str], username: Optional[str], password: Optional[str]) -> Dict[str, Any]:
        t0 = time.time()
        try:
            from pymongo import MongoClient
            client = MongoClient(host=host, port=port, username=username, password=password, serverSelectionTimeoutMS=3000)
            info = client.admin.command("ping")
            client.close()
            return {
                "available": bool(info.get("ok")),
                "status": "HEALTHY" if info.get("ok") else "UNHEALTHY",
                "latency_ms": round((time.time() - t0) * 1000.0, 2),
                "details": {"engine": "MongoDB"}
            }
        except ImportError:
            return self._probe_tcp_fallback("MongoDB", host, port, t0, "pymongo not installed; TCP reachability checked")
        except Exception as e:
            return {"available": False, "status": "UNREACHABLE", "latency_ms": round((time.time() - t0) * 1000.0, 2), "error": str(e)}

    def _probe_mssql(self, host: str, port: int, db_name: str, username: Optional[str], password: Optional[str]) -> Dict[str, Any]:
        t0 = time.time()
        try:
            import pymssql
            conn = pymssql.connect(server=host, port=port, user=username, password=password, database=db_name, timeout=3, login_timeout=3)
            cur = conn.cursor()
            cur.execute("SELECT 1")
            conn.close()
            return {
                "available": True,
                "status": "HEALTHY",
                "latency_ms": round((time.time() - t0) * 1000.0, 2),
                "details": {"engine": "Microsoft SQL Server"}
            }
        except ImportError:
            return self._probe_tcp_fallback("Microsoft SQL Server", host, port, t0, "pymssql not installed; TCP reachability checked")
        except Exception as e:
            return {"available": False, "status": "UNREACHABLE", "latency_ms": round((time.time() - t0) * 1000.0, 2), "error": str(e)}

    @staticmethod
    def _probe_tcp_fallback(engine: str, host: str, port: int, t0: float, note: str) -> Dict[str, Any]:
        try:
            with socket.create_connection((host, port), timeout=3.0):
                return {
                    "available": True,
                    "status": "TCP_REACHABLE",
                    "latency_ms": round((time.time() - t0) * 1000.0, 2),
                    "details": {"engine": engine, "note": note}
                }
        except Exception as e:
            return {
                "available": False,
                "status": "UNREACHABLE",
                "latency_ms": round((time.time() - t0) * 1000.0, 2),
                "error": str(e)
            }


db_monitor = DatabaseMonitor()
