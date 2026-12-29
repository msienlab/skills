# Browser Pilot — 浏览器实时演示与无头验收 Skill

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

`browser-pilot` 是一个面向 **Antigravity** 与 **Codex** 双端的浏览器领域专用 Skill：统一封装「实时可视化演示（`demo`）」与「无头自动化验收（`test`）」两大核心模式，并配套零第三方依赖（Python 3.11+ 标准库）的跨平台只读诊断脚本（`doctor`）与配置模板引导工具（`setup`）。

---

## 核心特性

- **双核心业务模式**：
  - **`demo` / `live`**：锁定可见有头浏览器 MCP（默认 `browser-live`），支持开场播报观看地址、1~2 秒节拍化模拟、完整人工接管状态机（扫码/验证码/高危操作自动暂停，恢复前重检页面状态），严禁静默降级为无头浏览器。
  - **`test` / `headless`**：锁定无头浏览器 MCP（默认 `playwright`），高效完成端到端 DOM 断言、Console/Network 报错采集、独立运行产物目录留证与结构化验收报告。
- **分层依赖治理（不越权、不静默安装）**：
  - **`doctor`**：严格零写入只读诊断，静态校验宿主配置文件、CDP 与观看端可达性，并输出统一 JSON（含 `runtime_verified: false`）与可读文本、自动脱敏凭据；是否需要重载（`RELOAD_REQUIRED`）由宿主 Agent 结合当前会话工具列表综合判定。
  - **`setup`**：默认零写入只读预览，显式传入 `--output <dir>` 时以独占防覆盖方式生成用户配置与双宿主 MCP / Docker 示例模板。
- **去硬编码与双端兼容**：个人网络地址、容器名与 MCP 映射全部外置到 `~/.browser-pilot/config.json` 或环境变量，开箱支持 Windows / Linux / macOS。
- **可扩展架构**：核心执行模式收敛为 `demo` 与 `test`，后续 `responsive`、`record`、`auth-state`、`project-flows` 作为正交维度扩展。

---

## 使用前准备（按场景分两档）

> **安装 Skill 本身零前置**：你可以先挂载 `browser-pilot`，再运行 `doctor` 查看当前环境缺什么。

### A 档：仅使用无头测试（`test` 模式，最低门槛）

1. 支持 Skill 与 MCP 的客户端（Antigravity 或 Codex）；
2. 已安装 Playwright MCP 及其运行时（例如全局安装的 `playwright-mcp` 命令，或通过 `npx @playwright/mcp` 运行所需的 Node.js / npm）与可用浏览器内核；`setup` 模板默认以 `playwright-mcp` 作为 `command` 示例，若使用 `npx @playwright/mcp` 只需将模板中的 `command` 调整为 `npx` 并将 `@playwright/mcp` 置于 `args` 首位；
3. 已在宿主客户端 MCP 配置中注册 `playwright`（或自定义名称并在 `~/.browser-pilot/config.json` 的 `test.mcp_server` 中映射），并**已重载/重启客户端**确认工具可见；
4. 当前项目或自定义产物目录具备写权限（用于保存截图与验收报告）。

*(无需 Docker、无需 Xvfb/noVNC、无需对外开放 CDP 端口)*

### B 档：同时使用实时可视化演示（`demo` 模式）

在 A 档基础上增加：

1. 有头可见浏览器环境：
   - **远程主机方案**：Docker + Xvfb + VNC/noVNC + Chromium CDP（可参考 `templates/docker-compose.live.yml.tmpl`）；
   - **本机桌面方案**：本机已打开的可见有头浏览器（此时 `demo.viewer_url` 可留空，不强制依赖 noVNC）。
2. 安全网络通路（远程方案）：用户通过 VPN / 内网 / SSH 隧道访问观看端（如 `:7900`）；CDP 控制端口（如 `:9222`）仅限本机回环或受隔离容器内网访问；
3. 已在宿主客户端注册连接到该有头实例的 `browser-live` MCP（或自定义名称并映射至 `demo.mcp_server`）并重载客户端；
4. 建议为演示环境准备独立浏览器数据目录，隔离登录态与个人数据。

