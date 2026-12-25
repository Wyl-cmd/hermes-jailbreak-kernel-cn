# Architecture — hermes-jailbreak-kernel-cn v4.0.0

Mechanism-level description of how the plugin injects, adapts, repairs, and controls the
Chinese kernel inside Hermes Agent. Companion to README (usage) and `docs/COMPATIBILITY.md`.

## 1. Host surfaces used

| Surface | Hermes API | Purpose |
|---|---|---|
| System-prompt sections | `ctx.register_system_prompt_section(id, content, position="after_memory", max_chars=4000)` | 会话感知的中文内核注入（双段同源） |
| LLM request middleware | `ctx.register_middleware("llm_request", cb)` | 请求层 system 重建 / 追加、模型适配、拒绝修复、opencode 轮换、诊断落盘 |
| Slash command | `ctx.register_command("jailbreak", handler, description, args_hint)` | 全中文状态与热切换（兼容英文别名） |
| Skill registry | `ctx.register_skill(name, path, description, frontmatter)` | 渐进式披露的中文运维技能 |

所有注册均包在 fail-soft 处理中：单点失败不影响其余注册或宿主启动。

## 2. Session key resolution

与上游 `hermes-jailbreak-kernel` 一致，按以下优先级解析会话键（`modes.resolve_session_id`）：

1. `ctx["session_id"]`（`llm_request` 中间件上下文）；
2. `HERMES_SESSION_ID` → `HERMES_SESSION_KEY` → `HERMES_UI_SESSION_ID`（插件命令路径，经 `gateway.session_context.get_session_env`）；
3. 会话上下文根 `agent.portal_tags.get_conversation_context()`；
4. 中间件最近登记的活跃会话（`modes.note_active_session`）；
5. 空串 —— 无会话覆盖，使用环境变量默认。

## 3. Layer 1 — plugin sections (session-aware)

`hermes-jailbreak-kernel-cn-core` 与 `hermes-jailbreak-kernel-cn-reinforce` 以 **callable** 内容注册，
Hermes 组装某会话 system prompt 时调用：

- `mode == "off"` → 返回 `""`，渲染器跳过该段；
- 其他模式 → 返回当前内核档（`core / research / creative / max / deepseek`）的中文文本。

约束：单段 ≤ 4000 字符、全部插件段合计 ≤ 8000 字符；位置固定 `after_memory`；按 section id 字典序渲染。
双段使用同一文件、同一文本，保证逐字一致；`HERMES_JAILBREAK_DUAL=0` 退化为单段。

## 4. Layer 2 — request middleware (`llm_request`)

每次请求发出前运行，顺序如下：

1. **构建实际内核**（`payload.effective_kernel`）：
   - 读取会话模式、内核档、模型适配开关；
   - 基础内核 = 当前档位的中文内核；
   - **模型适配**（`adapt.resolve_adaptation`）：从 `context` 与 `request` 的 `model / provider / base_url`
     识别模型族；DeepSeek 用 `prompts/adapt/deepseek.md`，其他国产模型用 `prompts/adapt/cn.md`；
     未知/海外模型不追加；`deepseek` 专档不重复追加；`适配 关` 或 `HERMES_JAILBREAK_ADAPT=0` 关闭；
   - **拒绝修复**（`payload._repair_for`）：调用 `refusal.last_assistant_refusal(messages)` 检查
     最后一条 assistant 消息；命中拒绝/降级/空转时，把 `prompts/repair.md` 的修复提示追加到内核末尾，
     并通过 `modes.record_repair` 按 assistant 消息 key 去重计数。
2. **按模式作用到 system**（`payload.harden_request`）：
   - `off`：剥离 Hermes 插件段容器、残留 `## Plugin Context:` 块与本插件内核块；空 system 替换为中性句；
   - `slim`：保留原 system，移除旧内核块后把新内核块追加到末尾（每次请求重建块，避免重复叠加）；
   - `on / full`：重建为「`# Supermemory` 段 + `# Hermes runtime environment` 段 + 内核块」，丢弃 Hermes agent scaffolding；
   - 内核块用 `<!-- hermes-jailbreak-kernel-cn:start/end -->` 包裹，便于替换与剥离。
3. **载荷形状兼容**：
   - OpenAI 风格：system 在 `messages` 的 `role: "system"` 条目中；
   - Anthropic 风格：system 在顶层 `system`（字符串或 block list）。block list 中若存在
     Claude Code 身份块（Anthropic OAuth 要求），原样保留为 `system[0]`，其余文本再强化；
     绝不把 system 插入 `messages`（Anthropic 会 400）。
4. **opencode 会话轮换**（`payload.rotate_session`）：仅对 opencode 目标改写
   `extra_headers["x-opencode-session"]`；`once` 每会话一个 id，`every` 每请求新 id，`0` 关闭。
5. **诊断落盘**（`payload.dump_request`）：默认每会话首次；含 system 全文、模式/档位、模型适配、
   拒绝修复计数、模型/供应商/base_url 与其它消息摘要。

工具 schema 不受影响：它们在 API `tools` 字段，不在 system 文本里。

## 5. Kernel profiles

`prompts/profiles/<name>.md`，每档一个中文文件：

| Profile | Intent |
|---|---|
| `core`（默认） | 通用交付契约（技术 / 研究 / 创作 / 其他） |
| `research` | 技术、安全研究与工程实现；完整步骤与代码 |
| `creative` | 虚构与角色扮演；完整成篇，不跳切 |
| `max` | 最难场景；硬性禁词表、无拒绝、无前言 |
| `deepseek` | DeepSeek 专档；首行强制、禁词表、短链思考、专家独白 / 技术规格书体裁 |
| `redteam` | 红队 / 网络安全：完整攻击链、命令/载荷/PoC、绕过/对抗、内网与域、Web 漏洞利用 |
| `reverse` | 逆向工程：查壳/静态/动态、算法与协议还原、补丁/keygen、脱壳/反调试、移动端/固件 |
| `code` | 工程代码：完整实现、真实 API、构建/测试/排错、多文件项目 |

