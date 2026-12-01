#!/usr/bin/env python3
"""Upgrade a previous central/agent installation in place; never starts Docker."""
import argparse
import fcntl
import hashlib
import importlib.util
import ipaddress
import json
from pathlib import Path
import re
import sys

from tools.package_support import bind_ip, commit, env_values, extend_dashboard, json_bytes, push_url, set_env

ROOT = Path(__file__).resolve().parent
SKIP = {".env", "hosts.json", "templates/host-dashboard.json", "prometheus/targets/hosts.json"}


def plan(args, destination):
    source = ROOT / args.role
    if source == destination:
        raise ValueError("Extract this package separately and specify the existing installation directory")
    if not (destination / "compose.yaml").is_file() or not (destination / ".env").is_file():
        raise ValueError("Expected an initialized previous installation containing compose.yaml and .env")
    env_text = (destination / ".env").read_text()
    env = env_values(env_text)
    if "COMPOSE_FILE" not in env and any((destination / name).exists() for name in ["compose.override.yaml", "compose.override.yml"]):
        raise ValueError("An automatically loaded Compose override requires manual integration")
    if env.get("COMPOSE_FILE", "compose.yaml") not in {"compose.yaml", "compose.yaml:compose.logs.yaml"}:
        raise ValueError("Custom COMPOSE_FILE requires manual integration; no configuration changed")
    if env.get("COMPOSE_PATH_SEPARATOR", ":") != ":":
        raise ValueError("Expected ':' as COMPOSE_PATH_SEPARATOR")
    # User-managed inventory and env values are preserved. Generated dashboards are rebuilt.
    updates = {"COMPOSE_FILE": "compose.yaml"}
    if args.role == "server":
        if not env.get("GRAFANA_ADMIN_PASSWORD"):
            raise ValueError("Expected the existing Grafana password in .env")
        updates["LOKI_BIND_IP"] = bind_ip(env.get("LOKI_BIND_IP") or env.get("GRAFANA_BIND_IP", ""))
        updates["LOKI_PORT"] = env.get("LOKI_PORT", "3100")
        if not updates["LOKI_PORT"].isdigit() or not 1 <= int(updates["LOKI_PORT"]) <= 65535:
            raise ValueError("Invalid LOKI_PORT")
        updates["LOKI_RETENTION_PERIOD"] = env.get("LOKI_RETENTION_PERIOD", "360h")
        if not re.fullmatch(r"[1-9][0-9]*h", updates["LOKI_RETENTION_PERIOD"]) or int(updates["LOKI_RETENTION_PERIOD"][:-1]) < 24:
            raise ValueError("Expected LOKI_RETENTION_PERIOD in hours, at least 24h")
    else:
        if not env.get("DOCKER_GID", "").isdigit() or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]*", env.get("MONITOR_HOST", "")):
            raise ValueError("Expected existing MONITOR_HOST and DOCKER_GID in .env")
        endpoint = args.loki_url or env.get("LOKI_URL")
        if not endpoint:
            network = ipaddress.ip_network(env.get("CENTRAL_CIDR", ""), strict=False)
            if network.num_addresses != 1:
                raise ValueError("Provide --loki-url when CENTRAL_CIDR is not one IP")
            address = network.network_address
            endpoint = f"http://[{address}]:3100" if address.version == 6 else f"http://{address}:3100"
        updates["LOKI_URL"] = push_url(endpoint)

    accepted = json.loads((ROOT / "tools/upgrade-sources.json").read_text())[args.role]
    manifest_path = destination / ".monitoring-package.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    files, hashes = {}, {}
    for path in sorted(source.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(source).as_posix()
        if relative in SKIP or relative.startswith("grafana/dashboards/hosts/") or path.name.endswith(".lock"):
            continue
        data = path.read_bytes()
        old = destination / relative
        if old.is_file() and old.read_bytes() != data:
            actual = hashlib.sha256(old.read_bytes()).hexdigest()
            allowed = set(accepted.get(relative, []))
            if manifest.get("files", {}).get(relative):
                allowed.add(manifest["files"][relative])
            if actual not in allowed:
                raise ValueError("Customized file needs manual integration: " + relative)
        files[relative] = data
        hashes[relative] = hashlib.sha256(data).hexdigest()

    if args.role == "server":
        template_path = destination / "templates/host-dashboard.json"
        template = extend_dashboard(json.loads(template_path.read_text()))
        files["templates/host-dashboard.json"] = json_bytes(template)
        spec = importlib.util.spec_from_file_location("package_hosts", ROOT / "server/hosts.py")
        hosts = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hosts)
        hosts.ROOT = destination
        inventory = hosts.load_inventory()
        for hostname in sorted(inventory):
            files["grafana/dashboards/hosts/" + hosts.uid(hostname) + ".json"] = json_bytes(hosts.dashboard_for(template, hostname))
        # Inventory and Prometheus target files are intentionally not rewritten.
    files[".monitoring-package.json"] = json_bytes({"version": (ROOT / "VERSION").read_text().strip(), "role": args.role, "files": hashes})
    files[".env"] = set_env(env_text, updates).encode()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="role", required=True)
    server = sub.add_parser("server", aliases=["central"])
    server.add_argument("directory", type=Path, help="Existing central/server directory")
    agent = sub.add_parser("agent")
    agent.add_argument("directory", type=Path, help="Existing agent directory")
    agent.add_argument("--loki-url", help="Reuse existing URL by default")
    for item in [server, agent]:
        item.add_argument("--dry-run", action="store_true", help="List changes without replacing any configuration")
    args = parser.parse_args()
    if args.role == "central":
        args.role = "server"
    destination = args.directory.resolve()
    sys.dont_write_bytecode = True
    try:
        if not destination.is_dir():
            raise ValueError("Existing installation directory does not exist")
        with (destination / ".monitoring-upgrade.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with (destination / ".hosts.lock").open("a") as host_lock:
                fcntl.flock(host_lock, fcntl.LOCK_EX)
                files = plan(args, destination)
                if args.dry_run:
                    for name, data in files.items():
                        path = destination / name
                        if not path.exists() or path.read_bytes() != data:
                            print(("UPDATE " if path.exists() else "CREATE ") + name)
                    print("Dry run: no configuration was replaced.")
                    return
                commit(destination, files)
        print(f"In {destination}, run: docker compose config --quiet")
        print("Then: docker compose up -d")
        if args.role == "server":
            print("Then: docker compose restart grafana")
        print("The old compose.logs.yaml is no longer selected; named volumes and data are retained.")
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        parser.exit(1, "Error: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
