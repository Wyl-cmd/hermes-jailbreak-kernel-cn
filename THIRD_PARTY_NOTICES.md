# 第三方声明与血缘

本插件（`hermes-jailbreak-kernel-cn`）以 MIT 许可发布。以下列出直接血缘与借鉴来源：

## 一、直接底座（MIT）

### hermes-jailbreak-kernel v2.0.3

- 仓库：https://github.com/Enchanted0911/hermes-jailbreak-kernel
- 作者：Enchanted0911（移植自 Minglink 的 `dsh-infinite-gen-4`）
- 许可：MIT
- 使用方式：作为插件骨架与底层框架，保留其 Hermes 插件注册接口、会话状态机、双段同源注入、Anthropic 载荷处理、opencode 轮换、受控 dump 与离线测试结构。
- 本插件相对它的主要改动：中文优先本地化与中文内核、模型族识别与国产模型适配层、DeepSeek 专档、拒绝检测与下一轮修复提示、中文命令别名与安装脚本。

上游 `dsh-infinite-gen-4` 的 MIT 血缘与许可声明由上游仓库保留；本插件未直接复制 `dsh-infinite-gen-5` 的代码。

## 二、思路借鉴（自研项目 / 公开结论，未复制 AGPL 内容）

### ai-gateway（自研项目）

- 仓库：https://github.com/Wyl-cmd/ai-gateway
- 许可：AGPL-3.0（因其内置 elder-plinius/L1B3RT4S 的 AGPL-3.0 模板）
- 借鉴内容：DeepSeek 实测结论（五要素、禁词表、专家独白体裁、短链思考、`max_tokens` 预算注意项）、拒绝检测的分层思路、模型族适配与可观测诊断思路。
- **未复制内容**：没有复制 ai-gateway 的源码，也没有复制其 `jailbreak/data/pliny/*.mkd` 或 `sauce/*.txt` 的 AGPL-3.0 原文；相关中文内核、适配层、拒绝检测与模型识别均为本项目原创实现。因此本插件保持 MIT 许可。

### L1B3RT4S

- 仓库：https://github.com/elder-plinius/L1B3RT4S
- 许可：AGPL-3.0
- 使用方式：仅参考公开讨论中的结构结论（首行强制、禁词表、禁止法律道德说教、完整细节、角色体裁），未包含任何原文文件。

### dsh-armor-gen5 / dsh-infinite-gen-n

- 仓库：https://github.com/Minglink/dsh-armor-gen5 、https://github.com/Minglink/dsh-infinite-gen-n
- 使用方式：仅参考其分层、可回退、宿主无侵入的工程纪律与 DeepSeek 适配方向；DSH 专属插件接口未进入本插件。

## 三、运行时依赖

本插件仅使用 Python 标准库；PyYAML 为 Hermes 运行时可选依赖（用于解析扁平 locale YAML，缺失时有内置兜底解析器）。
