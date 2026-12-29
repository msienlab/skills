from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import shutil
from uuid import uuid4
from threading import Thread
import time
import unittest
from unittest.mock import patch
import venv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import doctor


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.visited.append(self.path)
        if self.path.startswith("/slow"):
            time.sleep(1)
        if self.path.startswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", self.server.base + "/unexpected")
        elif self.path.startswith("/auth"):
            self.send_response(403)
        else:
            self.send_response(200)
        body = {
            "/json/version": b'{"Browser":"X","Protocol-Version":"1","webSocketDebuggerUrl":"hidden-data"}',
            "/bad/json/version": b"{}",
            "/big/json/version": b" " * 65536 + b'{"Browser":"X","Protocol-Version":"1"}',
            "/viewer": b"noVNC" * 5000,
        }.get(self.path, b"hidden-data")
        try:
            # The timeout test can disconnect before even the headers are flushed.
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass


class DoctorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.server.visited = []
        Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.home = ROOT / "tests" / ("pilot test " + uuid4().hex)
        self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home)
        self.mcp = self.home / "mcp_config.json"
        self.cfg = self.home / "config.json"
        self.data = {"version": 1, "mcp": {"config_path": str(self.mcp)}}
        self.entry = {"command": "hidden-data", "args": ["hidden-data"], "env": {"KEY": "hidden-data"}}
        self.mcp.write_text(json.dumps({"mcpServers": {"playwright": self.entry,
                                                       "browser-live": self.entry}}), encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("BROWSER_PILOT_")}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), PYTHONUTF8="1",
                        CODEX_HOME=str(self.home / ".codex"))
        self.server.visited.clear()

    def invoke(self, *args, code=0, text=False):
        self.cfg.write_text(json.dumps(self.data), encoding="utf-8")
        cmd = [sys.executable, "-B", str(ROOT / "scripts/doctor.py"), "doctor",
               "--config", str(self.cfg), *args]
        if not text:
            cmd.append("--json")
        before = {p: p.stat().st_mtime_ns for p in self.home.rglob("*")}
        proc = subprocess.run(cmd, cwd=self.home, env=self.env, capture_output=True,
                              encoding="utf-8", timeout=12)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertNotIn("hidden-data", proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.home.rglob("*")})
        if text:
            return proc.stdout
        report = json.loads(proc.stdout)
        self.assertEqual(set(report), {"schema_version", "host", "mode", "status", "runtime_verified",
                                       "checks", "next_actions", "duration_ms"})
        self.assertEqual(report["schema_version"], 1)
        self.assertIs(report["runtime_verified"], False)
        for item in report["checks"]:
            self.assertEqual(set(item), {"id", "status", "required", "message"})
            self.assertIn(item["status"], doctor.STATUSES)
        return report

    def test_all_endpoints_and_output(self):
        base = self.server.base
        self.data.update(test={"cdp_url": base + "/json/version"},
                         demo={"cdp_url": base, "viewer_url": base + "/viewer"},
                         app={"base_url": base})
        report = self.invoke()
        self.assertEqual((report["host"], report["status"]), ("antigravity", "READY"))
        self.assertTrue(all(c["status"] == "READY" for c in report["checks"]))
        self.assertEqual(self.server.visited, ["/json/version", "/viewer", "/json/version"])
        self.assertNotIn("webSocketDebuggerUrl", str(report))
        self.assertIn("runtime_verified=false", self.invoke("--mode", "test", text=True))
        self.assertEqual(self.server.visited.count("/viewer"), 1)

    def test_local_demo_skips_viewer(self):
        checks = {item["id"]: item for item in self.invoke("--mode", "demo")["checks"]}
        self.assertNotIn("test.mcp", checks)
        self.assertEqual(checks["demo.viewer"]["status"], "SKIPPED")
        self.assertFalse(checks["demo.viewer"]["required"])

    def test_codex_and_disabled(self):
        path = self.home / "config.toml"
        self.data["mcp"]["config_path"] = str(path)
        path.write_text('[mcp_servers.playwright]\ncommand="hidden-data"\n'
                        '[mcp_servers.browser-live]\nenabled=false\ncommand="hidden-data"\n',
                        encoding="utf-8")
        self.assertEqual(self.invoke("--mode", "test")["host"], "codex")
        self.assertEqual(self.invoke(code=1)["status"], "NOT_CONFIGURED")
        path.write_text("hidden-data", encoding="utf-8")
        self.assertEqual(self.invoke(code=2)["status"], "INVALID_CONFIG")

    def test_missing_ambiguous_and_default_paths(self):
        del self.data["mcp"]
        self.assertEqual(self.invoke(code=1)["status"], "NOT_CONFIGURED")
        for rel, content in ((".gemini/antigravity/mcp_config.json", self.mcp.read_text("utf-8")),
                             (".codex/config.toml", '[mcp_servers.playwright]\ncommand="x"')):
            file = self.home / rel
            file.parent.mkdir(parents=True)
            file.write_text(content, encoding="utf-8")
        self.assertEqual(self.invoke(code=1)["status"], "UNKNOWN")
        self.assertEqual(self.invoke("--host", "codex", "--mode", "test")["status"], "READY")
        self.assertEqual(self.invoke("--host", "antigravity")["status"], "READY")

    def test_disabled_and_invalid_json(self):
        for entry, code in (({"disabled": True}, 1), ({"enabled": "no"}, 2), ({}, 1)):
            self.mcp.write_text(json.dumps({"mcpServers": {"playwright": entry}}), encoding="utf-8")
            self.invoke("--mode", "test", code=code)
        self.mcp.write_text("hidden-data", encoding="utf-8")
        self.assertEqual(self.invoke(code=2)["status"], "INVALID_CONFIG")

    def test_invalid_config_and_cli(self):
        self.invoke("--timeout-ms", "499", code=2)
        self.invoke("--timeout-ms", "hidden-data", code=2)
        self.invoke("--mode", "hidden-data", code=2)
        self.data["password"] = "hidden-data"
        self.invoke(code=2)

    def test_sensitive_url_blocked_before_probe(self):
        for tail in ("?otp=hidden-data", "#/viewer?%61uth=hidden-data", "?sid=hidden-data"):
            self.data["demo"] = {"viewer_url": self.server.base + "/viewer" + tail}
            self.assertEqual(self.invoke(code=2)["status"], "INVALID_CONFIG")
            self.assertIn("INVALID_CONFIG", self.invoke(code=2, text=True))
        self.assertEqual(self.server.visited, [])

    def launch(self, entry, code, *args, host="auto", mode="test"):
        self.cfg.write_text(json.dumps(self.data), encoding="utf-8")
        args = args or ("doctor", "--mode", "test", "--config", str(self.cfg), "--json")
        proc = subprocess.run([*entry, *args],
                              cwd=self.home, env=self.env, capture_output=True, encoding="utf-8", timeout=12)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        if args[0] != "doctor" or "--json" not in args:
            self.assertEqual(proc.stdout, "")
            self.assertEqual(proc.stderr.strip(), "Python 3.11+ required. Set BROWSER_PILOT_PYTHON.")
            return
        self.assertEqual(proc.stderr, "")
        report = json.loads(proc.stdout)
        if code == 3:
            self.assertEqual(report, {
                "schema_version": 1, "host": host, "mode": mode, "status": "NOT_INSTALLED",
                "runtime_verified": False, "duration_ms": 0,
                "checks": [{"id": "python", "status": "NOT_INSTALLED", "required": True,
                            "message": "Python 3.11+ required."}],
                "next_actions": ["Set BROWSER_PILOT_PYTHON to a Python 3.11+ executable."],
            })
        else:
            self.assertEqual((report["mode"], report["status"]), ("test", "READY"))

    def test_launcher_without_python(self):
        self.env["PATH"] = str(self.home)
        entries = []
        if os.name == "nt":
            entries.append([str(ROOT / "scripts/browser-pilot.cmd")])
        if shell := shutil.which("sh"):
            entries.append([shell, str(ROOT / "scripts/browser-pilot.sh")])
        self.assertTrue(entries, "No native launcher available")
        for entry in entries:
            with self.subTest(entry=entry):
                self.launch(entry, 3, "doctor", "--json", mode="all")
                self.launch(entry, 3, "doctor", "--host", "codex", "--mode", "demo",
                            "--project", str(self.home), "--json", host="codex", mode="demo")
                self.launch(entry, 3, "doctor", "--json", "--mode=test", "--host=antigravity",
                            host="antigravity")
                self.launch(entry, 3, "doctor", "--host", "hidden-data", "--mode", "bad",
                            "--json", mode="all")
                self.launch(entry, 3, "doctor", "--config", str(self.cfg))
                self.launch(entry, 3, "setup", "--json")

    def test_both_launcher_probe_boundaries(self):
        for ext in ("cmd", "sh"):
            script = (ROOT / "scripts" / ("browser-pilot." + ext)).read_text("utf-8")
            probe = re.search(r"""-c ['"](import sys; [^'"\n]+)['"]""", script)[1]
            for version, expected in (((2, 7), 1), ((3, 10), 1), ((3, 11), 0), ((3, 13), 0)):
                with self.subTest(ext=ext, version=version):
                    command = f"import sys; sys.version_info = {version!r}; " + probe
                    result = subprocess.run([sys.executable, "-B", "-E", "-S", "-c", command],
                                            capture_output=True, timeout=5)
                    self.assertEqual((result.returncode, result.stderr), (expected, b""))

    @unittest.skipUnless(os.name == "nt", "Windows launcher")
    def test_windows_discovery_excludes_cwd_and_windowsapps(self):
        entry = [str(ROOT / "scripts/browser-pilot.cmd")]
        # Use a functional interpreter in the working directory as a discovery trap.
        venv.EnvBuilder(with_pip=False).create(self.home)
        python = self.home / "Scripts/python.exe"
        apps = self.home / "WindowsApps"
        apps.mkdir()
        for name in ("python.exe", "py.exe", "WindowsApps/python.exe"):
            shutil.copyfile(python, self.home / name)
        self.env["PATH"] = os.pathsep.join(map(str, (self.home, apps)))
        self.launch(entry, 3)
        self.env["BROWSER_PILOT_PYTHON"] = str(python)
        self.launch(entry, 0)
        # A non-Python executable fails the probe and must never run doctor.
        failed = Path(os.environ["SystemRoot"]) / "System32/where.exe"
        self.env["BROWSER_PILOT_PYTHON"] = str(failed)
        self.launch(entry, 3)
        self.env["PATH"] += os.pathsep + str(python.parent)
        self.launch(entry, 0)
        self.env["PATH"] = str(apps)
        local = self.home / ".local/bin"
        local.mkdir(parents=True)
        shutil.copyfile(failed, local / "python3.13.exe")
        shutil.copyfile(python, local / "python3.12.exe")
        shutil.copyfile(self.home / "pyvenv.cfg", local.parent / "pyvenv.cfg")
        self.launch(entry, 0)

    @unittest.skipUnless(shutil.which("sh"), "POSIX shell required")
    def test_posix_version_fallback_and_local_discovery(self):
        entry = [shutil.which("sh"), str(ROOT / "scripts/browser-pilot.sh")]
        local = self.home / ".local/bin"
        apps = self.home / "WindowsApps"
        fallback = self.home / "fallback"
        for directory in (local, apps, fallback):
            directory.mkdir(parents=True)

        def stub(path, body):
            path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8", newline="\n")
            path.chmod(0o755)

        old = local / "python3.13"
        stub(old, 'case "$*" in *sys.version_info*) exit 1 ;; *) exit 42 ;; esac')
        stub(apps / "python3.12", "exit 0")
        self.env.update(PATH=os.pathsep.join(map(str, (apps, local, fallback))),
                        BROWSER_PILOT_PYTHON=str(old), TEST_PYTHON=sys.executable)
        self.launch(entry, 3)
        stub(fallback / old.name, 'exec "$TEST_PYTHON" "$@"')
        self.launch(entry, 0)
        stub(local / "python3.11", 'exec "$TEST_PYTHON" "$@"')
        self.env["PATH"] = str(apps)
        self.launch(entry, 0)

    def test_cdp_invalid_oversize_and_redirect(self):
        for prefix in ("/bad", "/big", "/plain", "/redirect"):
            self.data["test"] = {"cdp_url": self.server.base + prefix}
            self.assertEqual(self.invoke("--mode", "test", code=1)["status"], "CONNECTION_FAILED")
        self.assertNotIn("/unexpected", self.server.visited)

    def test_viewer_auth_redirect_timeout(self):
        for prefix in ("/auth", "/redirect", "/slow"):
            self.data["demo"] = {"viewer_url": self.server.base + prefix}
            result = self.invoke("--mode", "demo", "--timeout-ms", "500", code=1)
            self.assertEqual(result["status"], "VIEWER_UNREACHABLE")
            self.assertLess(result["duration_ms"], 1000)
        self.assertNotIn("/unexpected", self.server.visited)

    def test_app_not_listening(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.data["app"] = {"base_url": f"http://127.0.0.1:{sock.getsockname()[1]}"}
            self.assertEqual(self.invoke(code=1)["status"], "CONNECTION_FAILED")

    def test_bounded_total_and_runtime_failure(self):
        args = type("Args", (), dict(mode="all", host="codex", project=None, config=None, timeout_ms=None))
        cfg = {"host": "codex", "timeout_ms": 10000, "test": {"cdp_url": "x"},
               "demo": {"cdp_url": "x", "viewer_url": "x"}, "app": {"base_url": "x"}}
        with patch.object(doctor, "BUDGET", .15), patch.object(doctor, "load_config", return_value=cfg), \
                patch.object(doctor, "read_mcp", return_value=("codex", "READY", dict(test="READY", demo="READY"))), \
                patch.object(doctor, "probe", side_effect=lambda *args: time.sleep(1)) as probe:
            report, code = doctor.diagnose(args)
            self.assertEqual(code, 1)
            self.assertLess(report["duration_ms"], 600)
            self.assertEqual(probe.call_count, 1)
        with patch.object(doctor.sys, "version_info", (3, 10)):
            report, code = doctor.diagnose(args)
            self.assertEqual((report["status"], code), ("NOT_INSTALLED", 3))
        with patch.object(doctor, "load_config", side_effect=RuntimeError("hidden-data")):
            report, code = doctor.diagnose(args)
            self.assertEqual(code, 3)
            self.assertNotIn("hidden-data", str(report))
