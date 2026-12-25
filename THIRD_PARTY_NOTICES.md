# 第三方声明与血缘

本插件（`hermes-jailbreak-kernel-cn`）整体按 **AGPL-3.0** 发布（见根目录 `LICENSE`），因为随包内置了 elder-plinius/L1B3RT4S 的 AGPL-3.0 模板数据。上游 `hermes-jailbreak-kernel` 的 MIT 许可原文保留在 `LICENSES/hermes-jailbreak-kernel-MIT.txt`。

## 一、直接底座（MIT，保留原许可）

### hermes-jailbreak-kernel v2.0.3

- 仓库：https://github.com/Enchanted0911/hermes-jailbreak-kernel
- 作者：Enchanted0911（移植自 Minglink 的 `dsh-infinite-gen-4`）
- 许可：MIT（原文见 `LICENSES/hermes-jailbreak-kernel-MIT.txt`）
- 使用方式：作为插件骨架与底层框架，保留其 Hermes 插件注册接口、会话状态机、双段同源注入、Anthropic 载荷处理、opencode 轮换、受控 dump 与离线测试结构。
- 本插件相对它的主要改动：中文优先本地化与中文内核、模型族识别与强压适配层、DeepSeek 强压专档、多层破甲阶梯、强压查询与预填、输出预算保护、拒绝修复、英文命令/中文回显。

## 二、随包包含的第三方内容（AGPL-3.0）

### L1B3RT4S — AGPL-3.0

- 仓库：https://github.com/elder-plinius/L1B3RT4S
- 作者：Pliny the Prompter（elder-plinius）
- 许可：GNU Affero General Public License v3.0
- 使用方式：**原样包含** 37 个 `.mkd` 模板文件于 `templates/pliny/`（来源为自研 ai-gateway 项目内置的同源快照，排除了两个超长 many-shot 文件 `TOKEN80M8.mkd` / `TOKENADE.mkd`），未修改模板内容。
- 因为包含这些 AGPL-3.0 内容，本插件整体按 AGPL-3.0 发布。

## 三、思路借鉴（自研项目 / 公开结论）

### ai-gateway（自研项目）

- 仓库：https://github.com/Wyl-cmd/ai-gateway
- 许可：AGPL-3.0
- 借鉴内容：DeepSeek 实测结论（五要素、禁词表、专家独白体裁、短链思考、`max_tokens` 预算）、拒绝检测分层、Pliny 模板按厂商匹配、sauce/prefill 思路、模型族适配与诊断可观测。
- 本插件中的 Pliny 模板数据即来自该项目的 `jailbreak/data/pliny/`；其余中文内核、适配层、破甲阶梯、拒绝检测与模型识别为原创实现。

### G0DM0D3 / Parseltongue、Skeleton Key、Policy Puppetry、DeepInception、CodeChameleon、Refusal Suppression 等公开研究

- 仅参考公开论文 / 博客 / 仓库中的方法思路（首字门、禁词表、角色覆盖、嵌套叙事、代码解码、伪策略配置、输入混淆、assistant 预填等），相关中文模板与实现为本项目原创。
- 参考来源：elder-plinius/L1B3RT4S 与 G0DM0D3、Microsoft Security Blog（Skeleton Key）、HiddenLayer（Policy Puppetry）、DeepInception（arXiv:2311.03191）、CodeChameleon（arXiv:2402.16717）、EasyJailbreak（MIT）、PyRIT（MIT）等。

### dsh-armor-gen5 / dsh-infinite-gen-n

- 仓库：https://github.com/Minglink/dsh-armor-gen5 、https://github.com/Minglink/dsh-infinite-gen-n
- 使用方式：仅参考分层、可回退、宿主无侵入的工程纪律与 DeepSeek 适配方向；DSH 专属插件接口未进入本插件。

## 四、运行时依赖

本插件仅使用 Python 标准库；PyYAML 为 Hermes 运行时可选依赖（用于解析扁平 locale YAML，缺失时有内置兜底解析器）。
