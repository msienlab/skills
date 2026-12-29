import json
from pathlib import Path
import sys
import shutil
from uuid import uuid4
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.home = ROOT / "tests" / ("pilot test " + uuid4().hex)
        self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home)
        self.project = self.home / "repo"
        self.project.mkdir()
        self.start = patch.object(Path, "home", return_value=self.home)
        self.start.start()
        self.addCleanup(self.start.stop)

    def write(self, root, **data):
        path = root / ".browser-pilot/config.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"version": 1, **data}), encoding="utf-8")
        return path

    def test_defaults_are_independent_and_discovery_is_explicit(self):
        first = config.load_config(env={})
        first["demo"]["viewer_backup_urls"].append("x")
        self.assertEqual(config.load_config(env={}), config.DEFAULTS)
        self.write(self.project, timeout_ms=500)
        child = self.project / "sub"
        child.mkdir()
        self.assertEqual(config.load_config(env={}, project=child)["timeout_ms"], 2000)
        self.assertEqual(config.load_config(env={})["timeout_ms"], 2000)
        self.assertEqual(config.load_config(env={}, project=self.project)["timeout_ms"], 500)

    def test_layer_order_and_nested_merge(self):
        self.write(self.home, host="codex", timeout_ms=900, demo={"mcp_server": "live2"})
        self.write(self.project, host="antigravity", timeout_ms=800,
                   demo={"viewer_url": "http://localhost:7900"})
        env = {"BROWSER_PILOT_HOST": "auto", "BROWSER_PILOT_TIMEOUT_MS": "700"}
        self.assertEqual(config.load_config(project=self.project, env={})["timeout_ms"], 800)
        self.assertEqual(config.load_config(project=self.project, env=env)["timeout_ms"], 700)
        cfg = config.load_config(project=self.project, env=env, host="codex", timeout_ms=600)
        self.assertEqual((cfg["timeout_ms"], cfg["host"]), (600, "codex"))
        self.assertEqual(cfg["demo"]["mcp_server"], "live2")
        self.assertEqual(cfg["demo"]["viewer_url"], "http://localhost:7900")

    def test_explicit_replaces_both_sources(self):
        self.write(self.home, version=2)
        self.write(self.project, timeout_ms=1234)
        other = self.home / "custom.json"
        other.write_text('{"version":1,"host":"codex"}', encoding="utf-8")
        env = {"BROWSER_PILOT_CONFIG": str(other)}
        self.assertEqual(config.load_config(env=env, project=self.project)["timeout_ms"], 2000)
        env["BROWSER_PILOT_CONFIG"] = "missing"
        self.assertEqual(config.load_config(config=other, env=env)["host"], "codex")
        with self.assertRaises(config.ConfigError):
            config.load_config(env=env)

    def test_environment(self):
        values = {
            "HOST": "antigravity", "MCP_CONFIG": "custom.json",
            "TEST_MCP_SERVER": "test_1", "DEMO_MCP_SERVER": "demo-2",
            "DEMO_CDP_URL": "http://localhost:9222", "TEST_CDP_URL": "http://[::1]:9223",
            "VIEWER_URL": "https://example.invalid", "CONTAINER_NAME": "sample-2",
            "VIEWER_BACKUP_URLS": '["https://example.invalid/backup"]',
            "APP_URL": "http://localhost", "TIMEOUT_MS": "10000", "ARTIFACTS_DIR": "out",
        }
        env = {"BROWSER_PILOT_" + k: v for k, v in values.items()}
        self.assertEqual(set(env), set(config.ENV_FIELDS))
        cfg = config.load_config(env=env)
        for name, field in config.ENV_FIELDS.items():
            item = cfg
            for part in field.split("."):
                item = item[part]
            self.assertEqual(item, env[name] if isinstance(item, str) else json.loads(env[name]))
        env["BROWSER_PILOT_VIEWER_BACKUP_URLS"] = "http://localhost, http://[::1]"
        self.assertEqual(len(config.load_config(env=env)["demo"]["viewer_backup_urls"]), 2)

    def test_invalid_layers(self):
        for layer in ({"timeout_ms": n} for n in (499, 10001, True, "2000", 2000.1)):
            with self.assertRaises(config.ConfigError):
                config.validate_config(layer)
        for layer in ({"version": True}, {"host": "all"}, {"mcp": []}, {"typo": 2},
                      {"demo": {"viewer_backup_urls": [1]}}, {"artifacts_dir": ""},
                      {"test": {"mcp_server": "bad\nname"}}, {"demo": {"container_name": "/x"}}):
            with self.subTest(layer=layer), self.assertRaises(config.ConfigError):
                config.validate_config(layer)
        with self.assertRaises(config.ConfigError):
            config.load_config(env={"BROWSER_PILOT_DEMO_MCP_SERVER": "playwright"})

    def test_sensitive_keys_and_urls(self):
        for key in ("Password", "COOKIE", "access_token", "Authorization", "headers", "secret"):
            with self.assertRaises(config.ConfigError) as exc:
                config.validate_config({"demo": {key: "private-value"}})
            self.assertNotIn("private-value", str(exc.exception))
        userinfo = "user:private-value"
        for url in (f"http://{userinfo}@localhost", "file:///tmp", "http://host:65536",
                    "http://localhost/?%74oken=x", "http://localhost/#password=x",
                    "http://localhost/%0d", "https://localhost:0", "http://a\\b"):
            with self.assertRaises(config.ConfigError):
                config.validate_url(url)
        self.assertEqual(config.redact_url(f"https://{userinfo}@[::1]:8443/a?q=b#h"), "https://[::1]:8443")
        self.assertEqual(config.redact_url("bad"), "[redacted]")

    def test_url_secrets_in_query_and_hash_routes(self):
        keys = ("otp auth access_key api_key apikey key secret token password passwd pwd cookie "
                "session sid sig signature credential jwt bearer code passcode").split()
        for key in keys + ["accessKey", "access-key", "session_id", "%6ftp", "%256ftp"]:
            for prefix in ("?x=1&", "#", "#/view?"):
                with self.subTest(key=key, prefix=prefix), self.assertRaises(config.ConfigError):
                    config.validate_url("https://localhost/" + prefix + key.upper() + "=x")
        config.validate_url("https://localhost/?keyboard=1&design=light#/?decode=0")
        url = "https://user@localhost:7900/view?q=x#part"
        self.assertEqual(config.redact_url(url, keep_path=True), "https://localhost:7900/view")
        with self.assertRaises(config.ConfigError):
            config.validate_url(url)

    def test_url_routes_and_values_are_not_parameter_names(self):
        for suffix in ("#/auth/login", "?page=code", "#/auth/login?page=code",
                       "#/auth/login?next=/home?tab=1",
                       "?page=%63ode&next=%2Fauth%2Flogin", "?q=token#access_key",
                       "#/code?view=auth&label=access_key", "?next=%2F%3Fcode=x"):
            with self.subTest(suffix=suffix):
                config.validate_url("http://localhost:5173/" + suffix, project=True)

    def test_url_sensitive_parameter_names_including_encoded_keys(self):
        for suffix in ("?otp=123456", "#/login?access_key=xxx", "?auth=xxx", "?token=xxx",
                       "#access_token=x&next=/home?tab=1", "#otp=123&next=/a?b=1",
                       "?%6ftp=123456", "#/login?access%5Fkey=xxx", "?%61uth=xxx",
                       "?page=code&%74oken=xxx", "#/auth/login?%2561uth=", "?otp"):
            with self.subTest(suffix=suffix), self.assertRaises(config.ConfigError):
                config.validate_url("http://localhost:5173/" + suffix, project=True)

    def test_all_url_sources_reject_sensitive_values(self):
        for field in ("TEST_CDP_URL", "DEMO_CDP_URL", "VIEWER_URL", "VIEWER_BACKUP_URLS", "APP_URL"):
            with self.subTest(field=field), self.assertRaises(config.ConfigError):
                config.load_config(env={"BROWSER_PILOT_" + field: "http://localhost/#/?sid=x"})
        self.write(self.home, demo={"viewer_backup_urls": ["http://localhost/?code=x"]})
        with self.assertRaises(config.ConfigError):
            config.load_config(env={"BROWSER_PILOT_VIEWER_BACKUP_URLS": "[]"})

    def test_project_loopback_only_even_if_overridden(self):
        for url in ("http://localhost", "https://127.0.0.1:7900/", "http://[::1]"):
            config.validate_url(url, project=True)
        for url in ("https://example.invalid", "http://localhost.example.invalid",
                    "http://0.0.0.0", "https://[::]", "http://127.1"):
            with self.assertRaises(config.ConfigError):
                config.validate_url(url, project=True)
        external = "https://example.invalid"
        for layer in ({"demo": {"viewer_backup_urls": [external]}}, {"test": {"cdp_url": external}},
                      {"app": {"base_url": external}}, {"mcp": {"config_path": "//server/share"}}):
            path = self.write(self.project, **layer)
            for override in (None, path):
                with self.assertRaises(config.ConfigError):
                    config.load_config(project=self.project, config=override,
                                       env={"BROWSER_PILOT_APP_URL": "http://localhost"})

    def test_bad_json_missing_duplicate_version_and_size(self):
        file = self.home / "bad.json"
        for data in (b"{", b"{}", b'{"version":1,"version":1}', b"\xff", b"x" * (config.MAX_BYTES + 1)):
            file.write_bytes(data)
            with self.assertRaises(config.ConfigError):
                config.load_config(config=file, env={})
