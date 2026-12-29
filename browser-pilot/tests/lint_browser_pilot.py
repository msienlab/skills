"""Offline Browser Pilot contract checks. Run from any working directory."""

import ast
import ipaddress
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib.parse import unquote

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

FILES = set("""
SKILL.md README.md LICENSE agents/openai.yaml
references/mode-live-demo.md references/mode-headless-test.md
references/global-prompt.md references/troubleshooting.md references/environment.md
schemas/config.schema.json templates/config.example.json
templates/antigravity.mcp.json.tmpl templates/codex.mcp.toml.tmpl templates/docker-compose.live.yml.tmpl
scripts/browser-pilot.sh scripts/browser-pilot.cmd scripts/config.py scripts/doctor.py scripts/setup.py
tests/test_config.py tests/test_doctor.py tests/test_setup.py tests/lint_browser_pilot.py
""".split())
STATUSES = set("READY NOT_INSTALLED NOT_CONFIGURED RELOAD_REQUIRED CONNECTION_FAILED "
               "VIEWER_UNREACHABLE INVALID_CONFIG UNKNOWN SKIPPED".split())
SLOTS = set("TEST_MCP_SERVER DEMO_MCP_SERVER MCP_COMMAND CDP_URL VIEWER_URL APP_URL "
            "CONTAINER_NAME ARTIFACTS_DIR".split())
FORBIDDEN = {
    "私人容器": r"bao[s]tudio-browser",
    "个人绝对路径": r"(?i)(?<!\w)(?:[A-Z]:[\\/]|/(?:home|Users|root)/)[\w.-]+",
    "隐式安装": r"(?i)\b(?:uv\s+(?:run|sync)|(?:pip3?|npm|pnpm|yarn|brew|apt(?:-get)?)\s+"
               r"(?:install|add|i)\b|npx\s+(?:-y|--yes)\b|playwright\s+install\b)",
    "凭据": r"(?i)(?:\b(?:password|passwd|cookie|token|authorization|api[_-]?key|secret)"
            r"""["']?\s*[:=]\s*["']?[^\s,}"']{5,}|https?://[^\s/]+:[^\s/]+@|"""
            r"bearer\s+[\w.-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:sk-|ghp_)[\w-]{18,})",
}


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def inspect_file(name, source):
    for category, pattern in FORBIDDEN.items():
        match = re.search(pattern, source)
        if match:
            line = source.count("\n", 0, match.start()) + 1
            raise ValueError(f"{name}:{line} {category}")
    for value in re.findall(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])", source):
        ip = ipaddress.ip_address(value)
        check(ip.is_loopback or ip.is_unspecified, f"{name} 非回环 IP")
    if name.endswith(".md"):
        for link in re.findall(r"\]\(([^)\s]+)(?:\s+[^)]*)?\)", source):
            if link.startswith(("https://", "http://", "mailto:", "#")):
                continue
            relative = unquote(link.split("#")[0])
            target = ((ROOT / name).parent / relative).resolve()
            check(target.is_relative_to(ROOT) and target.exists(), f"{name} 相对链接无效")
    if name.endswith(".py"):
        tree = ast.parse(source, filename=name, feature_version=(3, 11))
        compile(tree, name, "exec")
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            elif isinstance(node, ast.Import):
                modules = [item.name for item in node.names]
            else:
                continue
            for module in modules:
                top = module.partition(".")[0]
                check(top in sys.stdlib_module_names or top in {"config", "doctor", "setup"},
                      f"{name} 非标准库导入 {top}")


def schema_check(schema, example, defaults, doc, prefix=""):
    check(schema["type"] == "object" and schema["additionalProperties"] is False, "对象约束")
    check(schema["properties"].keys() == defaults.keys() == example.keys(), prefix + "字段不一致")
    for key, default in defaults.items():
        field = prefix + key
        spec = schema["properties"][key]
        if isinstance(default, dict):
            schema_check(spec, example[key], default, doc, field + ".")
            continue
        check(f"| `{field}` |" in doc, field + " 未记录")
        expected = {str: "string", list: "array", int: "integer"}[type(default)]
        check(spec["type"] == expected and spec["default"] == default, field + " 类型或默认值不一致")
        if "pattern" in spec:
            check(re.fullmatch(spec["pattern"], example[key]) is not None, field + " 示例不匹配")
        if isinstance(default, list):
            check(spec["items"]["type"] == "string", field + " 元素类型不一致")


