"""Preview or exclusively export standalone examples, never edit a host config."""

import copy
import ipaddress
import json
from pathlib import Path
import re
import socket
import tomllib
from urllib.parse import urlsplit

from config import ConfigError, load_config, redact_url, validate_config

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
PLACEHOLDERS = {
    "TEST_MCP_SERVER", "DEMO_MCP_SERVER", "MCP_COMMAND", "CDP_URL",
    "VIEWER_URL", "APP_URL", "CONTAINER_NAME", "ARTIFACTS_DIR",
}
HOST_FILES = {"codex": "codex.mcp.toml", "antigravity": "antigravity.mcp.json"}


def render(template, values):
    # All slots are inside double quotes. JSON escapes are also valid TOML
    # basic-string escapes for validated input (no control characters).
    def replace(match):
        key = match[1]
        if key not in PLACEHOLDERS or key not in values:
            raise ConfigError("模板含未知占位符。")
        return json.dumps(values[key], ensure_ascii=False)[1:-1]

    return re.sub(r"\{\{(.*?)\}\}", replace, template)


def cdp_address(url):
    """Compare listeners offline. A path or /json/version is not a separate browser."""
    parts = urlsplit(url)
    try:
        host = parts.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError:
        raise ConfigError("CDP 主机名无效。") from None
    try:
        # inet_aton also recognizes numeric loopback aliases such as 127.1, without DNS.
        address = ipaddress.ip_address(host if ":" in host else socket.inet_aton(host))
    except (OSError, ValueError):
        pass
    else:
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        host = "localhost" if address.is_loopback else str(address)
    return host, parts.port or (443 if parts.scheme == "https" else 80)


def examples(config, host):
    cfg = copy.deepcopy(config)
    sample = json.loads((TEMPLATES / "config.example.json").read_text(encoding="utf-8"))
    demo = cfg["demo"]
    for key in ("cdp_url", "container_name"):
        demo[key] = demo[key] or sample["demo"][key]
    validate_config(cfg)

    # Sanitize the shared copy before serializing either the config or MCP arguments.
    for section, key in (("test", "cdp_url"), ("demo", "cdp_url"),
                         ("demo", "viewer_url"), ("app", "base_url")):
        if cfg[section][key]:
            cfg[section][key] = redact_url(cfg[section][key], keep_path=True)
    demo["viewer_backup_urls"] = [redact_url(url, keep_path=True) for url in demo["viewer_backup_urls"]]
    endpoint = cfg["test"]["cdp_url"]
    if endpoint and cdp_address(endpoint) == cdp_address(demo["cdp_url"]):
        raise ConfigError("test 与 demo 的 CDP 地址相同，请为双模式配置独立浏览器实例。")

    values = {
        "TEST_MCP_SERVER": cfg["test"]["mcp_server"],
        "DEMO_MCP_SERVER": demo["mcp_server"],
        "MCP_COMMAND": "playwright-mcp",
        "CDP_URL": demo["cdp_url"],
        "VIEWER_URL": demo["viewer_url"],
        "APP_URL": cfg["app"]["base_url"],
        "CONTAINER_NAME": demo["container_name"],
        "ARTIFACTS_DIR": cfg["artifacts_dir"],
    }
    files = {"config.example.json": json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"}
    for name in [*HOST_FILES.values(), "docker-compose.live.yml"]:
        if host != "all" and name in HOST_FILES.values() and name != HOST_FILES[host]:
            continue
        template = (TEMPLATES / (name + ".tmpl")).read_text(encoding="utf-8")
        content = render(template, values)
        if endpoint and name in HOST_FILES.values():
            # A configured test endpoint must already run a headless browser.
            args = json.dumps(["--cdp-endpoint", endpoint], ensure_ascii=False)
            content = content.replace('["--headless"]', args, 1)
        if name.endswith(".json"):
            json.loads(content)
        elif name.endswith(".toml"):
            tomllib.loads(content)
        files[name] = content
    return files


def export(files, output):
    directory = Path(output).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    targets = [directory / name for name in files]
    if any(path.exists() or path.is_symlink() for path in targets):
        raise FileExistsError
    for path in targets:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(files[path.name])


def run(args):
    try:
        config = load_config(config=args.config)
        files = examples(config, args.host)
        print("需要 Python 3.11+、已安装的 Playwright MCP 可执行文件和浏览器。")
        print("用户配置 ~/.browser-pilot/config.json")
        if args.host != "antigravity":
            print("Codex  $CODEX_HOME/config.toml 或 ~/.codex/config.toml")
        if args.host != "codex":
            print("Antigravity  ~/.gemini/antigravity/mcp_config.json")
        print("未指定演示 CDP 时示例采用本机 9222。远程观看另需配置 viewer_url、镜像与安全通道。")
        print("示例 URL 已移除查询参数和片段。使用前请核对所需的非敏感路由参数。")
        if args.output is None:
            for name, content in files.items():
                print(f"\n--- {name} ---\n{content}")
            print("只读预览。可用 --output <dir> 导出示例。")
        else:
            export(files, args.output)
            print("已创建示例文件", ", ".join(files))
        print("请核对命令与端点，手动合并配置，重载宿主后运行 doctor 并确认工具可见。")
        return 0
    except ConfigError as exc:
        print(f"INVALID_CONFIG  {exc}")
        return 2
    except FileExistsError:
        print("目标已存在，拒绝覆盖。")
        return 1
    except (OSError, ValueError, RuntimeError):
        print("模板读取、解析或写入失败，请检查目录权限及已生成文件。")
        return 3
