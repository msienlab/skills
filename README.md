# Skills Collection

AI 编程助手技能（Skills）合集仓库，面向 Antigravity、Codex、Claude Code 等多客户端日常软件研发场景。

## 已收录 Skills

| Skill | 路径 | 说明 |
|---|---|---|
| **agent-team** | [agent-team/](agent-team/README.md) | 多模型协同研发团队 Skill：单一入口混合调度 Gemini / GPT (Codex) / Claude / ACP，支持任务边界、版本化接口契约、工作区隔离整合、多视角只读独立评审、防无限复核与确定性业务验收门禁 |
| **browser-pilot** | [browser-pilot/](browser-pilot/README.md) | 浏览器实时可视化演示与无头自动化验收 Skill：统一封装 `demo`（实时操作 + 人工接管）与 `test`（无头端到端验收 + 取证报告）双核心模式，配套零依赖跨平台 `doctor` 只读诊断与 `setup` 配置模板引导，兼容 Antigravity 与 Codex |

## 通用安装方式

### 方式一：一句话让 AI 自动安装（推荐）

直接把目标 Skill 的仓库地址发给你的主 AI 助手（Antigravity / Codex 等），主 AI 会读取对应子目录 `README.md` 中的安装说明与执行协议，先探测环境并在修改宿主配置前向你确认清单：

```text
# 安装 browser-pilot（可按需注明“仅配置无头测试”或“包含实时可视化演示”）
帮我安装并配置好这个 skill：https://github.com/msienlab/skills/tree/main/browser-pilot

# 安装 agent-team
帮我安装并配置好这个 skill：https://github.com/msienlab/skills/tree/main/agent-team
```

### 方式二：手动安装

```powershell
# 克隆仓库到本地
git clone https://github.com/msienlab/skills.git "$env:USERPROFILE\.agents\skills-repo"

# 将指定 skill 挂载到 Antigravity / Codex（以 agent-team 为例）
New-Item -ItemType Directory -Force "$env:USERPROFILE\.gemini\config\skills" | Out-Null
cmd /c mklink /J "$env:USERPROFILE\.gemini\config\skills\agent-team" "$env:USERPROFILE\.agents\skills-repo\agent-team"

New-Item -ItemType Directory -Force "$env:USERPROFILE\.codex\skills" | Out-Null
cmd /c mklink /J "$env:USERPROFILE\.codex\skills\agent-team" "$env:USERPROFILE\.agents\skills-repo\agent-team"
```

各 Skill 的独立使用说明、依赖与许可协议请查看对应子目录中的 `README.md` 与 `LICENSE`。
