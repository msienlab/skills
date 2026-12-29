# 常见异常排查手册（Troubleshooting）

执行 `demo` 或 `test` 受阻时，请**保留在当前任务工作目录**，直接使用 Skill 安装目录 `<skill-dir>` 的绝对路径调用只读诊断脚本（若当前任务明确指定了项目根目录、配置文件或宿主，务必透传 `--project` / `--config` / `--host`；切勿先切换目录后再传相对路径，否则相对路径会漂移）：

- Windows：`<skill-dir>\scripts\browser-pilot.cmd doctor --mode <demo|test|all> [--project <项目根目录>] [--config <路径>] [--host <codex|antigravity>] --json`
- Linux/macOS：`sh <skill-dir>/scripts/browser-pilot.sh doctor --mode <demo|test|all> [--project <项目根目录>] [--config <路径>] [--host <codex|antigravity>] --json`

> 完整状态枚举与退出码定义见 [environment.md](environment.md)。

---

## 1. 配置已写好，但当前会话看不到 MCP 工具（`RELOAD_REQUIRED` / `READY` 但运行时缺失）

- **原因**：`doctor` 只能静态检查宿主配置文件（`runtime_verified: false`）。向 Antigravity（`~/.gemini/antigravity/mcp_config.json`）或 Codex（`$CODEX_HOME/config.toml` / `~/.codex/config.toml`）新增或修改 MCP 配置后，当前已打开的客户端会话通常不会热加载新工具。
- **排查步骤**：
  1. 确认配置文件中的服务名称与 `~/.browser-pilot/config.json` 中 `test.mcp_server` / `demo.mcp_server` 一致，且未被设置为禁用；
  2. 重载或重启宿主客户端，开启新会话后再次确认工具列表；
  3. 若同时安装了 Antigravity 与 Codex，运行 `doctor --host antigravity` 或 `doctor --host codex` 消除宿主识别歧义；
  4. 若实际尚未安装对应 MCP 或浏览环境（`NOT_INSTALLED` / `NOT_CONFIGURED`），可先运行 `setup` 查看模板，或直接授权主 AI 按 [README.md](../README.md) 中的「AI 自动安装执行协议」先列变更清单确认后代为安装配置。

## 2. CDP 端点连接失败（`CONNECTION_FAILED`）

- **原因**：有头浏览器进程未启动、承载容器已停止、CDP 端口未监听，或网络拓扑不匹配（例如 MCP 运行在独立容器内时，`127.0.0.1` 指向的是 MCP 容器自身而非宿主机或浏览器容器）。
- **排查步骤**：
  1. 检查承载浏览器的容器或桌面进程是否正在运行（若配置了 `demo.container_name`，可针对性查看该容器日志与状态）；
  2. 在运行 MCP 的同一网络命名空间内测试 `GET <cdp_url>/json/version` 是否返回包含 `Browser` 与 `Protocol-Version` 的 JSON；
  3. **安全提醒**：CDP 端口（常见为 `9222`）拥有完整浏览器控制权，建议仅绑定 `127.0.0.1` 或受隔离容器内网，勿将其暴露到公网或 `0.0.0.0`。

## 3. 远程观看端不可达或打开黑屏（`VIEWER_UNREACHABLE`）

- **原因**：noVNC 服务未启动、防火墙或 VPN/内网隧道未连通、URL 端口或路径错误，或需要访问密码认证。
- **排查步骤**：
  1. 核对 `demo.viewer_url` 及 `demo.viewer_backup_urls` 是否指向当前可达的内网/VPN/隧道地址；
  2. 若 `doctor` 提示返回 `401/403`（需要认证），确认已按部署配置准备访问凭据（切勿将密码写入 `browser-pilot` 配置文件）；
  3. 若页面返回 HTTP 200 但画面黑屏，检查容器内 Xvfb、VNC 服务与浏览器进程是否均正常启动，查看容器日志排查内存或共享内存（`shm_size`）不足问题；
  4. **切记**：远程 `demo` 模式下观看端不可达必须阻断，严禁静默降级到无头浏览器。

## 4. MCP 操作的浏览器与观看画面不是同一个实例

- **现象**：`doctor` 显示 CDP 与观看端都正常，但 MCP 打开页面后观看窗口里毫无变化。
- **原因**：`browser-live` MCP 实际连接到了另起的本地无头实例，而没有连接到暴露在 noVNC 虚拟桌面中的那一个有头浏览器 CDP 实例。
- **核验与修复**：
  1. 让 `demo` MCP 打开一个带明确标识的测试页（如 `about:blank` 或本地测试页），肉眼确认观看窗口同步出现相同页面；
  2. 检查宿主 MCP 配置中的 CDP 连接参数是否准确指向有头浏览器实例的调试端点。

## 5. 本地开发服务未启动（`app.base_url` 探测失败）

- **现象**：浏览器打开目标地址报 `ERR_CONNECTION_REFUSED`，或 `doctor` 报告 `app` 端口不可达。
- **排查步骤**：
  1. 确认目标前端/全栈开发服务是否已在对应端口监听；
  2. 若尚未启动，先告知用户或按项目既有启动命令拉起开发服务，确认端口就绪后再执行 `demo` 或 `test`；
  3. 若浏览器运行在远程容器内而开发服务在宿主机上，注意容器内访问宿主机地址的映射方式，不能直接假设 `localhost` 互通。

## 6. 跨平台 Python 入口与脚本运行异常（退出码 `3`）

- **现象**：执行 `browser-pilot.cmd` 或 `browser-pilot.sh` 提示找不到 Python 3.11+。
- **排查步骤**：
  1. 确认本机已安装 Python 3.11 或更高版本（Windows 下注意避开 Microsoft Store 的 `WindowsApps\python.exe` 空壳）；
  2. 可通过环境变量 `BROWSER_PILOT_PYTHON` 显式指定真实 Python 可执行文件路径；
  3. Linux/macOS 下若提示无执行权限，运行 `chmod +x scripts/browser-pilot.sh`。

## 7. 配置校验失败（`INVALID_CONFIG`，退出码 `2`）

- 常见原因：JSON 语法错误、`version` 不是 `1`、`timeout_ms` 超出 `500..10000`、包含禁止的敏感字段（密码/Token/Cookie/Authorization/Headers），或**项目级配置**中出现了非回环远程地址（出于安全策略，远程地址须配置在用户级 `~/.browser-pilot/config.json` 或显式环境变量/CLI 参数中）。
