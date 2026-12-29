# 可选全局提示词片段（手动追加）

`browser-pilot` 本身已通过 `SKILL.md` 与 `agents/openai.yaml` 支持自然语言与快捷命令触发。如果你希望在所有项目中进一步强化路由稳定性，可**手动**将下方精简片段追加到宿主全局指令文件中（`browser-pilot` 不会自动修改你的全局配置）：

- **Antigravity**：`~/.gemini/GEMINI.md`
- **Codex**：`~/.codex/AGENTS.md`

---

## 推荐追加片段

```markdown
## Browser Pilot 路由约定

- 仅在涉及网页/前端/浏览器操作、页面验收或浏览器环境诊断时使用 `browser-pilot`；纯代码分析、编写测试脚本代码或后端单元测试不要误触发。
- 需要实时观看操作或人工扫码/接管时走 `demo`（锁定配置中的 `demo.mcp_server`，默认 `browser-live`，严禁静默降级为无头浏览器）；仅需快速验证、抓控制台/网络报错与截图报告时走 `test`（锁定 `test.mcp_server`，默认 `playwright`）。
- 显式调用 `browser-pilot` 时优先使用其配置的外部 MCP；遇到缺失依赖或连接失败时先运行只读 `doctor` 诊断或 `setup` 模板预览，绝不未经确认自动安装软件、拉起容器或修改宿主 MCP 配置。
```
