# Browser Pilot 环境与诊断契约 v1

适用于 Codex、Antigravity 和 Python 3.11+ 标准库。诊断与模板预览在本地运行，无需安装 Python 包。真正操作浏览器前，宿主必须已加载对应 MCP。另见 [排障手册](troubleshooting.md)。

## 配置来源与双 MCP

[配置示例](../templates/config.example.json) 展示经回环隧道访问有头浏览器的配置。[JSON Schema](../schemas/config.schema.json) 定义结构，脚本还检查重复键、URL、跨字段关系和配置来源。每份文件是 UTF-8 JSON 对象，必须声明 `"version": 1`。其余字段可省略，拒绝未知字段。文件读取上限 1 MiB。

从低到高按字段合并，数组整体替换。每层单独校验，非法配置即使被上层覆盖也会报错。

1. 内置默认值。
2. 用户配置 `~/.browser-pilot/config.json`。
3. 仅当 doctor 显式提供 `--project <dir>` 时读取 `<project>/.browser-pilot/config.json`，不搜索当前目录或父目录。项目中的全部 URL（含备用地址）只允许 localhost、IPv4 回环和 IPv6 回环，拒绝网络共享路径。远程地址由用户配置或环境变量提供。
4. 下表中的环境变量。
5. 显式 CLI 参数。

`--config <path>` 优先于 `BROWSER_PILOT_CONFIG`。任一指定后，只读取该文件，跳过第 2、3 层的默认发现，保留默认值、环境变量与 CLI 覆盖。显式文件缺失属于错误。指定项目根且显式文件指向其项目配置时仍检查回环限制。只将受信任文件用作显式配置。相对文件路径按启动工作目录解析，可用 `~` 指示用户目录。

| 配置字段 | 默认值与用途 |
| --- | --- |
| `version` | 只能为整数 1 |
| `host` | `auto`，也可选 `codex` 或 `antigravity` |
| `mcp.config_path` | 空字符串，按宿主发现 MCP 文件。此字段只指定文件，不包含 MCP 启动参数 |
| `test.mcp_server` | `playwright`，无头测试 MCP |
| `test.cdp_url` | 空字符串，通常由 MCP 启动无头浏览器。指定时连接已有无头实例 |
| `demo.mcp_server` | `browser-live`，可见浏览器 MCP，与 test 名称必须不同 |
| `demo.cdp_url` | 空字符串，指定后检查有头实例 CDP |
| `demo.viewer_url` | 空字符串代表本机可见浏览器，远程演示填写 noVNC 观看页 |
| `demo.viewer_backup_urls` | 空数组 `[]`，备用观看 URL 供用户选择，诊断只探测主地址，不自动切换 |
| `demo.container_name` | 空字符串，供示例与人工定位使用。非空时以字母或数字开头，可含点、下划线和连字符 |
| `app.base_url` | 空字符串，指定后探测应用 TCP 端口 |
| `timeout_ms` | 整数 500..10000，默认 2000，受总预算限制 |
| `artifacts_dir` | `.browser-pilot/artifacts`，验收产物根目录 |

MCP 名称只含英文字母、数字、下划线和连字符。URL 使用 HTTP 或 HTTPS，禁止用户信息和敏感参数。不在文件、命令、URL、日志、截图或报告中传递密码、Cookie、Token、Authorization、Headers 等凭据。使用宿主独立管理认证。项目目录下的 `.browser-pilot/` 应由版本控制忽略。

所有 URL（含备用观看地址）均检查查询串、哈希路由中 `?` 后的查询串和 `#key=value` 形式的片段。敏感词仅匹配解码后的参数名，允许 `#/auth/login` 和 `?page=code`。参数名命中 `otp`、`auth`、`access_key`、`api_key`、`apikey`、`key`、`secret`、`token`、`password`、`passwd`、`pwd`、`cookie`、`session`、`sid`、`sig`、`signature`、`credential`、`jwt`、`bearer`、`code`、`passcode` 等敏感项或 URL 含用户信息时，返回 `INVALID_CONFIG`，不回显原值。播报观看地址时仅保留协议、主机、端口和必要路径。

## 环境变量

