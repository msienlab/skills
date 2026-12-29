import json
import os
from pathlib import Path
import subprocess
import sys
import shutil
from uuid import uuid4
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import setup


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.home = ROOT / "tests" / ("pilot test " + uuid4().hex)
        self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home)
        self.cfg = self.home / "config.json"
        self.cfg.write_text(json.dumps({"version": 1, "test": {"mcp_server": "headless_2"},
                                        "demo": {"mcp_server": "visible-1",
                                                 "cdp_url": 'http://localhost:9222/path/"quoted"'}}),
                            encoding="utf-8")
        self.out = self.home / "new examples"

    def invoke(self, *args, code=0, overrides=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BROWSER_PILOT_")}
        env.update(overrides or {})
        env["PYTHONUTF8"] = "1"
        cmd = [sys.executable, "-B", str(ROOT / "scripts/doctor.py"), "setup",
               "--config", str(self.cfg), *args]
        result = subprocess.run(cmd, cwd=self.home, capture_output=True, encoding="utf-8",
                                env=env, timeout=8)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("hidden-data", result.stdout + result.stderr)
        return result.stdout

    def test_preview_read_only(self):
        before = self.cfg.read_bytes()
        output = self.invoke()
        self.assertIn("playwright-mcp", output)
        self.assertIn("docker-compose.live.yml", output)
        self.assertIn("doctor", output)
        self.assertNotIn("{{", output)
        self.assertEqual(list(self.home.iterdir()), [self.cfg])
        self.assertEqual(before, self.cfg.read_bytes())

    def test_render_parse_and_no_overwrite(self):
        self.invoke("--output", str(self.out))
        files = {p.name: p.read_text("utf-8") for p in self.out.iterdir()}
        codex = tomllib.loads(files["codex.mcp.toml"])["mcp_servers"]
        anti = json.loads(files["antigravity.mcp.json"])["mcpServers"]
        self.assertEqual(codex, anti)
        self.assertEqual(codex["headless_2"]["args"], ["--headless"])
        self.assertEqual(codex["visible-1"]["args"][-1], 'http://localhost:9222/path/"quoted"')
        self.assertIn("127.0.0.1:9222:9222", files["docker-compose.live.yml"])
        self.invoke("--output", str(self.out), code=1)
        self.assertEqual(files, {p.name: p.read_text("utf-8") for p in self.out.iterdir()})

    def test_collision_preflight(self):
        self.out.mkdir()
        last = self.out / "docker-compose.live.yml"
        last.write_text("preserve", encoding="utf-8")
        self.invoke("--output", str(self.out), code=1)
        self.assertEqual(list(self.out.iterdir()), [last])
        self.assertEqual(last.read_text("utf-8"), "preserve")

    def test_host_filter_and_configured_test_endpoint(self):
        self.cfg.write_text('{"version":1,"test":{"cdp_url":"http://[::1]:9223"}}', encoding="utf-8")
        self.invoke("--host", "codex", "--output", str(self.out))
        self.assertFalse((self.out / "antigravity.mcp.json").exists())
        doc = tomllib.loads((self.out / "codex.mcp.toml").read_text("utf-8"))
        self.assertEqual(doc["mcp_servers"]["playwright"]["args"], ["--cdp-endpoint", "http://[::1]:9223"])
        self.assertNotIn("codex.mcp.toml", self.invoke("--host", "antigravity"))

    def test_shared_cdp_blocked_before_preview_or_export(self):
        for test, demo in (
            ("http://127.0.0.1:9222", ""),
            ("http://127.1:9222/", ""),
            ("http://[::ffff:7f00:1]:9222", ""),
            ("http://LOCALHOST.:9222/json/version", ""),
            ("http://[::1]:9222/", "http://localhost:9222"),
            ("https://example.invalid/path", "https://EXAMPLE.invalid:443/"),
            ("http://localhost:9223", "http://localhost:9223"),
        ):
            with self.subTest(test=test, demo=demo):
                self.cfg.write_text(json.dumps({"version": 1, "test": {"cdp_url": test},
                                                "demo": {"cdp_url": demo}}), encoding="utf-8")
                for args in ((), ("--output", str(self.out))):
                    output = self.invoke(*args, code=2)
                    self.assertIn("INVALID_CONFIG", output)
                    self.assertIn("独立浏览器实例", output)
                    self.assertNotIn("playwright-mcp", output)
                    self.assertFalse(self.out.exists())
        self.invoke(overrides={"BROWSER_PILOT_DEMO_CDP_URL": "http://localhost:9224"})
        self.invoke(code=2, overrides={"BROWSER_PILOT_TEST_CDP_URL": "http://localhost:9224",
                                       "BROWSER_PILOT_DEMO_CDP_URL": "http://127.0.0.1:9224"})

    def test_sensitive_urls_blocked_and_other_query_values_removed(self):
        for url in ("http://localhost/?otp=hidden-data", "https://localhost/#/view?sig=hidden-data"):
            env = {"BROWSER_PILOT_VIEWER_BACKUP_URLS": url}
            for args in ((), ("--output", str(self.out))):
                self.assertIn("INVALID_CONFIG", self.invoke(*args, code=2, overrides=env))
                self.assertFalse(self.out.exists())
        env = {"BROWSER_PILOT_" + key: f"http://localhost:{port}/view?q=hidden-data#hidden-data"
               for port, key in enumerate(("TEST_CDP_URL", "DEMO_CDP_URL", "VIEWER_URL",
                                           "VIEWER_BACKUP_URLS", "APP_URL"), 9000)}
        self.assertIn("http://localhost:9004/view", self.invoke(overrides=env))
        self.invoke("--output", str(self.out), overrides=env)
        for file in self.out.iterdir():
            self.assertNotIn("hidden-data", file.read_text("utf-8"))

    def test_invalid_and_escaping(self):
        self.cfg.write_text('{"version":2}', encoding="utf-8")
        self.invoke("--output", str(self.out), code=2)
        self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            setup.render("{{UNSUPPORTED}}", {})
        value = 'tools\\path "中文"'
        result = setup.render('"{{MCP_COMMAND}}"', {"MCP_COMMAND": value})
        self.assertEqual(json.loads(result), value)
        self.assertEqual(tomllib.loads("command = " + result)["command"], value)