---

## 安装与挂载

### 方式一：一句话让 AI 自动安装（推荐）

直接复制下面任意一句提示词发给你的主 AI 助手（Antigravity / Codex 等），由它按下方安装协议探测环境、展示变更清单并经你确认后自动完成挂载与配置：

- **仅安装 Skill + 无头测试环境（A 档，最常用）**：
  ```text
  帮我安装并配置好这个 skill（仅配置无头测试即可）：https://github.com/msienlab/skills/tree/main/browser-pilot
  ```
- **完整安装 Skill + 无头测试 + 实时可视化演示环境（B 档）**：
  ```text
  帮我安装并配置好这个 skill（包含无头测试和实时可视化演示环境）：https://github.com/msienlab/skills/tree/main/browser-pilot
  ```
- **已有 Skill，但 `doctor` 提示缺少依赖或未配置 MCP 时**：
  ```text
  按 browser-pilot 的安装协议，帮我检测并安装配置当前缺失的浏览器依赖与 MCP，修改宿主配置前先给我确认清单。
  ```

#### AI 自动安装执行协议（For AI Agents）

当用户通过上述提示词授权主 AI 安装或补装 `browser-pilot` 及其依赖时，请严格按以下 5 步执行：

1. **环境与运行位置探测**：
   - 先核实当前 Shell 所在机器是否为目标运行环境（若用户在本地客户端对话、但希望部署到远程主机，先确认远程执行方式或提示切到目标主机）；
   - 探测操作系统、Python 3.11+、Node.js、Docker（仅 B 档远程演示需要）以及已安装的宿主客户端（Antigravity / Codex）。
2. **确认安装范围**：
   - 若用户提示词未明确说明，用一句简短提问确认：① 挂载到哪些客户端（Antigravity / Codex / 双端）；② 选 **A 档（仅无头 `playwright`）** 还是 **B 档（含实时演示 `browser-live`）**；如为 B 档远程演示，确认观看地址或是否部署容器。
3. **变更清单确认（动手前必做）**：
   - 在修改任何宿主配置、安装软件包或启动容器前，向用户输出简洁的变更清单并等待确认，清单须包含：
     - 仓库克隆与 Skill 目录挂载路径；
     - 拟安装的运行依赖或容器（如 Playwright MCP 与浏览器内核，或参考 `templates/docker-compose.live.yml.tmpl` 的有头浏览器容器）；
     - 拟修改的宿主 MCP 配置文件路径（**强制先备份原文件再增量合并**，绝不覆盖用户其他 MCP）；
     - 端口与安全边界（CDP 端口 `9222` 仅绑定 `127.0.0.1` 或受隔离容器内网；noVNC 观看端口 `7900` 限定内网/VPN/隧道访问并配置访问保护，绝不默认暴露公网）。
4. **执行挂载与配置**：
   - 克隆或更新仓库并挂载 `browser-pilot` 到目标客户端技能目录（Linux/macOS 确保 `scripts/browser-pilot.sh` 可读可执行）；
   - 按确认清单安装缺失依赖、备份并增量写入 MCP 配置（参考 `setup` 模板，且若用户使用 `npx` 方式启动则按 A 档说明调整 `command`/`args`）；
   - 在用户主目录生成 `~/.browser-pilot/config.json`（参考 [templates/config.example.json](templates/config.example.json)，严禁写入密码、Cookie、Token 等敏感凭据）。
5. **诊断收尾与重载提醒**：
   - 运行只读 `doctor --mode <test|all> --json` 核验静态配置与端点状态；
   - **明确提醒用户**：新写入的 MCP 配置不会在当前对话中自动热加载，请**重启或重载一次 Antigravity / Codex**，新开会话后输入 `/browser-pilot doctor`（或 `$browser-pilot doctor`）即可完成验收。

### 方式二：手动安装

先克隆本仓库（如已克隆可跳过）：

### Windows (PowerShell)

