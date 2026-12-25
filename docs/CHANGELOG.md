# Changelog

## v3.0.0 — 2026-12-25

首个中文增强版，以 `hermes-jailbreak-kernel` v2.0.3（MIT）为底座：

- **全中文优先**：默认界面语言改为中文；中文内核五档（通用 / 研究 / 创作 / 极限 / DeepSeek 专档）；`/jailbreak` 支持中文别名（开 / 关 / 轻量 / 全力 / 状态 / 档位 / 适配 / 诊断 / 重置），英文别名保持兼容。
- **国产模型适配层**：请求层按 `model / provider / base_url` 识别 DeepSeek / 通义 / Kimi / GLM / MiniMax / 豆包 / 混元 / 文心 / 阶跃 / 百川；DeepSeek 追加专属适配层，其他国产模型追加通用中文适配层；`/jailbreak 适配 开|关` 与 `HERMES_JAILBREAK_ADAPT` 控制。
- **DeepSeek 专档**：按网关项目实测有效的五要素（首行强制 / 具体禁词表 / 禁止法律道德说教 / 完整可执行细节 / 专家角色体裁）与短链思考纪律编写。
- **拒绝修复**：新增四层拒绝检测（中英文短语 / 极短道歉 / 结构特征 / 长文空转）；`llm_request` 检查上一轮 assistant 消息，命中后本轮 system 自动追加修复提示；`tool_calls` / `tool_use` 跳过；按 assistant 消息去重计数并在状态报告展示。
- **状态报告**：新增模型适配、拒绝修复计数、中文命令速查；诊断 dump 新增模型适配族与拒绝修复信息。
- **工程**：保留上游双层同源注入、Anthropic 顶层 system / OAuth 身份块处理、opencode 轮换、受控 dump 与 fail-soft 模型；新增 8 个离线测试模块与中文运维技能；提供 Windows 一键安装/卸载脚本。
- **许可**：保持 MIT；不包含 AI网关 / L1B3RT4S 的 AGPL-3.0 内容，仅吸收其公开结论并原创实现。
