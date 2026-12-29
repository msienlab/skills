"""Read-only Browser Pilot diagnostics and setup entry point."""

import sys

sys.dont_write_bytecode = True

import argparse
import http.client
import json
import os
from pathlib import Path
from queue import Empty, Queue
import socket
from threading import Thread
from time import monotonic
from urllib.parse import urlsplit

from config import ConfigError, HOSTS, load_config, read_limited, unique_keys

MODES = ("demo", "test", "all")
STATUSES = ("READY", "NOT_INSTALLED", "NOT_CONFIGURED", "RELOAD_REQUIRED",
            "CONNECTION_FAILED", "VIEWER_UNREACHABLE", "INVALID_CONFIG", "UNKNOWN", "SKIPPED")
EXIT_CODES = {"success": 0, "blocked": 1, "invalid": 2, "error": 3}
BUDGET = 8.0
MAX_HTTP = 65536
ACTIONS = {
    "NOT_INSTALLED": "确认已安装 Python 3.11+。",
    "NOT_CONFIGURED": "运行 setup 预览配置，手动注册并启用目标 MCP。",
    "RELOAD_REQUIRED": "重载宿主并确认当前会话可见目标工具。",
    "CONNECTION_FAILED": "检查 CDP 或应用服务的监听地址、端口及通道。",
    "VIEWER_UNREACHABLE": "检查观看服务、认证和安全隧道，恢复画面后再演示。",
    "INVALID_CONFIG": "按 references/environment.md 检查配置格式与权限。",
    "UNKNOWN": "显式指定 --host 并检查配置路径和运行环境。",
}


def bounded(seconds, operation, *args):
    """Bound even name resolution and trickling HTTP responses, not only socket idle time."""
    if seconds <= 0:
        raise TimeoutError
    queue = Queue(maxsize=1)

    def worker():
        try:
            queue.put((True, operation(*args)))
        except Exception as exc:
            queue.put((False, exc))

    Thread(target=worker, daemon=True).start()
    try:
        ok, value = queue.get(timeout=seconds)
    except Empty:
        raise TimeoutError from None
    if not ok:
        raise value
    return value


def read_mcp(cfg):
    import tomllib

    host = cfg["host"]
    custom = cfg["mcp"]["config_path"]
    paths = {
        "codex": Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser() / "config.toml",
        "antigravity": Path.home() / ".gemini/antigravity/mcp_config.json",
    }
    if host == "auto":
        if custom:
            host = {".toml": "codex", ".json": "antigravity"}.get(Path(custom).suffix.lower())
            if not host:
                return "auto", "UNKNOWN", {}
        else:
            found = [name for name, path in paths.items() if path.is_file()]
            if len(found) != 1:
                return "auto", "UNKNOWN" if found else "NOT_CONFIGURED", {}
            host = found[0]
    path = Path(custom).expanduser() if custom else paths[host]
    if not path.exists():
        return host, "NOT_CONFIGURED", {}
    try:
        raw = read_limited(path)
        if host == "codex":
            servers = tomllib.loads(raw).get("mcp_servers", {})
        else:
            doc = json.loads(raw, object_pairs_hook=unique_keys)
            if not isinstance(doc, dict):
                raise ConfigError
            servers = doc.get("mcpServers", {})
        if not isinstance(servers, dict):
            raise ConfigError
        # Discard commands, arguments, environment and credentials at the boundary.
        states = {}
        for key in ("demo", "test"):
            entry = servers.get(cfg[key]["mcp_server"])
            if entry is None:
                states[key] = "NOT_CONFIGURED"
            elif not isinstance(entry, dict) or any(
                type(entry[k]) is not bool for k in ("enabled", "disabled") if k in entry
            ):
                states[key] = "INVALID_CONFIG"
            elif entry.get("disabled") or not entry.get("enabled", True):
                states[key] = "NOT_CONFIGURED"
            elif not any(isinstance(entry.get(k), str) and entry[k].strip()
                         for k in ("command", "url", "serverUrl")):
                states[key] = "NOT_CONFIGURED"
            else:
                states[key] = "READY"
        return host, "READY", states
    except (OSError, ValueError, RecursionError, OverflowError):
        return host, "INVALID_CONFIG", {}


def probe(kind, url, timeout):
    parts = urlsplit(url)
    secure = parts.scheme == "https"
    port = parts.port or (443 if secure else 80)
    if kind == "app":
        with socket.create_connection((parts.hostname, port), timeout=timeout):
            return "READY", "应用 TCP 端口可连接。"
    # Direct connections only. No proxy settings, credentials, cookies or redirects.
    client = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    conn = client(parts.hostname, port, timeout=timeout)
    try:
        path = parts.path or "/"
        if kind == "cdp":
            path = path.rstrip("/")
            if not path.endswith("/json/version"):
                path += "/json/version"
        if parts.query:
            path += "?" + parts.query
        conn.request("GET", path, headers={"Connection": "close"})
        with conn.getresponse() as response:
            if kind == "viewer":
                response.read(1024)
                if response.status in (401, 403):
                    return "VIEWER_UNREACHABLE", f"观看端 HTTP {response.status}，请先确认认证权限。"
                if 200 <= response.status < 300:
                    return "READY", "观看端 HTTP 可达，画面与实例仍需人工确认。"
                return "VIEWER_UNREACHABLE", "观看端未返回成功状态，不跟随重定向。"
            if response.status != 200:
                raise ValueError
            data = response.read(MAX_HTTP + 1)
            if len(data) > MAX_HTTP:
                raise ValueError
            doc = json.loads(data.decode("utf-8"))
            if not isinstance(doc, dict) or not all(
                isinstance(doc.get(k), str) and doc[k].strip() for k in ("Browser", "Protocol-Version")
            ):
                raise ValueError
            return "READY", "CDP 版本响应有效。"
    finally:
        conn.close()


