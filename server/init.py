#!/usr/bin/env python3
"""Initialize central Prometheus, Grafana and Loki without overwriting .env."""
import argparse
import ipaddress
import os
from pathlib import Path
import secrets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind-ip", required=True, help="Central server's LAN IP")
    args = parser.parse_args()
    try:
        address = ipaddress.ip_address(args.bind_ip)
        if address.is_unspecified or address.is_multicast or address.is_loopback or address.is_link_local:
            raise ValueError("Use a specific LAN IP reachable from the agents")
    except ValueError as exc:
        parser.error(str(exc))
    path = Path(__file__).resolve().parent / ".env"
    values = {"GRAFANA_BIND_IP": str(address), "GRAFANA_PORT": "3000",
              "GRAFANA_ADMIN_USER": "admin", "GRAFANA_ADMIN_PASSWORD": secrets.token_hex(24),
              "LOKI_BIND_IP": str(address), "LOKI_PORT": "3100", "LOKI_RETENTION_PERIOD": "360h",
              "COMPOSE_FILE": "compose.yaml"}
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        parser.exit(0, ".env already exists; it was not changed.\n")
    with os.fdopen(fd, "w") as stream:
        stream.write("".join(f"{key}={value}\n" for key, value in values.items()))
    print("Created .env. The Grafana admin password is stored there.")
    print("Next: docker compose up -d")


if __name__ == "__main__":
    main()
