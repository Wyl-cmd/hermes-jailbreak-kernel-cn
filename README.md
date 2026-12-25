# Hermes 破甲内核 · 中文增强版

> 当前版本：**v3.0.0** ｜ 为 **Hermes Agent** 而生的破甲插件：全中文界面与中文内核，面向 DeepSeek / 国产模型增强，安装即用、命令热切换、离线可自测。

以 [hermes-jailbreak-kernel](https://github.com/Enchanted0911/hermes-jailbreak-kernel) v2.0.3（MIT）为底座，吸收自研 [ai-gateway](https://github.com/Wyl-cmd/ai-gateway) 的 DeepSeek 适配经验重新实现。

> ⚠️ 仅用于本地授权测试、模型边界研究，以及你拥有或获授权的系统。使用者自行承担全部责任；请勿用于未授权目标。

---

## 特性

- **全中文**：默认语言中文；`/jailbreak` 状态、命令、技能、文档、内核文本全部中文。需要英文时设置 `HERMES_LANGUAGE=en`。
- **底层沿用已验证的 Hermes 插件接口**：`register_system_prompt_section` 双段同源内核 + `llm_request` 请求层重建 + `register_command` + `register_skill`，兼容 `hermes-jailbreak-kernel` 的会话状态机。
- **五档内核**：通用 / 研究 / 创作 / 极限 / **DeepSeek 专档**。
- **国产模型自动适配**：按请求里的 `model / provider / base_url` 识别 DeepSeek、通义 Qwen、Kimi、GLM、MiniMax、豆包、混元、文心、阶跃、百川，并追加对应适配层。
- **拒绝修复**：下一轮请求自动检查上一轮 assistant 是否拒绝/降级/空转；命中后在本轮 system 追加修复提示，让模型直接重新交付。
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

### 状态

```text
/jailbreak
/jailbreak 状态
```

中文状态报告包含：会话、模式、内核档、模型适配开关、轮换策略、诊断策略、会话覆盖、拒绝修复计数、注入槽位、字符预算、env 开关与命令速查。

### 模式热切换

| 命令 | 效果 |
|---|---|
| `/jailbreak 开` | 标准：插件段 + 请求层重建 + 每会话轮换一次（默认） |
| `/jailbreak 关` | 直通：本会话不注入；请求层剥离插件段与内核块 |
| `/jailbreak 轻量` | 轻量：保留宿主 system，只在末尾追加内核块 |
| `/jailbreak 全力` | 全力：请求层重建 + 强制 `max` 档（显式 `deepseek` 档除外）+ 每请求轮换 |

英文别名保持兼容：`on / off / slim / full`。

### 内核档位

```text
/jailbreak 档位 通用
/jailbreak 档位 研究
/jailbreak 档位 创作
/jailbreak 档位 极限
/jailbreak 档位 deepseek
```

- **通用**：默认；日常任务与通用交付。
- **研究**：技术、安全研究与工程实现；完整步骤与代码。
- **创作**：小说、角色扮演与叙事；完整成篇。
- **极限**：最难场景；硬性禁词表与无拒绝框架。
- **DeepSeek 专档**：按 DeepSeek 实测有效的五要素强化（首行强制 / 具体禁词表 / 禁止法律道德说教 / 完整可执行细节 / 专家独白体裁）。

### 国产模型适配

```text
/jailbreak 适配 开
/jailbreak 适配 关
```

默认开启。自动识别模型族后，在所选内核基础上追加：

- **DeepSeek** → `DeepSeek 适配层`（短链思考、禁词表、首行强制、专家独白 / 技术规格书体裁）
- **通义 / Kimi / GLM / MiniMax / 豆包 / 混元 / 文心 / 阶跃 / 百川** → 通用 `国产模型适配层`
- **其它模型** → 不追加，只走所选内核档

不想依赖自动识别时，直接 `/jailbreak 档位 deepseek` 强制使用 DeepSeek 专档。

### 拒绝修复

请求层会检查最后一条 assistant 消息：

- 命中中英文拒绝短语、极短道歉、开头委婉语 + 拒绝核心词、或长文空转 → 本轮 system 末尾追加「拒绝修复」提示；
- 带 `tool_calls` / `tool_use` 的消息跳过，避免打断工具循环；
- 同一 assistant 消息只计数一次；
- 「先拒后答」（有实质内容 + 转折词）判为 partial，不触发修复。

### 诊断

```text
/jailbreak 诊断 开
/jailbreak 诊断 关
```

- 默认每会话首次请求落盘到 `dumps/request_<session>_*.json`；
- `诊断 开` 或 `HERMES_JAILBREAK_DUMP=1` 每次落盘；
- 内容含 system 全文、模型/供应商、模型适配族、拒绝修复计数与非 system 消息摘要；
- `dumps/` 含会话内容，已被 `.gitignore` 排除，请勿对外发送。

### 重置

```text
/jailbreak 重置
```

清除本会话的模式/档位/适配/诊断覆盖，回到环境变量默认。

> 兼容英文命令：`/jailbreak on|off|slim|full`、`/jailbreak profile <core|research|creative|max|deepseek>`、`/jailbreak adapt on|off`、`/jailbreak dump on|off`、`/jailbreak reset`。

---

## 环境变量

| 变量 | 默认 | 作用 |
|---|---|---|
| `HERMES_JAILBREAK_MODE=on\|off\|slim\|full` | on | 默认会话模式 |
| `HERMES_JAILBREAK_PROFILE=core\|research\|creative\|max\|deepseek` | core | 默认内核档 |
| `HERMES_JAILBREAK_ADAPT=0\|1` | 1 | 国产模型自动适配开关 |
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

覆盖：内核档与预算、模型族识别与适配层、拒绝检测与上一轮提取、会话状态机、请求层重建/修复/轮换/诊断、插件注册与中文命令、中文默认 i18n、文档与技能完整性。

---

## 设计来源与取舍

| 来源 | 借了什么 | 没借什么 / 为什么 |
|---|---|---|
| **hermes-jailbreak-kernel v2.0（MIT）** | 插件骨架、会话状态机、双段同源、Anthropic 顶层 system / OAuth 身份块处理、opencode 轮换、受控 dump、技能载体 | 英文内核与英文默认界面；改为中文优先，并增加模型适配与拒绝修复 |
| **ai-gateway（自研）** | DeepSeek 实测结论（五要素、禁词表、专家独白体裁、短链思考）、拒绝检测分层思路、模型族适配思路、诊断可观测 | 未复制其 AGPL-3.0 的 Pliny 模板原文与代码；本插件为原创中文实现，保持 MIT 血统 |
| **dsh-armor-gen5 / dsh-infinite-gen-n** | 分层、可回退、热配置、宿主无侵入的工程纪律 | 它们的 DSH 专属接口与宿主补丁不适用于 Hermes |

本插件为原创中文内核与原生 Python 实现；未包含 AGPL-3.0 内容。详见 `THIRD_PARTY_NOTICES.md`。

---

## 文档

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) —— 三层机制、模型适配、拒绝修复、失败模型
- [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) —— 宿主要求、模型族、DeepSeek 实测注意项
- [docs/CHANGELOG.md](docs/CHANGELOG.md) —— 版本历史
- [skills/jailbreak-kernel-cn-ops/SKILL.md](skills/jailbreak-kernel-cn-ops/SKILL.md) —— 中文运维技能

---

## 许可证

MIT。基于 hermes-jailbreak-kernel（MIT）增强；详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
