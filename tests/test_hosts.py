"""Inventory lifecycle tests; only Python's standard library is required."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class HostInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "central"
        shutil.copytree(PACKAGE / "server", self.root, ignore=shutil.ignore_patterns(".env", ".hosts.lock", "__pycache__"))

    def command(self, *args, success=True):
        result = subprocess.run([sys.executable, str(self.root / "hosts.py"), *args], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def targets(self):
        return json.loads((self.root / "prometheus/targets/hosts.json").read_text())

    def dashboards(self):
        return {json.loads(p.read_text())["title"]: (p, json.loads(p.read_text()))
                for p in (self.root / "grafana/dashboards/hosts").glob("host-*.json")}

    def test_separate_hosts_have_fixed_filters_and_distinct_dashboards(self):
        self.command("add", "app-01.example.local", "10.0.0.21")
        self.command("add", "app-02", "10.0.0.22")
        self.assertEqual(len(self.targets()), 2)
        dashboards = self.dashboards()
        self.assertEqual(len({d["uid"] for _, d in dashboards.values()}), 2)
        for name in ["app-01.example.local", "app-02"]:
            _, dashboard = dashboards["Docker / " + name]
            self.assertNotIn("${host", json.dumps(dashboard))
            self.assertEqual([v["name"] for v in dashboard["templating"]["list"]], ["project", "service", "log_container", "log_stream", "log_search"])
            for panel in dashboard["panels"]:
                for target in panel["targets"]:
                    self.assertIn(f'docker_host="{name}"', target["expr"])

    def test_duplicate_hostname_and_endpoint_are_rejected_without_changes(self):
        self.command("add", "app-01", "10.0.0.21")
        before = (self.root / "hosts.json").read_bytes()
        self.command("add", "app-01", "10.0.0.22", success=False)
        self.command("add", "app-02", "10.0.0.21", success=False)
        self.assertEqual((self.root / "hosts.json").read_bytes(), before)
        self.assertEqual(len(self.dashboards()), 1)

    def test_address_update_keeps_dashboard_identity_and_remove_is_scoped(self):
        for n, ip in [("app-01", "10.0.0.21"), ("app-02", "10.0.0.22")]:
            self.command("add", n, ip)
        before = self.dashboards()["Docker / app-02"][1]["uid"]
        self.command("update", "app-02", "10.0.0.99")
        self.assertEqual(self.dashboards()["Docker / app-02"][1]["uid"], before)
        self.command("remove", "app-01")
        self.assertEqual(list(self.dashboards()), ["Docker / app-02"])
        self.assertEqual(self.targets(), [{"targets": ["10.0.0.99:9273"], "labels": {"docker_host": "app-02"}}])

    def test_idempotent_add_ipv6_and_readable_generated_files(self):
        for _ in range(2):
            self.command("add", "app-v6", "fd00::21", "--port", "9274")
        self.assertEqual(self.targets()[0]["targets"], ["[fd00::21]:9274"])
        self.assertEqual(len(self.dashboards()), 1)
        self.assertEqual((self.root / "prometheus/targets/hosts.json").stat().st_mode & 0o777, 0o644)

    def test_untrusted_names_and_invalid_ports_do_not_create_files(self):
        self.command("add", "../../escape", "10.0.0.21", success=False)
        self.command("add", "app-01", "0.0.0.0", success=False)
        self.command("add", "app-01", "10.0.0.21", "--port", "70000", success=False)
        self.assertEqual(self.targets(), [])

    def test_concurrent_additions_do_not_lose_hosts(self):
        processes = [subprocess.Popen([sys.executable, str(self.root / "hosts.py"), "add", name, ip],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                     for name, ip in [("app-01", "10.0.0.21"), ("app-02", "10.0.0.22")]]
        for process in processes:
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stdout + stderr)
        self.assertEqual(len(self.targets()), 2)
        self.assertEqual(len(self.dashboards()), 2)


if __name__ == "__main__":
    unittest.main()
