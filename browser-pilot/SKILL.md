---
name: browser-pilot
description: 浏览器实时可视化演示与无头自动化验收技能（兼容 Antigravity 与 Codex）。当用户明确在网页/前端/浏览器上下文中要求实时演示操作、边看边交互、模拟真实用户走流程并支持扫码/验证码人工接管（demo/live），或要求进行浏览器端到端验收、回归测试、排查前端控制台/网络请求报错并输出截图与结构化报告（test/headless），或排查/配置浏览器 MCP 与观看环境（doctor/setup）时触发。不适用于纯代码分析、编写测试脚本代码、后端单元测试或普通网页资料检索。
---

# Browser Pilot

面向多客户端（Antigravity `/browser-pilot`、Codex `$browser-pilot`）的浏览器领域专用 Skill：统一收口「实时可视化演示（`demo`）」与「无头自动化验收（`test`）」两大核心模式，并配套零依赖跨平台只读诊断（`doctor`）与配置模板引导（`setup`）。

## 1. 模式路由与触发边界

### 显式快捷调用

| 客户端 | 实时演示 | 无头验收 | 环境诊断 | 配置模板引导 |
|---|---|---|---|---|
| **Antigravity** | `/browser-pilot demo <流程>` / `live` | `/browser-pilot test <内容>` / `headless` | `/browser-pilot doctor` | `/browser-pilot setup` |
| **Codex** | `$browser-pilot demo <流程>` / `live` | `$browser-pilot test <内容>` / `headless` | `$browser-pilot doctor` | `$browser-pilot setup` |

### 自然语言路由规则

| 用户意图（须具备网页/浏览器/前端上下文） | 目标路由 | 优先说明 |
|---|---|---|
| 演示给我看、打开实时浏览器走一遍、边操作边看、我来扫码/接管 | `demo` | 若同时包含“验证 + 观看”，优先 `demo` |
| 浏览器端到端验收、页面回归测试、查控制台/接口报错、页面截图验收 | `test` | 未说明要实时观看时默认 `test`（更快） |
| 检查浏览器环境、MCP 连不上、CDP/noVNC 排查 | `doctor` | 仅只读诊断，不自动安装依赖 |
| 首次配置浏览器 MCP、生成配置/Docker 示例模板 | `setup` | 默认只读预览，显式 `--output` 才输出示例文件 |

### 明确不触发 / 排除边界

- **禁止仅凭孤立词触发**：不因单独出现“测试”“截图”“演示”“验收”而误触发，必须有明确的网页/前端/浏览器操作意图。
- **排除场景**：帮我写 Playwright/Cypress 测试脚本代码、运行后端单元测试、解释浏览器原理、普通信息搜索。
- **工具锁定边界**：显式调用 `browser-pilot` 时，严格锁定配置中指定的外部 MCP（默认 `test` 锁定 `playwright`，`demo` 锁定 `browser-live`），**不误调 Antigravity 内置浏览器**，也不在 `demo` 模式下静默降级为无头浏览器。若用户显式指定了特定 MCP 名称，优先遵守用户指定。

## 2. 执行前轻量检查与按需加载

1. **先查当前会话可用工具**：执行 `demo` 或 `test` 前，优先检查当前会话是否已暴露目标 MCP 工具；若工具可用直接按对应手册执行，无需每次全量探测环境。
2. **工具缺失或连接失败时运行 `doctor`**（**保留在当前任务工作目录**，直接使用 Skill 安装目录 `<skill-dir>` 的绝对路径调用入口脚本，并透传本次任务已明确指定的配置上下文；切勿先 `cd` 到 Skill 目录后再传入相对 `--project` / `--config` 路径，若确需切换目录须先将其转为绝对路径）：
   - Windows：`<skill-dir>\scripts\browser-pilot.cmd doctor --mode <demo|test|all> [--project <项目根目录>] [--config <路径>] [--host <codex|antigravity>] --json`
   - Linux/macOS：`sh <skill-dir>/scripts/browser-pilot.sh doctor --mode <demo|test|all> [--project <项目根目录>] [--config <路径>] [--host <codex|antigravity>] --json`
   - 未明确指定项目根目录时，严禁自动猜测或向上搜索项目配置；
   - 切记：配置文件存在（`runtime_verified: false`）不代表当前会话已加载 MCP 工具；若命中 `RELOAD_REQUIRED` 或静态检查通过但当前会话无工具，提示用户重载/重启客户端。
   - 严禁在执行 `demo` / `test` 过程中静默自动安装软件、修改宿主全局 MCP 配置或拉起 Docker 容器；若 `doctor` 发现 `NOT_INSTALLED` 或 `NOT_CONFIGURED`，明确告知缺失项，并提示用户可回复授权（如“帮我按安装协议安装并配置缺失的浏览器环境”），由主 AI 按 [README.md](README.md) 中的「AI 自动安装执行协议」先列变更清单确认后再代为安装配置。

### 渐进式按需加载表

仅按当前任务加载对应参考文档，保持上下文精简：

| 场景 | 按需阅读 |
|---|---|
| 实时可视化演示与人工接管 | [references/mode-live-demo.md](references/mode-live-demo.md) |
| 无头自动化验收与取证报告 | [references/mode-headless-test.md](references/mode-headless-test.md) |
| 常见异常排查（CDP/noVNC/重载/端口/实例错配） | [references/troubleshooting.md](references/troubleshooting.md) |
| 配置 Schema、环境变量、CLI、状态枚举与退出码契约 | [references/environment.md](references/environment.md) |
| 可选全局提示词片段（手动追加，不自动写入） | [references/global-prompt.md](references/global-prompt.md) |

## 3. 通用安全与诚实性铁律

1. **严禁伪造结论**：所有 `PASS` 必须来自真实页面检查与断言依据；浏览器无法直接核验的后端落库或异步消息，须如实标注证据缺口。
2. **严禁绕过验证机制**：遇到扫码、验证码、短信校验或人机挑战时，一律暂停并交由人工处理，绝不尝试破解或绕过。
3. **写操作与生产环境确认**：涉及删库、提交真实订单、支付、发布等不可逆操作，或目标 URL 疑似生产环境时，必须先获得用户明确确认。
4. **防死循环与防非幂等重复提交**：
   - 自动重试（最多 1~2 次）**仅限只读操作、元素定位或已确认幂等的操作**，重试前先读取页面快照与报错原因；
   - 对非幂等写操作（提交表单、创建订单、支付、删除、发布等）一旦超时或回显未知，**严禁直接再次点击提交**——必须先核查网络请求结果、列表/详情状态或业务单号，结果仍不明确时立即停止并报告不确定状态。
5. **凭据与隐私脱敏**：严禁在配置、报告或截图中暴露密码、Cookie、Token、验证码或敏感业务凭据。

## 4. 后续扩展预留（V2+ 正交能力维度）

`browser-pilot` 核心执行模式保持为 `demo` 与 `test`。后续扩展能力均作为可自由组合的正交维度挂载，而非互斥的一级模式：

- `responsive`：多视口（桌面/平板/移动端）巡检与布局溢出检查（可与 `test` / `demo` 组合）
- `record`：操作录屏与图文步骤导出（可与 `demo` / `test` 组合）
- `auth-state`：多角色登录态隔离与复用（凭据与项目仓库严格分离）
- `project-flows`：读取业务项目 `<project>/.browser-pilot/flows/*.md` 剧本（仅提供步骤与断言，不扩大宿主权限）