def check_compose(source, container):
    """Parse the template's deliberately small YAML subset without a YAML dependency."""
    lines = [line for line in source.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    check(lines[:2] == ["services:", "  browser:"] and len(lines) == 8, "Compose 服务结构")
    fields = {}
    for line in lines[2:5]:
        key, sep, value = line.partition(": ")
        check(sep and key.startswith("    "), "Compose 字段缩进")
        fields[key[4:]] = json.loads(value)
    check(set(fields) == {"image", "container_name", "shm_size"} and
          all(isinstance(v, str) and v for v in fields.values()), "Compose 字段")
    check(fields["container_name"] == container and lines[5] == "    ports:", "Compose 容器或端口")
    check(all(line.startswith("      - ") for line in lines[6:]), "Compose 端口缩进")
    check([json.loads(line[8:]) for line in lines[6:]] ==
          ["127.0.0.1:9222:9222", "127.0.0.1:7900:7900"], "Compose 端口映射")


def main():
    for name in sorted(FILES):
        check((ROOT / name).is_file(), "缺少 " + name)
    sources = {}
    for directory in ("", "scripts", "agents", "references", "templates", "schemas", "tests"):
        for path in (ROOT / directory).iterdir():
            if not path.is_file():
                continue
            name = path.relative_to(ROOT).as_posix()
            raw = path.read_bytes()
            source = raw.decode("utf-8")
            check(not source.startswith("\ufeff"), f"{name} UTF-8 BOM")
            if name.endswith(".sh"):
                check(b"\r" not in raw and raw.endswith(b"\n") and raw.startswith(b"#!/bin/sh\n"),
                      "POSIX 入口必须纯 LF")
            inspect_file(name, source)
            sources[name] = source

    import config
    import doctor
    import setup

    skill = sources["SKILL.md"]
    check(re.search(r"(?m)^name: browser-pilot$", skill), "Skill 名称")
    check(doctor.MODES == ("demo", "test", "all"), "模式枚举")
    for mode, alias in (("demo", "live"), ("test", "headless")):
        check(f"`{mode}`" in sources["references/global-prompt.md"], "全局路由缺失 " + mode)
        for name in ("SKILL.md", "README.md", "agents/openai.yaml"):
            check(all(re.search(r"\b" + word + r"\b", sources[name]) for word in (mode, alias)),
                  f"{name} 缺少模式或别名 {mode}")
    for ext in ("cmd", "sh"):
        script = sources["scripts/browser-pilot." + ext]
        check(all(x in script for x in ("-B", "doctor.py", "BROWSER_PILOT_PYTHON",
                                        "%*" if ext == "cmd" else '"$@"')), ext + " 入口不一致")
        names = "python3.13 python3.12 python3.11 python3 python"
        check(names in script.replace(".exe", "") and ".local/bin" in script.replace("\\", "/"),
              ext + " 缺少用户目录或候选解释器顺序不符")
        check("sys.version_info >= (3, 11)" in script and "Python 3.11+ required" in script,
              ext + " 缺少版本探针或失败提示")
        if ext == "cmd":
            check(r"\System32\where.exe $PATH:" in script and
                  not re.search(r"(?i)\bwhere(?:\.exe)?\s+(?!\$PATH:)", script) and
                  "\\WindowsApps\\" in script, "Windows 入口必须限定 PATH 并跳过 WindowsApps")
    doc = sources["references/environment.md"]
    schema = json.loads(sources["schemas/config.schema.json"], object_pairs_hook=config.unique_keys)
    sample = json.loads(sources["templates/config.example.json"], object_pairs_hook=config.unique_keys)
    schema_check(schema, sample, config.DEFAULTS, doc)
    config.validate_config(sample, project=True)
    props = schema["properties"]
    check(schema["required"] == ["version"] and props["version"]["const"] == 1, "版本")
    check(tuple(props["host"]["enum"]) == config.HOSTS, "宿主枚举")
    check((props["timeout_ms"]["minimum"], props["timeout_ms"]["maximum"]) == (500, 10000), "超时范围")
    check(set(re.findall(r"\bBROWSER_PILOT_[A-Z_]+\b", doc)) == config.ENV_NAMES
          and len(config.ENV_NAMES) == 14, "环境变量")
    for name, field in config.ENV_FIELDS.items():
        check(f"| `{name}` | `{field}`" in doc, name + " 映射")
    labels = set(re.findall(r"(?m)^\| `([A-Z_0-9]+)` \|", doc)) - config.ENV_NAMES
    codes = {str(n) for n in doctor.EXIT_CODES.values()}
    check(set(doctor.STATUSES) == STATUSES and labels == STATUSES | codes, "状态与退出码")
    check(doctor.EXIT_CODES == {"success": 0, "blocked": 1, "invalid": 2, "error": 3}, "退出码")
    example, missing = map(json.loads, re.findall(r"```json\n(.*?)\n```", doc, re.S))
    check(example["schema_version"] == 1 and example["runtime_verified"] is False
          and set(example) == set("schema_version host mode status runtime_verified checks next_actions duration_ms".split())
          and set(example["checks"][0]) == {"id", "status", "required", "message"}, "诊断 JSON")
    check(missing == {**example, "host": "auto", "mode": "all", "status": "NOT_INSTALLED",
                      "checks": [{"id": "python", "status": "NOT_INSTALLED", "required": True,
                                  "message": "Python 3.11+ required."}],
                      "next_actions": ["Set BROWSER_PILOT_PYTHON to a Python 3.11+ executable."],
                      "duration_ms": 0}, "缺少 Python 时的诊断 JSON")
    for ext in ("cmd", "sh"):
        script = sources["scripts/browser-pilot." + ext]
        markers = (("BP_HOST=auto", "BP_MODE=all", "exit /b 3") if ext == "cmd"
                   else ("host=auto", "mode=all", "exit 3"))
        match = re.search(r"""(?:echo |printf ')(\{"schema_version".*\})""", script)
        check(match and all(x in script for x in ("--json", *markers)),
              ext + " 缺少解释器不可用时的 JSON 或退出码")
        payload = match[1]
        if ext == "cmd":
            payload = payload.replace("%BP_HOST%", "auto").replace("%BP_MODE%", "all")
        else:
            payload = payload % ("auto", "all")
        check(json.loads(payload, object_pairs_hook=config.unique_keys) == missing,
              ext + " 的 NOT_INSTALLED 输出与文档不一致")
    check(set(re.findall(r"\{\{(\w+)\}\}", doc)) == setup.PLACEHOLDERS == SLOTS, "占位符白名单")
    for name, source in sources.items():
        if name.endswith(".tmpl"):
            slots = set(re.findall(r"\{\{(.*?)\}\}", source))
            check(slots and slots <= SLOTS, name + " 占位符")
            remainder = re.sub(r"\{\{\w+\}\}", "", source)
            check("{{" not in remainder and "}}" not in remainder, name + " 占位符格式")
    rendered = setup.examples(sample, "all")
    for invalid in ({"test": {**sample["test"], "cdp_url": sample["demo"]["cdp_url"]}},
                    {"app": {"base_url": "http://localhost/#/?otp=x"}}):
        try:
            setup.examples({**sample, **invalid}, "all")
        except config.ConfigError:
            continue
        raise ValueError("模板未拒绝共用 CDP 或敏感 URL")
    check(all("{{" not in content for content in rendered.values()), "未替换占位符")
    codex = tomllib.loads(rendered["codex.mcp.toml"])["mcp_servers"]
    anti = json.loads(rendered["antigravity.mcp.json"])["mcpServers"]
    check(codex == anti and set(codex) == {"playwright", "browser-live"}, "MCP 模板不一致")
    check(codex["playwright"]["args"] == ["--headless"] and
          codex["browser-live"]["args"] == ["--cdp-endpoint", sample["demo"]["cdp_url"]], "模式参数")
    check_compose(rendered["docker-compose.live.yml"], sample["demo"]["container_name"])
    repo = ROOT.parent
    if (repo / ".gitignore").is_file() and (repo / "README.md").is_file():
        check(".browser-pilot/" in (repo / ".gitignore").read_text("utf-8").splitlines(), "缺少忽略规则")
        check("browser-pilot/README.md" in (repo / "README.md").read_text("utf-8"), "根目录缺少登记")
        check((repo / "LICENSE").read_text("utf-8").strip() == sources["LICENSE"].strip(), "许可不一致")
    print(f"PASS browser-pilot v1 | {len(sources)} files | 14 env | 9 statuses | 4 exit codes | dual MCP")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, SyntaxError, OSError, AttributeError) as exc:
        print("FAIL", exc if type(exc) is ValueError else type(exc).__name__, file=sys.stderr)
        sys.exit(1)
