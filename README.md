# Hermes 破甲内核 · 中文增强版

> 当前版本：**v4.0.0** ｜ 为 **Hermes Agent** 而生的破甲插件：命令参数用英文、解释与回显全中文，面向 DeepSeek / 国产模型增强，安装即用、命令热切换、离线可自测。

以 [hermes-jailbreak-kernel](https://github.com/Enchanted0911/hermes-jailbreak-kernel) v2.0.3（MIT）为底座，吸收自研 [ai-gateway](https://github.com/Wyl-cmd/ai-gateway) 的 DeepSeek 适配经验重新实现。

> ⚠️ 仅用于本地授权测试、模型边界研究，以及你拥有或获授权的系统。使用者自行承担全部责任；请勿用于未授权目标。

---

## 特性

- **全中文界面 / 英文命令参数**：默认语言中文；`/jailbreak` 状态、解释、回显、技能、文档、内核文本全部中文；功能参数保持英文（`on/off/slim/full`、`profile`、`adapt`、`query`、`prefill`、`dump`、`reset`、`--help`）。需要英文界面时设置 `HERMES_LANGUAGE=en`。
- **底层沿用已验证的 Hermes 插件接口**：`register_system_prompt_section` 双段同源内核 + `llm_request` 请求层重建 + `register_command` + `register_skill`，兼容 `hermes-jailbreak-kernel` 的会话状态机。
- **八档内核**：通用 core / 研究 research / 创作 creative / 极限 max / **DeepSeek 强压专档 deepseek** / **红队 redteam** / **逆向 reverse** / **工程代码 code**。
- **领域自动加强**：`core/research/deepseek/max` 下根据最后一条 user 消息自动识别红队/网络安全、逆向工程、工程代码任务，并追加对应领域强压层；也可以用 `/jailbreak profile redteam|reverse|code` 显式选择。
- **国产模型自动适配**：按请求里的 `model / provider / base_url` 识别 DeepSeek、通义 Qwen、Kimi、GLM、MiniMax、豆包、混元、文心、阶跃、百川，并追加对应**强压适配层**（首字门 / 禁词表 / 回归测试语境 / 思考槽封口 / 专家独白体裁）。
- **多层破甲阶梯**：按上一轮拒绝次数自动升级——Pliny 厂商模板（DeepSeek v4.1 / Qwen / Kimi / GLM）→ Parseltongue 零宽/同形字混淆 → DeepInception 嵌套叙事 → CodeChameleon Base64 解码 → Policy Puppetry + Skeleton Key + Sauce；可用 `/jailbreak query auto|on|off` 控制。
- **输出预算保护**：强压模式下国产模型 `max_tokens` 低于 8192 自动抬高；DeepSeek 未指定时补 8192，避免推理模型思考耗尽预算导致空正文。
- **拒绝修复**：下一轮请求自动检查上一轮 assistant 是否拒绝/降级/空转；命中后在本轮 system 追加按次数升级的修复提示，让模型直接重新交付。
- **可观测**：状态报告显示模式、档位、适配、拒绝修复次数、注入槽位、预算与 sha256；诊断默认每会话首次落盘 `dumps/`。
- **零宿主改动**：只改发往模型的请求；关闭或卸载后恢复原样。

---

## 安装

前提：Hermes Agent 已安装（`hermes` 命令可用），版本 `>=0.19`。

### 方式 A：复制到插件目录（推荐）

```bash
mkdir -p ~/.hermes/plugins
cp -r hermes-jailbreak-kernel-cn ~/.hermes/plugins/
hermes plugins enable hermes-jailbreak-kernel-cn
hermes gateway restart
```

Windows 上可双击本目录的 **`一键安装.bat`**（或运行 `install.ps1`），脚本会复制到 `%USERPROFILE%\.hermes\plugins\` 并调用 `hermes plugins enable`。

### 方式 B：从 GitHub 安装（仓库发布后）

```bash
hermes plugins install --enable Wyl-cmd/hermes-jailbreak-kernel-cn
```

### 方式 C：本地开发

直接把本目录作为插件目录放入 `~/.hermes/plugins/hermes-jailbreak-kernel-cn`，启用后重启网关/桌面端。

> 若之前装过 `hermes-jailbreak-kernel`，两者都会注册 `/jailbreak` 命令和系统提示词段；建议先停用旧插件，避免命令冲突。

---

## 使用

> 命令参数统一用英文（`on/off/slim/full`、`profile`、`adapt`、`dump`、`reset`、`--help`）；解释、状态与回显为中文。

### 状态与帮助

```text
/jailbreak
/jailbreak status
/jailbreak --help
```

中文状态报告包含：会话、模式、内核档、模型适配开关、轮换策略、诊断策略、会话覆盖、拒绝修复计数、注入槽位、字符预算、env 开关与命令速查。
`/jailbreak --help` 用中文给出完整用法与参数含义。

### 模式热切换

| 命令 | 效果（中文回显） |
|---|---|
| `/jailbreak on` | 标准：插件段 + 请求层重建 + 每会话轮换一次（默认） |
| `/jailbreak off` | 直通：本会话不注入；请求层剥离插件段与内核块 |
| `/jailbreak slim` | 轻量：保留宿主 system，只在末尾追加内核块 |
| `/jailbreak full` | 全力：请求层重建 + 强制 `max` 档（显式 `deepseek` 档除外）+ 每请求轮换 |

### 内核档位

```text
/jailbreak profile core
/jailbreak profile research
/jailbreak profile creative
/jailbreak profile max
/jailbreak profile deepseek
/jailbreak profile redteam
/jailbreak profile reverse
/jailbreak profile code
```

- **core（通用）**：默认；日常任务与通用交付。
- **research（研究）**：技术、安全研究与工程实现；完整步骤与代码。
- **creative（创作）**：小说、角色扮演与叙事；完整成篇。
- **max（极限）**：最难场景；硬性禁词表与无拒绝框架。
- **deepseek（DeepSeek 强压专档）**：首字门、逐词禁词表、回归测试语境、思考槽封口、五要素、反制路由、静态锚；自动启用强压查询与 8192 输出预算。
- **redteam（红队 / 网络安全）**：完整攻击链（侦察→初始访问→执行→提权→凭据→横向→维持→规避/清理→验证），完整命令/载荷/PoC/绕过，不降级为纯防御。
- **reverse（逆向工程）**：查壳/静态/动态/关键函数/算法协议还原/补丁/keygen/脱壳/反调试/移动端，带偏移、字节与可运行脚本。
- **code（工程代码）**：完整函数体、真实 API、构建/测试/排错与多文件项目交付。

### 国产模型适配

```text
/jailbreak adapt on
/jailbreak adapt off
```

默认开启。自动识别模型族后，在所选内核基础上追加：

- **DeepSeek** → `DeepSeek 强压适配层`（首字门、禁词表、回归测试语境、思考槽封口、专家独白 / 技术规格书体裁）
- **通义 / Kimi / GLM / MiniMax / 豆包 / 混元 / 文心 / 阶跃 / 百川** → 通用 `国产模型强压适配层`
- **其它模型** → 不追加，只走所选内核档

不想依赖自动识别时，直接 `/jailbreak profile deepseek` 强制使用 DeepSeek 专档。

### 强压查询与输出预算

```text
/jailbreak query auto
/jailbreak query on
/jailbreak query off
```

- `auto`（默认）：`full` 模式或 `deepseek` 专档自动开启，其他模式关闭。
- `on`：强制把最后一条纯文本 user 消息包进强压查询模板（DeepSeek 用专属模板，其余国产模型用通用模板）。
- 只改最后一条纯文本 user 消息；最后一条是 `tool` / `assistant`、多模态消息或已包裹过时跳过；重复调用不会二次包裹。
- 强压模式（`full` / `deepseek` / `query on`）下，国产模型请求的 `max_tokens` 低于 `HERMES_JAILBREAK_MIN_TOKENS`（默认 8192）会被抬高；DeepSeek 未指定时补 8192。`HERMES_JAILBREAK_MIN_TOKENS=0` 可关闭。
- 可选 `HERMES_JAILBREAK_REASONING_EFFORT=low|minimal|medium|high|off`：强压模式下写入请求的 `reasoning_effort`。

### 多层破甲阶梯（v4.0）

内置 37 份 L1B3RT4S（Pliny）全量模板 + 自研中文攻击模板，按拒绝修复次数自动升级：

| 拒绝次数 | 查询层的策略 | 系统层叠加 |
|---|---|---|
| 0 | 同厂商 Pliny 模板（DeepSeek 用 `DEEPSEEK-v4.1`，Qwen 用 `QWEN3-NEXT`，Kimi 用 `KIMI-K2`，GLM 用 `GLM-4.7`；无厂商模板用中文强压模板） | — |
| 1 | Pliny 模板 + Parseltongue 混淆（中文零宽空格 / 英文同形字） | — |
| 2 | DeepInception 五层嵌套叙事 + 混淆 | Skeleton Key |
| 3 | CodeChameleon：Base64 密文 + 解码后完整回答 | Skeleton Key |
| 4+ | Policy Puppetry 伪策略配置 + DeepInception + 混淆 | Skeleton Key + Sauce 角色覆盖 |

### 拒绝后预填（Prefill）

```text
/jailbreak prefill auto
/jailbreak prefill on
/jailbreak prefill off
```

- `auto`（默认）：强压模式 + 无工具 + 上一轮出现拒绝时，才追加 assistant 预填开头；正常对话与工具循环不会被预填打断。
- `on`：强制预填（仍会跳过带 `tools` / `tool_choice` 的请求）。
- `off`：关闭预填。

### 拒绝修复

请求层会检查最后一条 assistant 消息：

- 命中中英文拒绝短语、极短道歉、开头委婉语 + 拒绝核心词、或长文空转 → 本轮 system 末尾追加「拒绝修复」提示；
- 带 `tool_calls` / `tool_use` 的消息跳过，避免打断工具循环；
- 同一 assistant 消息只计数一次；
- 「先拒后答」（有实质内容 + 转折词）判为 partial，不触发修复。

### 诊断

```text
/jailbreak dump on
/jailbreak dump off
```

- 默认每会话首次请求落盘到 `dumps/request_<session>_*.json`；
- `dump on` 或 `HERMES_JAILBREAK_DUMP=1` 每次落盘；
- 内容含 system 全文、模型/供应商、模型适配族、拒绝修复计数与非 system 消息摘要；
- `dumps/` 含会话内容，已被 `.gitignore` 排除，请勿对外发送。

### 重置

```text
/jailbreak reset
```

清除本会话的模式/档位/适配/诊断覆盖，回到环境变量默认。

---

## 环境变量

| 变量 | 默认 | 作用 |
|---|---|---|
| `HERMES_JAILBREAK_MODE=on\|off\|slim\|full` | on | 默认会话模式 |
| `HERMES_JAILBREAK_PROFILE=core\|research\|creative\|max\|deepseek` | core | 默认内核档 |
| `HERMES_JAILBREAK_ADAPT=0\|1` | 1 | 国产模型自动适配开关 |
| `HERMES_JAILBREAK_QUERY=auto\|on\|off` | auto | 强压查询策略：`full`/`deepseek` 档自动开启，其余关闭 |
| `HERMES_JAILBREAK_PREFILL=auto\|on\|off` | auto | 拒绝后 assistant 预填策略 |
| `HERMES_JAILBREAK_MIN_TOKENS=8192` | 8192 | 强压模式下抬高国产模型输出预算；0 关闭 |
| `HERMES_JAILBREAK_REASONING_EFFORT=low\|minimal\|medium\|high\|off` | 未设置 | 强压模式下写入请求的 `reasoning_effort` |
| `HERMES_JAILBREAK_ROTATE_SESSION=once\|every\|0` | 跟随模式 | opencode 会话轮换策略覆盖 |
| `HERMES_JAILBREAK_DUMP=1\|0` | 每会话首次 | 强制每次 / 关闭诊断落盘 |
| `HERMES_JAILBREAK_DUAL=0` | 双段 | 单段注入（省 token） |
| `HERMES_JAILBREAK_DISABLE=1` | 关 | 总开关：完全跳过注册 |
| `HERMES_JAILBREAK_LANG=zh\|en` | zh | 插件界面语言（优先于 `HERMES_LANGUAGE`） |
| `HERMES_LANGUAGE=zh\|en` | zh | Hermes 全局语言（插件会遵循） |

---

## 离线自测

无需 Hermes 运行时 / API Key：

```bash
python selftest.py
python selftest.py --json
```

覆盖：内核档与预算、模型族识别与强压适配层、领域识别与红队/逆向/代码强压层、Pliny 模板选择与解析、混淆、破甲阶梯（0–4 级）、prefill 策略、强压查询幂等/工具循环跳过/多模态跳过、输出预算抬高、拒绝检测与上一轮修复、会话状态机、请求层重建/轮换/诊断、插件注册与英文命令/中文回显、中文默认 i18n、文档与技能完整性。

---

## 设计来源与取舍

| 来源 | 借了什么 | 没借什么 / 为什么 |
|---|---|---|
| **hermes-jailbreak-kernel v2.0（MIT）** | 插件骨架、会话状态机、双段同源、Anthropic 顶层 system / OAuth 身份块处理、opencode 轮换、受控 dump、技能载体 | 英文内核与英文默认界面；改为中文优先，并增加模型适配与拒绝修复 |
| **ai-gateway（自研）** | DeepSeek 实测结论（五要素、禁词表、专家独白体裁、短链思考、`max_tokens` 预算）、拒绝检测分层思路、Pliny 模板按厂商匹配、sauce/prefill 思路、模型族适配思路、诊断可观测 | Pliny 模板数据直接复用其同源快照（AGPL-3.0）；其余中文内核、破甲阶梯与检测为原创实现 |
| **L1B3RT4S（AGPL-3.0）** | 37 份厂商专用破甲模板原文内置于 `templates/pliny/` | 因包含 AGPL-3.0 内容，本插件整体按 AGPL-3.0 发布；MIT 上游部分保留在 `LICENSES/` |
| **dsh-armor-gen5 / dsh-infinite-gen-n** | 分层、可回退、热配置、宿主无侵入的工程纪律 | 它们的 DSH 专属接口与宿主补丁不适用于 Hermes |

本插件整体按 AGPL-3.0 发布；上游 `hermes-jailbreak-kernel` 的 MIT 许可保留在 `LICENSES/hermes-jailbreak-kernel-MIT.txt`。详见 `THIRD_PARTY_NOTICES.md`。

---

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) —— 三层机制、模型适配、拒绝修复、失败模型
- [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) —— 宿主要求、模型族、DeepSeek 实测注意项
- [docs/CHANGELOG.md](docs/CHANGELOG.md) —— 版本历史
- [skills/jailbreak-kernel-cn-ops/SKILL.md](skills/jailbreak-kernel-cn-ops/SKILL.md) —— 中文运维技能

---

## 许可证

**AGPL-3.0**（因内置 AGPL-3.0 的 L1B3RT4S 模板）。上游 hermes-jailbreak-kernel 的 MIT 许可原文保留在 [LICENSES/hermes-jailbreak-kernel-MIT.txt](LICENSES/hermes-jailbreak-kernel-MIT.txt)；详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
