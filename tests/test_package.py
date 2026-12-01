"""Fresh setup and in-place upgrade invariants; no Docker daemon is needed."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

PACKAGE = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def initialize(self, role, args, hostname="dev", socket_gid=998):
        directory = self.root / role
        directory.mkdir(exist_ok=True)
        spec = importlib.util.spec_from_file_location("init_" + role, PACKAGE / role / "init.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.__file__ = str(directory / "init.py")
        actual_stat = os.stat

        def fake_stat(path, *a, **kw):
            if str(path) == "/var/run/docker.sock":
                return SimpleNamespace(st_mode=stat.S_IFSOCK | 0o660, st_gid=socket_gid)
            return actual_stat(path, *a, **kw)

        with mock.patch.object(sys, "argv", ["init.py", *args]), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            if role == "agent":
                with mock.patch.object(module.socket, "gethostname", return_value=hostname), mock.patch.object(module.os, "stat", side_effect=fake_stat):
                    module.main()
            else:
                module.main()
        return directory

    def legacy(self, role):
        directory = self.root / role
        shutil.copytree(PACKAGE / role, directory, ignore=shutil.ignore_patterns(".env", "__pycache__", "*.lock"))
        shutil.copy2(FIXTURES / ("legacy-" + role + "-compose.yaml"), directory / "compose.yaml")
        shutil.copy2(FIXTURES / ("legacy-" + role + "-compose.logs.yaml"), directory / "compose.logs.yaml")
        if role == "server":
            env = "# preserved comment\nGRAFANA_BIND_IP=172.24.11.48\nGRAFANA_ADMIN_PASSWORD='keep-$-password'\nCOMPOSE_PROJECT_NAME=custom-central\n"
        else:
            env = "MONITOR_HOST=dev\nDOCKER_GID=998\nAGENT_BIND_IP=172.24.11.21\nCENTRAL_CIDR=172.24.11.48/32\nLOKI_URL=http://172.24.11.48:3100/loki/api/v1/push\n"
            shutil.copy2(FIXTURES / "legacy-config.alloy", directory / "alloy/config.alloy")
        (directory / ".env").write_text(env + "COMPOSE_FILE=compose.yaml:compose.logs.yaml\n")
        return directory

    def upgrade(self, role, directory, *args, ok=True):
        result = subprocess.run([sys.executable, str(PACKAGE / "upgrade.py"), role, str(directory), *args], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def snapshot(self, directory):
        return {str(p.relative_to(directory)): p.read_bytes() for p in directory.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".lock")}

    def test_server_init_secure_and_non_destructive(self):
        directory = self.initialize("server", ["--bind-ip", "172.24.11.48"])
        env = (directory / ".env").read_text()
        self.assertIn("LOKI_BIND_IP=172.24.11.48", env)
        self.assertIn("LOKI_RETENTION_PERIOD=360h", env)
        password = next(line.split("=", 1)[1] for line in env.splitlines() if line.startswith("GRAFANA_ADMIN_PASSWORD="))
        self.assertEqual(len(password), 48)
        self.assertEqual((directory / ".env").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(SystemExit) as error:
            self.initialize("server", ["--bind-ip", "172.24.11.49"])
        self.assertEqual(error.exception.code, 0)
        self.assertEqual((directory / ".env").read_text(), env)

    def test_agent_init_captures_host_socket_and_push_url(self):
        directory = self.initialize("agent", ["--central-ip", "172.24.11.48", "--bind-ip", "172.24.11.21"])
        env = (directory / ".env").read_text()
        for value in ["MONITOR_HOST=dev", "DOCKER_GID=998", "CENTRAL_CIDR=172.24.11.48/32", "LOKI_URL=http://172.24.11.48:3100/loki/api/v1/push", "COMPOSE_FILE=compose.yaml"]:
            self.assertIn(value, env)
        self.assertEqual((directory / ".env").stat().st_mode & 0o777, 0o600)

    def test_ipv6_and_custom_endpoint(self):
        directory = self.initialize("agent", ["--central-ip", "fd00::48", "--bind-ip", "fd00::21"])
        self.assertIn("LOKI_URL=http://[fd00::48]:3100/loki/api/v1/push", (directory / ".env").read_text())
        (directory / ".env").unlink()
        directory = self.initialize("agent", ["--central-ip", "172.24.11.48", "--bind-ip", "172.24.11.21", "--loki-url", "https://logs.internal:3443"])
        self.assertIn("LOKI_URL=https://logs.internal:3443/loki/api/v1/push", (directory / ".env").read_text())

    def test_invalid_endpoint_does_not_create_env(self):
        with self.assertRaises(SystemExit):
            self.initialize("agent", ["--central-ip", "172.24.11.48", "--bind-ip", "172.24.11.21", "--loki-url", "file:///tmp/loki"])
        self.assertFalse((self.root / "agent/.env").exists())

    def test_server_upgrade_preserves_inventory_password_custom_panels_and_uid(self):
        directory = self.legacy("server")
        subprocess.run([sys.executable, str(directory / "hosts.py"), "add", "dev", "172.24.11.21"], check=True, stdout=subprocess.DEVNULL)
        template_path = directory / "templates/host-dashboard.json"
        template = json.loads(template_path.read_text())
        template["panels"][0]["title"] = "My existing metric panel"
        template_path.write_text(json.dumps(template).replace("${log_search:doublequote}", "${log_search:json}"))
        inventory = (directory / "hosts.json").read_bytes()
        targets = (directory / "prometheus/targets/hosts.json").read_bytes()
        dashboard_file = next((directory / "grafana/dashboards/hosts").glob("*.json"))
        old_uid = json.loads(dashboard_file.read_text())["uid"]
        self.upgrade("server", directory)
        self.assertEqual((directory / "hosts.json").read_bytes(), inventory)
        self.assertEqual((directory / "prometheus/targets/hosts.json").read_bytes(), targets)
        self.assertIn("GRAFANA_ADMIN_PASSWORD='keep-$-password'", (directory / ".env").read_text())
        self.assertIn("COMPOSE_PROJECT_NAME=custom-central", (directory / ".env").read_text())
        self.assertIn("COMPOSE_FILE=compose.yaml\n", (directory / ".env").read_text())
        dashboard = json.loads(dashboard_file.read_text())
        self.assertEqual(dashboard["uid"], old_uid)
        self.assertEqual(dashboard["panels"][0]["title"], "My existing metric panel")
        self.assertIn("${log_search:doublequote}", dashboard_file.read_text())
        self.assertNotIn("${log_search:json}", dashboard_file.read_text())
        self.assertTrue((directory / ".monitoring-backups").is_dir())
        snapshot = self.snapshot(directory)
        self.upgrade("server", directory)
        self.assertEqual(self.snapshot(directory), snapshot)

    def test_agent_upgrade_and_dry_run_keep_settings(self):
        directory = self.legacy("agent")
        before = self.snapshot(directory)
        self.upgrade("agent", directory, "--dry-run")
        self.assertEqual(self.snapshot(directory), before)
        self.upgrade("agent", directory)
        env = (directory / ".env").read_text()
        self.assertIn("MONITOR_HOST=dev", env)
        self.assertIn("LOKI_URL=http://172.24.11.48:3100/loki/api/v1/push", env)
        self.assertIn("COMPOSE_FILE=compose.yaml\n", env)
        self.assertEqual((directory / "compose.yaml").read_bytes(), (PACKAGE / "agent/compose.yaml").read_bytes())
        self.assertIn("loki.process.age_guard.receiver", (directory / "alloy/config.alloy").read_text())
        snapshot = self.snapshot(directory)
        self.upgrade("agent", directory)
        self.assertEqual(self.snapshot(directory), snapshot)

    def test_custom_configuration_is_not_overwritten(self):
        directory = self.legacy("agent")
        with (directory / "compose.yaml").open("a") as stream:
            stream.write("\n# User-customized compose\n")
        before = self.snapshot(directory)
        result = self.upgrade("agent", directory, ok=False)
        self.assertIn("Customized file", result.stderr)
        self.assertEqual(self.snapshot(directory), before)

    def test_automatic_compose_override_is_not_silently_dropped(self):
        directory = self.legacy("agent")
        env = directory / ".env"
        env.write_text(env.read_text().replace("COMPOSE_FILE=compose.yaml:compose.logs.yaml\n", ""))
        (directory / "compose.override.yaml").write_text("services:\n  telegraf:\n    mem_limit: 256m\n")
        before = self.snapshot(directory)
        result = self.upgrade("agent", directory, ok=False)
        self.assertIn("override", result.stderr)
        self.assertEqual(self.snapshot(directory), before)


if __name__ == "__main__":
    unittest.main()