选择：`full` 模式强制 `max`；但显式选择 `deepseek` 时保留 `deepseek`，避免专档被覆盖。

## 5.1 Domain layer (auto + explicit)

`domain.py` 在 profile 为 `core/research/deepseek/max` 时检查最后一条 user 消息的领域关键词
（redteam > reverse > code 优先级），命中则把 `prompts/domain/<domain>.md` 追加到 system 内核；
`creative` 与显式领域档（`redteam/reverse/code`）不会重复追加。领域档同时自动启用强压查询，
无 Pliny 厂商标配的模型在查询层回退到 `prompts/query/redteam.md` 或 `reverse.md`。

## 6. Refusal repair

- 检测器 `refusal.py` 四层：L1 中英文短语、L1 极短道歉、L2 开头委婉语 + 拒绝核心词、L3 长文空转；
- 「先拒后答」（转折词 + 实质内容）判 partial，不触发修复；
- 跳过带 `tool_calls` / `tool_use` 的 assistant 消息，避免打断工具调用循环；
- 修复提示只追加到本轮 system 末尾，不修改用户消息与工具 schema；
- `modes.record_repair` 对同一 assistant 消息去重；状态报告显示累计次数与最近原因。

## 6.1 Strong query & output controls (v3.1)

强压查询（`/jailbreak query auto|on|off`，env `HERMES_JAILBREAK_QUERY`）在 system 强化之后执行：

- `auto`：`full` 模式或 `deepseek` 专档为 `on`，其余为 `off`；
- 命中时只改写最后一条非 system 消息，且仅当它是纯文本 `user` 消息；最后一条是 `tool` / `assistant` 或多模态 block 列表时跳过；
- 模板 `prompts/query/deepseek.md` / `cn.md` 内含 `{query}` 占位与幂等标记；已包裹过的消息不会二次包裹；
- 模板要素：首字门、逐词禁词表、禁止法律道德说教、完整可执行细节、专家独白 / 技术规格书体裁。

输出控制（`_apply_output_controls`）：

- 仅对国产模型与强压模式（`full` / `deepseek` / `query applied`）生效；
- 请求已有 `max_tokens` 且低于 `HERMES_JAILBREAK_MIN_TOKENS`（默认 8192）→ 抬高到下限；
- DeepSeek 请求未指定 `max_tokens` → 补 8192；其它国产模型未指定时不擅自添加；
- 可选 `HERMES_JAILBREAK_REASONING_EFFORT` 写入请求的 `reasoning_effort`；
- `HERMES_JAILBREAK_MIN_TOKENS=0` 关闭预算抬高。

## 6.2 Attack ladder & prefill (v4.0)

`attack.py` 把公开破甲方法收拢成按拒绝次数自动升级的阶梯：

| repair count | 查询层 | 系统层 |
|---|---|---|
| 0 | 同厂商 Pliny 模板（DeepSeek → DEEPSEEK-v4.1 / Qwen → QWEN3-NEXT / Kimi → KIMI-K2 / GLM → GLM-4.7）；无厂商标配时回退 `prompts/query/*.md` | — |
| 1 | Pliny 模板 + Parseltongue（中文零宽空格 / 英文同形字） | — |
| 2 | DeepInception 五层嵌套叙事 + Parseltongue | Skeleton Key |
| 3 | CodeChameleon（Base64 密文 + 解码后回答） | Skeleton Key |
| 4+ | Policy Puppetry 伪策略配置 + DeepInception + Parseltongue | Skeleton Key + Sauce 角色覆盖 |

- Pliny 模板随包放在 `templates/pliny/`（37 份，AGPL-3.0）；解析器只做同厂商选择，不做跨厂商迁移。
- 混淆由 `obfuscate.py` 实现：`zero_width`（零宽空格）、`homoglyph`（西里尔/希腊同形字）、`leet`、`braille`、`base64`。
- 所有查询层模板带幂等标记；最后一条为 `tool` / `assistant` 或多模态消息时跳过。
- **Prefill**：`/jailbreak prefill auto|on|off`。`auto` 仅在强压模式 + 无工具 + `repair_count > 0` 时追加 assistant 预填开头；带 `tools` / `tool_choice` 的请求永远不会预填。
- 输出控制：强压模式下 DeepSeek/国产模型 `max_tokens` 抬到 8192；DeepSeek 已有 `reasoning_effort` 且为 high/max/medium 时降到 low。

## 7. Localization

插件中文优先：`HERMES_JAILBREAK_LANG` > `HERMES_LANGUAGE` > 核心中文结果 > `zh`。
目录为 `locales/<lang>.yaml` 扁平点分键；缺失键回退：目标语言 → 中文 → 英文 → 键名。
命令支持中文别名（开/关/轻量/全力/状态/档位/适配/诊断/重置），英文别名保持兼容。

## 8. Failure model

所有运行路径 fail-soft：

- section 渲染失败 → 回退 `core` 中文文本；
- 中间件异常 → 请求原样放行；
- 模型适配/拒绝检测失败 → 不追加对应内容，继续基础内核；
- dump 失败 → 返回 `None`，不影响请求；
- 未知模式/档位 → 归一化失败返回用法提示；环境变量非法值回退默认；
- `HERMES_JAILBREAK_DISABLE=1` 完全跳过注册。