def diagnose(args):
    start = monotonic()
    checks = []
    host, modes = args.host or "auto", MODES[:2] if args.mode == "all" else (args.mode,)

    def add(key, status, message, required=True):
        checks.append(dict(id=key, status=status, required=required, message=message))

    def finish(error=False):
        issues = [c["status"] for c in checks if c["required"] and c["status"] != "READY"]
        if error:
            status, code = issues[-1], "error"
        elif "INVALID_CONFIG" in issues:
            status, code = "INVALID_CONFIG", "invalid"
        elif issues:
            status, code = issues[0], "blocked"
        else:
            status, code = "READY", "success"
        actions = list(dict.fromkeys(ACTIONS[s] for s in issues))
        if not issues:
            actions.append("请在当前会话确认 MCP 工具可见，缺失时重载宿主。")
        return dict(schema_version=1, host=host, mode=args.mode, status=status,
                    runtime_verified=False, checks=checks, next_actions=actions,
                    duration_ms=round((monotonic() - start) * 1000)), EXIT_CODES[code]

    def remaining():
        return BUDGET - (monotonic() - start)

    if sys.version_info < (3, 11):
        add("python", "NOT_INSTALLED", "需要 Python 3.11+。")
        return finish(True)
    add("python", "READY", "Python 3.11+")
    try:
        cfg = bounded(remaining(), lambda: load_config(
            project=args.project, config=args.config, host=args.host, timeout_ms=args.timeout_ms))
        host = cfg["host"]
        add("config", "READY", "配置校验通过。")
        timeout = cfg["timeout_ms"] / 1000
        host, state, states = bounded(min(timeout, remaining()), read_mcp, cfg)
        add("host", state, {
            "READY": "已读取宿主配置。",
            "NOT_CONFIGURED": "未找到宿主配置。",
            "UNKNOWN": "无法唯一识别宿主，请指定 --host。",
            "INVALID_CONFIG": "宿主配置不可读或格式错误。",
        }[state])
    except ConfigError as exc:
        add("config", "INVALID_CONFIG", str(exc))
        return finish()
    except TimeoutError:
        add("configuration", "UNKNOWN", "读取配置超时。")
        return finish()
    except Exception:
        add("environment", "UNKNOWN", "诊断环境异常。")
        return finish(True)

    def network(key, kind, url):
        if not url:
            msg = "本机可见浏览器，无需远程观看端。" if kind == "viewer" else "未配置该端点。"
            add(key, "SKIPPED", msg, False)
            return
        limit = min(timeout, remaining())
        try:
            status, message = bounded(limit, probe, kind, url, limit)
        except (OSError, http.client.HTTPException, ValueError, RecursionError, OverflowError):
            status = "VIEWER_UNREACHABLE" if kind == "viewer" else "CONNECTION_FAILED"
            message = "总预算耗尽。" if limit <= 0 else "连接超时、响应无效或端点不可达。"
        add(key, status, message)

    for mode in modes:
        if state == "READY":
            result = states[mode]
            add(mode + ".mcp", result, {
                "READY": "目标 MCP 已配置且启用，未验证会话加载状态。",
                "NOT_CONFIGURED": "目标 MCP 缺失、禁用或缺少启动配置。",
                "INVALID_CONFIG": "目标 MCP 配置格式错误。",
            }[result])
        else:
            add(mode + ".mcp", "SKIPPED", "宿主配置不可用。", False)
        network(mode + ".cdp", "cdp", cfg[mode]["cdp_url"])
        if mode == "demo":
            network("demo.viewer", "viewer", cfg["demo"]["viewer_url"])
    network("app", "app", cfg["app"]["base_url"])
    return finish()


def print_report(report, as_json):
    if as_json:
        print(json.dumps(report, ensure_ascii=True))
        return
    print(f"{report['host']} / {report['mode']}  {report['status']}  "
          f"{report['duration_ms']} ms  runtime_verified=false")
    for check in report["checks"]:
        print(f"{check['id']}  {check['status']}  {check['message']}")
    for action in report["next_actions"]:
        print("- " + action)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse errors may quote arbitrary user input.
        self.exit(2, "Invalid arguments. See --help.\n")


def main(argv=None):
    parser = Parser(prog="browser-pilot", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", allow_abbrev=False)
    doctor.add_argument("--mode", choices=MODES, default="all")
    doctor.add_argument("--host", choices=HOSTS)
    doctor.add_argument("--project")
    doctor.add_argument("--config")
    doctor.add_argument("--timeout-ms", type=int)
    doctor.add_argument("--json", action="store_true")
    setup = commands.add_parser("setup", allow_abbrev=False)
    setup.add_argument("--host", choices=(*HOSTS[1:], "all"), default="all")
    setup.add_argument("--output")
    setup.add_argument("--config")
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code == 2 and argv[:1] == ["doctor"] and "--json" in argv:
            print_report(dict(schema_version=1, host="auto", mode="all", status="INVALID_CONFIG",
                              runtime_verified=False, checks=[dict(id="cli", status="INVALID_CONFIG",
                              required=True, message="命令行参数无效。")],
                              next_actions=["doctor --help"], duration_ms=0), True)
            return 2
        raise
    if args.command == "setup":
        if sys.version_info < (3, 11):
            print("Python 3.11+ required.", file=sys.stderr)
            return 3
        from setup import run
        return run(args)
    try:
        report, code = diagnose(args)
    except Exception:
        report = dict(schema_version=1, host=args.host or "auto", mode=args.mode,
                      status="UNKNOWN", runtime_verified=False, checks=[],
                      next_actions=[ACTIONS["UNKNOWN"]], duration_ms=0)
        code = 3
    print_report(report, args.json)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
