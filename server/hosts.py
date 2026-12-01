#!/usr/bin/env python3
"""Manage scrape targets and one fixed-host Grafana dashboard per hostname."""
import argparse
import copy
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parent
HOST_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9_.-]{0,251}[a-z0-9])?")


def host_name(value):
    value = value.lower()
    if not HOST_PATTERN.fullmatch(value):
        raise ValueError("Use a hostname containing letters, digits, dots, hyphens or underscores")
    return value


def endpoint(item):
    address = ipaddress.ip_address(item["address"])
    value = f"[{address}]" if address.version == 6 else str(address)
    return f"{value}:{item['port']}"


def uid(hostname):
    return "host-" + hashlib.sha256(hostname.encode()).hexdigest()[:24]


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".pending-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_inventory():
    path = ROOT / "hosts.json"
    inventory = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(inventory, dict):
        raise ValueError("hosts.json must contain a JSON object")
    endpoints = set()
    for name, item in inventory.items():
        if host_name(name) != name:
            raise ValueError("Hostnames in hosts.json must be lowercase")
        if set(item) != {"address", "port"}:
            raise ValueError(f"Invalid inventory fields for {name}")
        address = ipaddress.ip_address(item["address"])
        if address.is_unspecified or address.is_multicast:
            raise ValueError("Use a specific unicast agent IP")
        if type(item["port"]) is not int or not 1 <= item["port"] <= 65535:
            raise ValueError(f"Invalid port for {name}")
        target = endpoint(item)
        if target in endpoints:
            raise ValueError(f"Duplicate endpoint: {target}")
        endpoints.add(target)
    return inventory


def dashboard_for(template, hostname):
    def replace(value):
        if isinstance(value, str):
            return value.replace('docker_host=~"${host:regex}"', f'docker_host="{hostname}"')
        if isinstance(value, list):
            return [replace(item) for item in value]
        if isinstance(value, dict):
            return {key: replace(item) for key, item in value.items()}
        return value

    dashboard = replace(copy.deepcopy(template))
    dashboard["uid"] = uid(hostname)
    dashboard["title"] = f"Docker / {hostname}"
    dashboard["tags"] = ["docker-host", "docker", "compose", hostname]
    dashboard["editable"] = False
    dashboard["description"] = f"Docker Compose monitoring for {hostname}. All panels are fixed to this host."
    dashboard["templating"]["list"] = [v for v in dashboard["templating"]["list"] if v["name"] != "host"]
    dashboard["links"] = [{"title": "All servers", "type": "link", "url": "/d/docker-servers", "targetBlank": False}]
    return dashboard


def render(inventory):
    template = json.loads((ROOT / "templates/host-dashboard.json").read_text())
    directory = ROOT / "grafana/dashboards/hosts"
    wanted = set()
    for hostname in sorted(inventory):
        name = uid(hostname) + ".json"
        atomic_json(directory / name, dashboard_for(template, hostname))
        wanted.add(name)
    targets = [{"targets": [endpoint(item)], "labels": {"docker_host": hostname}}
               for hostname, item in sorted(inventory.items())]
    atomic_json(ROOT / "prometheus/targets/hosts.json", targets)
    for path in directory.glob("host-*.json"):
        if path.name not in wanted:
            path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ["add", "update"]:
        command = commands.add_parser(action)
        command.add_argument("hostname")
        command.add_argument("address", help="Agent's LAN IP address")
        command.add_argument("--port", type=int)
    commands.add_parser("remove").add_argument("hostname")
    commands.add_parser("list")
    commands.add_parser("render", help="Regenerate targets and dashboards after editing the template")
    args = parser.parse_args()
    try:
        with (ROOT / ".hosts.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            inventory = load_inventory()
            if args.action == "list":
                for hostname, item in sorted(inventory.items()):
                    print(f"{hostname}\t{endpoint(item)}\t/d/{uid(hostname)}")
                if not inventory:
                    print("No servers registered. Use: python3 hosts.py add HOSTNAME IP")
                return
            if args.action in ["add", "update", "remove"]:
                hostname = host_name(args.hostname)
            if args.action in ["add", "update"]:
                address = ipaddress.ip_address(args.address)
                if address.is_unspecified or address.is_multicast:
                    raise ValueError("Use a specific unicast agent IP")
                port = args.port if args.port is not None else inventory.get(hostname, {}).get("port", 9273)
                if not 1 <= port <= 65535:
                    raise ValueError("Port must be between 1 and 65535")
                item = {"address": str(address), "port": port}
                if args.action == "add" and hostname in inventory and inventory[hostname] != item:
                    raise ValueError(f"{hostname} already exists; use update to change its address")
                if args.action == "update" and hostname not in inventory:
                    raise ValueError(f"{hostname} is not registered; use add")
                for other, entry in inventory.items():
                    if other != hostname and endpoint(entry) == endpoint(item):
                        raise ValueError(f"Endpoint is already registered as {other}")
                inventory[hostname] = item
            elif args.action == "remove":
                if hostname not in inventory:
                    raise ValueError(f"{hostname} is not registered")
                del inventory[hostname]
            atomic_json(ROOT / "hosts.json", inventory)
            render(inventory)
            print(f"Updated {len(inventory)} server(s). Prometheus and Grafana discover these files automatically.")
            if args.action in ["add", "update"]:
                print(f"Dashboard: /d/{uid(hostname)}")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