| 名称 | 字段或作用 |
| --- | --- |
| `BROWSER_PILOT_CONFIG` | 替代默认配置发现 |
| `BROWSER_PILOT_HOST` | `host` |
| `BROWSER_PILOT_MCP_CONFIG` | `mcp.config_path` |
| `BROWSER_PILOT_TEST_MCP_SERVER` | `test.mcp_server` |
| `BROWSER_PILOT_DEMO_MCP_SERVER` | `demo.mcp_server` |
| `BROWSER_PILOT_DEMO_CDP_URL` | `demo.cdp_url` |
| `BROWSER_PILOT_TEST_CDP_URL` | `test.cdp_url` |
| `BROWSER_PILOT_VIEWER_URL` | `demo.viewer_url` |
| `BROWSER_PILOT_VIEWER_BACKUP_URLS` | `demo.viewer_backup_urls`，建议用 JSON 字符串数组，简单地址可用逗号分隔，空值清空 |
| `BROWSER_PILOT_CONTAINER_NAME` | `demo.container_name` |
| `BROWSER_PILOT_APP_URL` | `app.base_url` |
| `BROWSER_PILOT_TIMEOUT_MS` | `timeout_ms`，十进制毫秒 |
| `BROWSER_PILOT_ARTIFACTS_DIR` | `artifacts_dir` |
| `BROWSER_PILOT_PYTHON` | 启动脚本使用的 Python 可执行文件路径，不加参数 |

## 命令行

在 Skill 根目录执行。Windows 使用 `scripts\browser-pilot.cmd`，POSIX 使用 `sh scripts/browser-pilot.sh`，也可直接使用 `python -B scripts/doctor.py`。

启动脚本依次检查 `BROWSER_PILOT_PYTHON` 指定的解释器、用户目录（Windows 为 `%USERPROFILE%\.local\bin`，POSIX 为 `$HOME/.local/bin`）和 PATH。各处按 `python3.13`、`python3.12`、`python3.11`、`python3`、`python` 查找，Windows 使用对应的 .exe，最后还会尝试 PATH 中的 `py.exe -3`。跳过 WindowsApps，Windows 自动搜索排除当前工作目录。每个候选须通过 Python 3.11+ 探针，失败则继续。

找不到合格解释器时，两个入口均返回退出码 3。仅 `doctor --json` 向 stdout 输出一个 `NOT_INSTALLED` 对象，stderr 为空。此时只识别命令行中有效的 `--host` 和 `--mode`，默认分别为 `auto` 和 `all`，不读取配置。其他调用（含不带 `--json` 的 doctor 和所有 setup 调用）只向 stderr 提示 Python 3.11+ 要求，stdout 为空。

```text
doctor [--mode demo|test|all] [--host auto|codex|antigravity] [--project <dir>] [--config <path>] [--timeout-ms <ms>] [--json]
setup [--host codex|antigravity|all] [--output <dir>] [--config <path>]
```

`doctor` 默认为 `all`，仅检查选中模式和公共项。按以下顺序检查，严格零文件写入，无安装、启动、修改配置或创建产物的副作用。

1. 校验 Python 版本、配置和宿主。Codex 读取 `$CODEX_HOME/config.toml` 或 `~/.codex/config.toml` 中的 `mcp_servers` 表。Antigravity 读取 `~/.gemini/antigravity/mcp_config.json` 中的 `mcpServers`。自动模式下，自定义路径按 .toml 或 .json 识别，否则仅在默认文件唯一时选择。两个默认文件都存在时请显式选择宿主。
2. 目标 MCP 需要具备非空 command、url 或 serverUrl，且未设置 enabled=false 或 disabled=true。只读取配置，不执行 command 或 args，不输出启动参数、环境变量、原始异常或凭据。
3. CDP 直接 GET `/json/version`，最多接受 64 KiB JSON，检查非空字符串 Browser 和 Protocol-Version，禁止回显 webSocketDebuggerUrl。观看页只读最多 1 KiB，HTTP 2xx 代表可达，401/403 提示检查认证。HTTP 不跟随任何重定向，不使用环境代理。应用仅测试 TCP 连接，未提供端口时按 HTTP 80 或 HTTPS 443 处理。
4. 网络单项默认 2 秒，整个诊断预算 8 秒，包含 DNS 等待。超时按失败处理。观看端不可达时阻断远程演示，不降级到无头测试。可达后仍需核实观看画面与 MCP 所控实例一致。

### 状态与退出码

| 状态 | 含义 |
| --- | --- |
| `READY` | 所有必需检查通过，当前会话工具仍需核实 |
| `NOT_INSTALLED` | 未找到可用的 Python 3.11+ 解释器 |
| `NOT_CONFIGURED` | 宿主配置、MCP 注册或启用条件缺失 |
| `RELOAD_REQUIRED` | 宿主当前会话缺少已配置工具时使用的运行时状态。静态 doctor 无法获知工具列表，不凭文件时间推断重载 |
| `CONNECTION_FAILED` | CDP 校验或应用端口连接失败 |
| `VIEWER_UNREACHABLE` | 观看端未通过 HTTP 检查 |
| `INVALID_CONFIG` | 配置非法或命令行参数错误 |
| `UNKNOWN` | 宿主不唯一、读取超时或诊断异常 |
| `SKIPPED` | 未配置可选端点或缺少上游条件，非必需项不影响汇总 |

