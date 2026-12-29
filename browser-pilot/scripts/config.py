"""Browser Pilot v1 configuration. No network, shell expansion or file creation."""

import copy
import ipaddress
import json
import os
from pathlib import Path
import re
from urllib.parse import parse_qsl, unquote, urlsplit

HOSTS = ("auto", "codex", "antigravity")
DEFAULTS = {
    "version": 1,
    "host": "auto",
    "mcp": {"config_path": ""},
    "test": {"mcp_server": "playwright", "cdp_url": ""},
    "demo": {"mcp_server": "browser-live", "cdp_url": "", "viewer_url": "",
             "viewer_backup_urls": [], "container_name": ""},
    "app": {"base_url": ""},
    "timeout_ms": 2000,
    "artifacts_dir": ".browser-pilot/artifacts",
}
ENV_FIELDS = {
    "BROWSER_PILOT_HOST": "host",
    "BROWSER_PILOT_MCP_CONFIG": "mcp.config_path",
    "BROWSER_PILOT_TEST_MCP_SERVER": "test.mcp_server",
    "BROWSER_PILOT_DEMO_MCP_SERVER": "demo.mcp_server",
    "BROWSER_PILOT_DEMO_CDP_URL": "demo.cdp_url",
    "BROWSER_PILOT_TEST_CDP_URL": "test.cdp_url",
    "BROWSER_PILOT_VIEWER_URL": "demo.viewer_url",
    "BROWSER_PILOT_VIEWER_BACKUP_URLS": "demo.viewer_backup_urls",
    "BROWSER_PILOT_CONTAINER_NAME": "demo.container_name",
    "BROWSER_PILOT_APP_URL": "app.base_url",
    "BROWSER_PILOT_TIMEOUT_MS": "timeout_ms",
    "BROWSER_PILOT_ARTIFACTS_DIR": "artifacts_dir",
}
ENV_NAMES = set(ENV_FIELDS) | {"BROWSER_PILOT_CONFIG", "BROWSER_PILOT_PYTHON"}
SENSITIVE = re.compile(
    r"pass(?:word|wd|phrase)?|pwd|cookie|token|authorization|headers?|secret|"
    r"api[-_]?key|credential|session[-_]?id|signature|bearer|密码|口令", re.I
)
URL_SENSITIVE = re.compile(
    r"(?<![a-z0-9])(?:otp|auth|access[-_]?key|key|session|sid|sig|jwt|code)(?![a-z0-9])",
    re.I,
)
SERVER = r"[A-Za-z0-9_-]+"
CONTAINER = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
MAX_BYTES = 1024 * 1024


class ConfigError(ValueError):
    """Only static text or field names from DEFAULTS may appear in messages."""


def redact_url(url, *, keep_path=False):
    """Drop userinfo, query and fragment. Only templates need the endpoint path."""
    try:
        parts = urlsplit(url)
        name = parts.hostname
        if not name or parts.scheme not in ("http", "https") or re.search(r"[\\%\s]", name):
            return "[redacted]"
        host = f"[{name}]" if ":" in name else name
        origin = f"{parts.scheme}://{host}" + (f":{parts.port}" if parts.port else "")
        return origin + parts.path if keep_path else origin
    except (ValueError, TypeError, AttributeError):
        return "[redacted]"


def sensitive_parameters(parts):
    fragment = parts.fragment
    # Bare fragment parameters (#key=value) may contain '?' inside values;
    # classify before splitting on '?'.
    first_key = fragment.partition("=")[0]
    if "=" in fragment and "/" not in first_key and "?" not in first_key:
        fragment_query = fragment
    else:
        _, _, fragment_query = fragment.partition("?")
    for query in (parts.query, fragment_query):
        for key, _ in parse_qsl(query, keep_blank_values=True):
            # parse_qsl decodes once. Bound further decoding to the key alone.
            for _ in range(2):
                decoded = unquote(key)
                if decoded == key:
                    break
                key = decoded
            if SENSITIVE.search(key) or URL_SENSITIVE.search(key):
                return True
    return False


def validate_url(url, project=False):
    try:
        p = urlsplit(url)
        host = p.hostname
        if (p.scheme not in ("http", "https") or not host or p.username is not None
                or "\\" in url or re.search(r"\s", url) or "%" in host or p.port == 0
                or p.netloc.endswith(":") or sensitive_parameters(p)
                or re.search(r"[\x00-\x1f\x7f]", unquote(url))):
            raise ValueError
        if project and host != "localhost" and not ipaddress.ip_address(host).is_loopback:
            raise ValueError
    except ValueError:
        raise ConfigError("URL 无效、含凭据或项目地址非回环。") from None


