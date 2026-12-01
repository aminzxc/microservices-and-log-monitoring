#!/usr/bin/env python3
"""Initialize Telegraf and Alloy for this Ubuntu Docker host."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import socket
import stat
from urllib.parse import urlsplit, urlunsplit


def loki_url(value):
    if any(c.isspace() or c in "\"'#$\\" for c in value):
        raise ValueError("Use an HTTP(S) Loki URL without credentials or interpolation")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment
            or parsed.path.rstrip("/") not in {"", "/loki/api/v1/push"}):
        raise ValueError("Use http://CENTRAL_IP:3100 or its complete /loki/api/v1/push endpoint")
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError("Invalid Loki port")
    return urlunsplit((parsed.scheme, parsed.netloc, "/loki/api/v1/push", "", ""))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--central-ip", required=True, help="Central Prometheus LAN source IP")
    parser.add_argument("--bind-ip", required=True, help="This server's LAN IP")
    parser.add_argument("--docker-socket", default=os.getenv("DOCKER_SOCKET", "/var/run/docker.sock"))
    parser.add_argument("--loki-url", help="Defaults to http://CENTRAL_IP:3100/loki/api/v1/push")
    args = parser.parse_args()
    path = Path(__file__).resolve().parent / ".env"
    if path.exists():
        parser.exit(0, ".env already exists; it was not changed.\n")
    try:
        central, address = ipaddress.ip_address(args.central_ip), ipaddress.ip_address(args.bind_ip)
        if any(ip.is_unspecified or ip.is_multicast or ip.is_loopback or ip.is_link_local for ip in [central, address]):
            raise ValueError("Use specific LAN IP addresses")
        central_url_host = f"[{central}]" if central.version == 6 else str(central)
        endpoint = loki_url(args.loki_url or f"http://{central_url_host}:3100")
        hostname = socket.gethostname().lower()
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9_.-]{0,251}[a-z0-9])?", hostname):
            raise ValueError("Hostname contains unsupported characters")
        socket_path = str(Path(args.docker_socket).resolve())
        if any(char in socket_path for char in ["'", "\n", "\r", "$"]):
            raise ValueError("Unsupported character in Docker socket path")
        info = os.stat(socket_path)
        if not stat.S_ISSOCK(info.st_mode):
            raise ValueError("The Docker path is not a Unix socket")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    values = {"MONITOR_HOST": hostname, "AGENT_BIND_IP": str(address), "AGENT_PORT": "9273",
              "CENTRAL_CIDR": f"{central}/{central.max_prefixlen}",
              "DOCKER_SOCKET": f"'{socket_path}'", "DOCKER_GID": str(info.st_gid),
              "LOKI_URL": endpoint, "COMPOSE_FILE": "compose.yaml"}
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        parser.exit(0, ".env already exists; it was not changed.\n")
    with os.fdopen(fd, "w") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in values.items()))
    print(f"Hostname: {hostname}")
    print("Next on this server: docker compose up -d")
    print(f"Then register on the central server: python3 hosts.py add {hostname} {address}")


if __name__ == "__main__":
    main()
