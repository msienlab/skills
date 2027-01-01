# Skills 仓库版本管理

- 各 Skill 独立维护版本号和目录内的 `CHANGELOG.md`。新增 Skill 或更新已有 Skill 时按本规范执行，不批量改动无关 Skill。
- 采用 `MAJOR.MINOR.PATCH`。不兼容的接口、配置或行为变更升主版本，向后兼容的新功能升次版本，兼容性修复升修订版本。升级较高位时将较低位归零。
- 同一批需求按影响最大的变更升级一次。纯文档调整无需单独升级。程序版本与配置、协议和数据格式版本分开管理。
- 每个 Skill 选定一个程序版本来源，其他运行时入口引用它。Agent Team 使用 `agent-team/scripts/agent_team/constants.py` 中的 `VERSION`。
- 交付前同步版本查询、当前文档、安装清单和更新日志。日志按新到旧记录日期、变化和必要的升级说明，仅补录有历史依据的版本。历史报告保留原版本。
- 在对应 Skill 目录运行版本一致性检查及相关测试。Agent Team 使用 `python tests/lint_agent_team.py` 和 `python -m unittest discover -s tests`，并核对 `python scripts/team.py --version`。
- 提交信息用 `类型(Skill 名): v版本号 变更摘要`，仓库规范和纯文档提交可省略版本号。仅在用户明确授权后提交或推送。本仓库不创建 Git Tag 或 GitHub Release。
