"""Pre-flight TCP port conflict check for RIO / NEXUS AI."""
import argparse
import socket
import sys


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Check whether target RIO ports are free")
    parser.add_argument("--port", type=int, action="append", default=[], help="Port(s) to check")
    args = parser.parse_args()
    ports = args.port or [8888, 3000]

    conflicts = [p for p in ports if is_port_in_use(p)]
    if conflicts:
        print(f"[RIO Port Check] WARNING: Port(s) already in use: {conflicts}")
        print("[RIO Port Check] Hint: Ensure bulk_certificate_api stays on 8000, and free 8888/3000 or set PORT=<free_port> in .env.")
        return 1
    print(f"[RIO Port Check] OK: Port(s) {ports} are available.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