def validate_config(data, *, project=False):
    """Validate a partial layer before merging. Never let overrides hide unsafe fields."""
    def check(obj, defaults, prefix=""):
        if not isinstance(obj, dict):
            raise ConfigError("配置层必须为对象。")
        for key, value in obj.items():
            if SENSITIVE.search(key):
                raise ConfigError("禁止敏感配置字段。")
            if key not in defaults:
                raise ConfigError("存在未知配置字段。")
            field = prefix + key
            if type(value) is not type(defaults[key]):
                raise ConfigError(f"{field} 类型错误。")
            if isinstance(value, dict):
                check(value, defaults[key], field + ".")
                continue
            if isinstance(value, str) and (re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", value)
                                           or value != value.strip()):
                raise ConfigError(f"{field} 含无效字符。")
            if key == "version" and value != 1:
                raise ConfigError("version 必须为 1。")
            if key == "host" and value not in HOSTS:
                raise ConfigError("host 无效。")
            if key == "timeout_ms" and not 500 <= value <= 10000:
                raise ConfigError("timeout_ms 必须在 500..10000。")
            if key == "mcp_server" and not re.fullmatch(SERVER, value):
                raise ConfigError(f"{field} 名称无效。")
            if key == "container_name" and value and not re.fullmatch(CONTAINER, value):
                raise ConfigError("demo.container_name 无效。")
            if key == "artifacts_dir" and not value:
                raise ConfigError("artifacts_dir 不可为空。")
            if key in ("config_path", "artifacts_dir") and project:
                if value.replace("\\", "/").startswith("//") or "://" in value:
                    raise ConfigError("项目禁止远程路径。")
            if key.endswith("_url") and value:
                validate_url(value, project)
            if key == "viewer_backup_urls":
                for url in value:
                    if not isinstance(url, str) or not url or re.search(r"[\ud800-\udfff]", url):
                        raise ConfigError("备用观看地址无效。")
                    validate_url(url, project)
    check(data, DEFAULTS)


def read_limited(path):
    if not path.is_file():
        raise ConfigError("配置文件不存在或不可读。")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ConfigError("配置文件超过 1 MiB。")
    return raw.decode("utf-8-sig")


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ConfigError("配置字段重复。")
    return obj


def load_config(*, project=None, config=None, host=None, timeout_ms=None, env=None):
    env = os.environ if env is None else env
    result = copy.deepcopy(DEFAULTS)

    def merge(layer, local=False):
        validate_config(layer, project=local)
        for key, value in layer.items():
            if isinstance(value, dict):
                result[key].update(value)
            else:
                result[key] = value

    try:
        override = config if config is not None else env.get("BROWSER_PILOT_CONFIG")
        relative = Path(".browser-pilot/config.json")
        root = Path(project).expanduser() if project is not None else None
        if root is not None and not root.is_dir():
            raise ConfigError("项目根目录无效。")
        if override is not None:
            path = Path(override).expanduser()
            sources = [(path, root is not None and path.resolve() == (root / relative).resolve())]
        else:
            sources = [(Path.home() / relative, False)]
            if root is not None:
                sources.append((root / relative, True))
        for path, local in sources:
            if override is None and not path.exists():
                continue
            layer = json.loads(read_limited(path), object_pairs_hook=unique_keys)
            if not isinstance(layer, dict) or "version" not in layer:
                raise ConfigError("配置文件必须声明 version。")
            merge(layer, local)

        layer = {}
        for name, field in ENV_FIELDS.items():
            if name not in env:
                continue
            value = env[name]
            if field == "timeout_ms":
                value = int(value)
            elif field == "demo.viewer_backup_urls":
                value = json.loads(value) if value.lstrip().startswith("[") else (
                    [item.strip() for item in value.split(",")] if value else [])
            section, dot, key = field.partition(".")
            if dot:
                layer.setdefault(section, {})[key] = value
            else:
                layer[section] = value
        merge(layer)
        merge({k: v for k, v in {"host": host, "timeout_ms": timeout_ms}.items() if v is not None})
        if result["test"]["mcp_server"] == result["demo"]["mcp_server"]:
            raise ConfigError("demo 和 test 必须映射不同的 MCP。")
        return result
    except ConfigError:
        raise
    except (OSError, ValueError, RuntimeError, OverflowError):
        raise ConfigError("无法读取配置，请检查路径、UTF-8 JSON 和环境变量。") from None