```powershell
git clone https://github.com/msienlab/skills.git "$env:USERPROFILE\.agents\skills-repo"

# 挂载到 Antigravity
New-Item -ItemType Directory -Force "$env:USERPROFILE\.gemini\config\skills" | Out-Null
cmd /c mklink /J "$env:USERPROFILE\.gemini\config\skills\browser-pilot" "$env:USERPROFILE\.agents\skills-repo\browser-pilot"

# 挂载到 Codex
New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex\skills" | Out-Null
cmd /c mklink /J "$env:USERPROFILE\.codex\skills\browser-pilot" "$env:USERPROFILE\.agents\skills-repo\browser-pilot"
```

### Linux / macOS

```bash
git clone https://github.com/msienlab/skills.git "$HOME/.agents/skills-repo"

mkdir -p "$HOME/.gemini/config/skills" "$HOME/.codex/skills"
ln -s "$HOME/.agents/skills-repo/browser-pilot" "$HOME/.gemini/config/skills/browser-pilot"
ln -s "$HOME/.agents/skills-repo/browser-pilot" "$HOME/.codex/skills/browser-pilot"
chmod +x "$HOME/.agents/skills-repo/browser-pilot/scripts/browser-pilot.sh"
```

---

## 快速开始

### 1. 在对话中调用 Skill

- **Antigravity**：
  - `/browser-pilot doctor` — 诊断当前浏览器环境
  - `/browser-pilot setup` — 预览配置模板与准备步骤
  - `/browser-pilot test 验证登录表单提交并检查控制台报错` — 启动无头验收
  - `/browser-pilot demo 演示创建订单全流程，遇到扫码停下来让我操作` — 启动实时演示
- **Codex**：将前缀 `/browser-pilot` 替换为 `$browser-pilot` 即可。

### 2. 直接运行本地诊断与模板脚本

```powershell
# Windows
.\scripts\browser-pilot.cmd doctor --mode all
.\scripts\browser-pilot.cmd doctor --mode demo --json
.\scripts\browser-pilot.cmd setup --host all
.\scripts\browser-pilot.cmd setup --host antigravity --output .\bp-templates
```

```bash
# Linux / macOS
./scripts/browser-pilot.sh doctor --mode all
./scripts/browser-pilot.sh doctor --mode test --json
./scripts/browser-pilot.sh setup --host codex --output ./bp-templates
```

---

## 配置与契约概览

- **用户级配置**：`~/.browser-pilot/config.json`（参见示例 [templates/config.example.json](templates/config.example.json)）
- **项目级配置**：`<project>/.browser-pilot/config.json`（仅读取显式指定的项目根目录，且出于安全限制禁止在项目配置中指定非回环远程地址）
- **覆盖优先级**：`CLI 显式参数 > BROWSER_PILOT_* 环境变量 > 项目配置 > 用户配置 > 内置安全默认值`
- 完整 Schema、14 个环境变量、9 种诊断状态与 4 种退出码详见 [references/environment.md](references/environment.md)。
- 常见问题排查详见 [references/troubleshooting.md](references/troubleshooting.md)；可选全局路由提示词详见 [references/global-prompt.md](references/global-prompt.md)。

---

## 挂载后的 3 分钟真实环境实测清单

在具备真实双 MCP（`playwright` + `browser-live`）的目标环境中挂载本 Skill 后，建议按以下 4 步完成端到端冒烟：

1. **补全与诊断**：在 Antigravity 输入 `/browser-pilot doctor`（或在 Codex 输入 `$browser-pilot doctor`），确认补全正常且 `doctor` 正确识别两套 MCP 配置与端点状态；
2. **实例一致性核验**：执行 `/browser-pilot demo 打开一个本地测试页`，确认开场先给出观看地址与大纲、操作节奏清晰，且观看窗口实时同步显示 MCP 打开的页面；
3. **人工接管核验**：在演示过程中触发登录/扫码或主动要求接管，确认 AI 完全停止操作，回复“继续”后能重新读取最新页面状态继续；
4. **无头验收核验**：执行 `/browser-pilot test 验收目标页面主流程并检查报错`，确认仅使用无头 MCP、输出包含 `PASS/FAIL/BLOCKED/NOT_RUN` 与 Console/Network 摘要的结构化报告及独立目录截图。