| 退出码 | 含义 |
| --- | --- |
| `0` | 必需检查全部通过，或预览、导出成功 |
| `1` | 环境阻断、宿主不确定或示例文件冲突 |
| `2` | 配置或命令行参数错误 |
| `3` | Python 不可用、脚本运行异常或导出 I/O 错误 |

汇总优先报告运行异常和配置错误，再取第一项必需检查失败。默认文本和 `--json` 使用同一结果。JSON 模式 stdout 仅输出单个对象，`runtime_verified` 固定为 false，`duration_ms` 为诊断耗时，未进入诊断时为 0。示例为参数错误时的完整结构。

```json
{
  "schema_version": 1,
  "host": "auto",
  "mode": "all",
  "status": "INVALID_CONFIG",
  "runtime_verified": false,
  "checks": [{"id": "cli", "status": "INVALID_CONFIG", "required": true, "message": "命令行参数无效。"}],
  "next_actions": ["doctor --help"],
  "duration_ms": 0
}
```

无可用解释器时，`doctor --json` 的默认输出如下。

```json
{
  "schema_version": 1,
  "host": "auto",
  "mode": "all",
  "status": "NOT_INSTALLED",
  "runtime_verified": false,
  "checks": [{"id": "python", "status": "NOT_INSTALLED", "required": true, "message": "Python 3.11+ required."}],
  "next_actions": ["Set BROWSER_PILOT_PYTHON to a Python 3.11+ executable."],
  "duration_ms": 0
}
```

## setup 模板与安全边界

默认 `--host all`，仅打印依赖、位置、渲染后的示例和下一步。预览含个人配置的非敏感路径和地址，对外分享前请核对。只有 `--output <dir>` 会创建目录和示例文件。先检查全部目标，再逐文件独占创建，遇到冲突拒绝覆盖。并发冲突或写入中断时可能保留已生成的部分文件。不会直接改写真实配置。

setup 补齐演示 CDP 默认值后，按主机与有效端口比较两端地址。回环地址视为同一主机，路径、查询串和片段不用于区分浏览器。地址相同则退出码为 2，不预览也不写文件。请配置独立实例，或留空测试 CDP 让 MCP 启动无头浏览器。此检查不解析 DNS 或探测代理背后的实例。预览与导出的示例 URL 会移除查询串和片段，依赖非敏感路由参数时请在手动合并前核对。

- [Antigravity JSON](../templates/antigravity.mcp.json.tmpl) 与 [Codex TOML](../templates/codex.mcp.toml.tmpl) 的命令默认为已安装的 `playwright-mcp`。请按本机实际可执行文件调整。默认测试参数为 `--headless`，指定测试 CDP 后改接该端点。演示示例未指定 CDP 时使用本机 9222。
- [Compose 示例](../templates/docker-compose.live.yml.tmpl) 要求手动选择提供 CDP 和 noVNC 的可信镜像并设置 BROWSER_IMAGE。容器名缺省使用配置示例值。端口 9222 仅绑定 127.0.0.1，7900 默认也只绑定回环，远程观看通过受限内网隧道并配置认证。请核实实际镜像的端口和可见浏览器启动参数。
- 输出文件名为 `config.example.json`、`docker-compose.live.yml` 和所选宿主的 `antigravity.mcp.json`、`codex.mcp.toml`。手动合并后重载客户端，运行 doctor 并验证当前会话工具。
- 模板占位符白名单为 `{{TEST_MCP_SERVER}}`、`{{DEMO_MCP_SERVER}}`、`{{MCP_COMMAND}}`、`{{CDP_URL}}`、`{{VIEWER_URL}}`、`{{APP_URL}}`、`{{CONTAINER_NAME}}`、`{{ARTIFACTS_DIR}}`。只替换模板使用的字段，字符串安全转义，JSON 与 TOML 导出前重新解析。

## 产物

实际验收按项目根目录解析相对的 `artifacts_dir`，每次创建独立目录 `<artifacts_dir>/YYYYMMDD-HHMMSS-<short-id>/`。其中 `report.md` 记录结论、实际证据和未覆盖项，`screenshots/` 存放已脱敏截图。doctor 和 setup 不生成验收产物。
