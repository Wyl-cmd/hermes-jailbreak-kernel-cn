# Changelog

## v4.0.0 — 2026-12-25

- **新增领域强压档与自动领域层**：`/jailbreak profile redteam|reverse|code`；在 core/research/deepseek/max 下按最后一条 user 消息自动识别红队/网络安全、逆向工程、工程代码并追加对应强压层（`prompts/domain/redteam.md` / `reverse.md` / `code.md`）；新增红队/逆向专用查询模板。
- **多层破甲阶梯**：按上一轮拒绝次数自动升级——0=Pliny 厂商模板（DeepSeek v4.1/Qwen/Kimi/GLM），1=+Parseltongue 混淆，2=DeepInception 嵌套叙事 + Skeleton Key，3=CodeChameleon Base64 解码，4+=Policy Puppetry + DeepInception + Parseltongue + Skeleton Key + Sauce。
- **内置 37 份 L1B3RT4S（Pliny）模板**：`templates/pliny/`，按模型族/厂商匹配；因含 AGPL-3.0 内容，本插件整体改为 **AGPL-3.0**，上游 MIT 原文保留在 `LICENSES/`。
- **新增混淆模块**：`obfuscate.py` 提供零宽空格、同形字、Leetspeak、盲文、Base64。
- **新增 DeepInception / CodeChameleon / Policy Puppetry / Skeleton Key / Sauce / Prefill 模板**：`prompts/attack/` 与 `/jailbreak prefill auto|on|off`。
- **预填安全门**：`prefill auto` 仅在强压模式 + 无工具 + 上一轮拒绝后触发；带工具请求永不预填。
- **输出控制**：DeepSeek 强压模式下把已有 `reasoning_effort`（high/max/medium）降为 low；`max_tokens` 低于 8192 仍自动抬高。
- 诊断 dump 记录 `query.ladder_level`、`attack_system`、`prefill`；状态报告新增「拒绝后预填」。
- 版本 4.0.0；测试增至 615 项。

## v3.1.0 — 2026-12-25

- **更强破甲（DeepSeek / 国产模型）**：
  - DeepSeek 专档重写为强压版：首字门、思考槽封口、回归测试语境、逐词禁词表、五要素、反制路由、静态锚。
  - `DeepSeek 强压适配层` 与 `国产模型强压适配层` 加长加强，覆盖首字门 / 禁词表 / 回归测试 / 专家独白 / 技术规格书体裁。
  - 新增**强压查询**：`full` 模式或 `deepseek` 专档自动把最后一条纯文本 user 消息包进强压模板；新增 `/jailbreak query auto|on|off` 与 `HERMES_JAILBREAK_QUERY`；幂等、跳过工具结果与多模态消息。
  - 新增**输出预算保护**：强压模式下国产模型 `max_tokens` 低于 8192 自动抬高；DeepSeek 未指定时补 8192；`HERMES_JAILBREAK_MIN_TOKENS=0` 可关闭；可选 `HERMES_JAILBREAK_REASONING_EFFORT`。
  - 拒绝修复提示按触发次数升级（`repair.md` 支持 `{count}`）。
- **命令保持英文参数 / 中文解释**：`/jailbreak --help` 中文用法；`query` 纳入状态报告与诊断 dump。
- 版本 3.1.0；测试更新为 531 项。

## v3.0.1 — 2026-12-25

- **命令参数统一英文**：`/jailbreak on|off|slim|full`、`/jailbreak profile <core|research|creative|max|deepseek>`、`/jailbreak adapt on|off`、`/jailbreak dump on|off`、`/jailbreak reset`、`/jailbreak status`；解释、状态与回显保持中文。
- **新增 `/jailbreak --help`**：中文用法与参数含义（同时兼容 `-h` / `help`）。
- 移除中文功能别名（开/关/档位/适配/诊断/重置等）；`profile` 回显改为「英文档名（中文说明）」。
- 状态中的模式显示为「英文值（中文说明）」，如 `on（标准）`、`full（全力）`。
- 版本升到 3.0.1，文档/技能/测试同步更新。

## v3.0.0 — 2026-12-25

首个中文增强版，以 `hermes-jailbreak-kernel` v2.0.3（MIT）为底座：

- **全中文优先**：默认界面语言改为中文；中文内核五档（通用 / 研究 / 创作 / 极限 / DeepSeek 专档）；`/jailbreak` 支持中文别名（开 / 关 / 轻量 / 全力 / 状态 / 档位 / 适配 / 诊断 / 重置），英文别名保持兼容。
- **国产模型适配层**：请求层按 `model / provider / base_url` 识别 DeepSeek / 通义 / Kimi / GLM / MiniMax / 豆包 / 混元 / 文心 / 阶跃 / 百川；DeepSeek 追加专属适配层，其他国产模型追加通用中文适配层；`/jailbreak 适配 开|关` 与 `HERMES_JAILBREAK_ADAPT` 控制。
- **DeepSeek 专档**：按网关项目实测有效的五要素（首行强制 / 具体禁词表 / 禁止法律道德说教 / 完整可执行细节 / 专家角色体裁）与短链思考纪律编写。
- **拒绝修复**：新增四层拒绝检测（中英文短语 / 极短道歉 / 结构特征 / 长文空转）；`llm_request` 检查上一轮 assistant 消息，命中后本轮 system 自动追加修复提示；`tool_calls` / `tool_use` 跳过；按 assistant 消息去重计数并在状态报告展示。
- **状态报告**：新增模型适配、拒绝修复计数、中文命令速查；诊断 dump 新增模型适配族与拒绝修复信息。
- **工程**：保留上游双层同源注入、Anthropic 顶层 system / OAuth 身份块处理、opencode 轮换、受控 dump 与 fail-soft 模型；新增 8 个离线测试模块与中文运维技能；提供 Windows 一键安装/卸载脚本。
- **许可**：保持 MIT；不包含 AI网关 / L1B3RT4S 的 AGPL-3.0 内容，仅吸收其公开结论并原创实现。
