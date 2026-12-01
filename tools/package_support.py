"""Shared stdlib-only upgrade utilities."""
import argparse

import copy

from datetime import datetime, timezone

import fcntl

import hashlib

import importlib.util

import ipaddress

import json

import os

from pathlib import Path

import re

import shutil

import sys

import tempfile

from urllib.parse import urlsplit, urlunsplit

PACKAGE = Path(__file__).resolve().parent

COMPOSE_FILES = "compose.yaml:compose.logs.yaml"

MARKER = "compose-logs-v1"

PANEL_ID = 9001

VARIABLES = {"log_container", "log_stream", "log_search"}

DATASOURCE = {"type": "loki", "uid": "compose-loki"}

def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()

def extend_dashboard(original):
    dashboard = copy.deepcopy(original)
    variables = dashboard["templating"]["list"]
    if not {"host", "project", "service"}.issubset({v["name"] for v in variables}):
        raise ValueError("Expected the existing host/project/service dashboard variables")
    managed = MARKER in dashboard.get("tags", [])
    if not managed and (VARIABLES & {v["name"] for v in variables}
                        or any(p.get("id") == PANEL_ID for p in dashboard["panels"])):
        raise ValueError("Existing log variables or panel ID 9001 conflict with this add-on")
    dashboard["panels"] = [p for p in dashboard["panels"] if p.get("id") != PANEL_ID]
    variables = [v for v in variables if v["name"] not in VARIABLES]
    # The host matcher is intentionally identical to the existing hosts.py replacement.
    # Backticks preserve regex escapes for Docker names that contain a dot.
    selector = '{docker_host=~"${host:regex}",project=~`${project:regex}`,service=~`${service:regex}`}'
    query = {"type": 1, "label": "container", "stream": selector,
             "refId": "LokiVariableQueryEditor-VariableQuery"}
    current_all = {"selected": True, "text": "All", "value": "$__all"}
    variables.extend([
        {"name": "log_container", "label": "Log container", "type": "query",
         "datasource": DATASOURCE, "query": query,
         "definition": "label_values(" + selector + ", container)",
         "refresh": 2, "sort": 1, "multi": True, "includeAll": True,
         "allValue": ".+", "current": current_all, "options": [],
         "hide": 0, "skipUrlSync": False},
        {"name": "log_stream", "label": "Log stream", "type": "custom",
         "query": "stdout,stderr", "multi": True, "includeAll": True,
         "allValue": "stdout|stderr", "current": current_all,
         "options": [],
         "hide": 0, "skipUrlSync": False},
        {"name": "log_search", "label": "Search logs (literal)", "type": "textbox",
         "query": "", "current": {"text": "", "value": ""}, "options": [],
         "hide": 0, "skipUrlSync": False},
    ])
    variables[-2]["options"] = [
        {"text": "All", "value": "$__all", "selected": True},
        {"text": "stdout", "value": "stdout", "selected": False},
        {"text": "stderr", "value": "stderr", "selected": False},
    ]
    dashboard["templating"]["list"] = variables
    bottom = max((p.get("gridPos", {}).get("y", 0) + p.get("gridPos", {}).get("h", 0)
                  for p in dashboard["panels"]), default=0)
    expression = (selector[:-1] + ',container=~`${log_container:regex}`,'
                  'stream=~`${log_stream:regex}`} |= ${log_search:doublequote}')
    dashboard["panels"].append({
        "id": PANEL_ID, "title": "Container logs", "type": "logs",
        "description": "stdout/stderr for this server. Select project, service, Log container and time range. "
                       "Search is literal and case-sensitive. Up to 1000 newest matching lines per query.",
        "gridPos": {"x": 0, "y": bottom, "w": 24, "h": 16},
        "datasource": DATASOURCE,
        "targets": [{"refId": "A", "datasource": DATASOURCE, "expr": expression,
                     "queryType": "range", "editorMode": "code", "direction": "backward",
                     "maxLines": 1000}],
        "options": {"showTime": True, "showLabels": True, "showCommonLabels": False,
                    "wrapLogMessage": True, "prettifyLogMessage": False,
                    "enableLogDetails": True, "dedupStrategy": "none", "sortOrder": "Descending"},
        "fieldConfig": {"defaults": {}, "overrides": []},
    })
    dashboard["tags"] = list(dict.fromkeys(dashboard.get("tags", []) + [MARKER]))
    dashboard["version"] = original.get("version", 1)
    return dashboard

def env_values(text):
    values = {}
    for line in text.splitlines():
        match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", line)
        if match:
            key, value = match.groups()
            if key in values:
                raise ValueError("Duplicate .env key: " + key)
            if value.startswith(("'", '"')):
                quote = value[0]
                end = value.find(quote, 1)
                if end < 0:
                    raise ValueError("Multiline or unterminated .env value: " + key)
                value = value[1:end]
            else:
                value = re.split(r"\s+#", value, 1)[0].rstrip()
            values[key] = value
    return values

def set_env(text, updates):
    lines = text.splitlines(keepends=True)
    done = set()
    old = env_values(text)
    for index, line in enumerate(lines):
        match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if match and match[1] in updates:
            key = match[1]
            if old[key] != updates[key]:
                lines[index] = key + "=" + updates[key] + "\n"
            done.add(key)
    result = "".join(lines)
    missing = [key for key in updates if key not in done]
    if missing:
        if result and not result.endswith("\n"):
            result += "\n"
        result += "\n# Central container logging\n"
        result += "".join(key + "=" + updates[key] + "\n" for key in missing)
    return result

def bind_ip(value):
    address = ipaddress.ip_address(value)
    if address.is_unspecified or address.is_multicast or address.is_loopback or address.is_link_local:
        raise ValueError("Use a specific central LAN IP reachable from the agents")
    return str(address)

def push_url(value):
    if any(c.isspace() or c in "\"'#$\\" for c in value):
        raise ValueError("LOKI_URL must be a plain HTTP(S) URL without credentials or interpolation")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("Use http://CENTRAL_IP:3100 or a complete /loki/api/v1/push URL")
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError("Invalid Loki port")
    if parsed.path.rstrip("/") not in {"", "/loki/api/v1/push"}:
        raise ValueError("URL path must be empty or /loki/api/v1/push")
    return urlunsplit((parsed.scheme, parsed.netloc, "/loki/api/v1/push", "", ""))

def atomic_write(path, data, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".logging-pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

def commit(destination, files):
    changed = {name: data for name, data in files.items()
               if not (destination / name).exists() or (destination / name).read_bytes() != data}
    if not changed:
        print("Already installed; no file changes.")
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backup = destination / ".monitoring-backups" / stamp
    backup.mkdir(parents=True, mode=0o700)
    snapshots = {}
    for name in changed:
        path = destination / name
        if path.is_symlink():
            raise ValueError("Refusing to replace a symlink: " + str(path))
        if path.exists():
            snapshots[name] = (path.read_bytes(), path.stat().st_mode & 0o777)
            copy_path = backup / name
            copy_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy_path)
            if name == ".env":
                copy_path.chmod(0o600)
        else:
            snapshots[name] = None
    atomic_write(backup / "manifest.json", json_bytes({"modified": [n for n in changed if snapshots[n]],
                                                       "created": [n for n in changed if snapshots[n] is None]}), 0o600)
    applied = []
    try:
        for name, data in changed.items():
            mode = 0o600 if name == ".env" else (snapshots[name][1] if snapshots[name] else 0o644)
            atomic_write(destination / name, data, mode)
            applied.append(name)
    except Exception:
        for name in reversed(applied):
            if snapshots[name] is None:
                (destination / name).unlink()
            else:
                atomic_write(destination / name, *snapshots[name])
        raise
    print(f"Updated {len(changed)} files. Backup: {backup}")
