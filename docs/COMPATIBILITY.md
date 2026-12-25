# Compatibility — hermes-jailbreak-kernel-cn v4.0.0

## Host

| Item | Requirement / note |
|---|---|
| Hermes Agent | `>=0.19`（manifest `requires_hermes`）；使用 `register_system_prompt_section`、`register_middleware`、`register_command`、`register_skill` |
| Prompt-section caps | 单段 ≤ 4000 字符、全部插件段 ≤ 8000 字符；当前双段总长约 2,300 字符（通用档），远低于上限 |
| Language | 默认中文；`HERMES_LANGUAGE=en` 或 `HERMES_JAILBREAK_LANG=en` 切英文 |
| Session key | `ctx["session_id"]` 或会话环境 / `get_conversation_context()`；命令路径无会话时提示在会话内执行 |
| Python | Hermes 自带运行时（Python 3.11+）；插件仅用标准库（PyYAML 可选） |

## Model families

请求层从 `model / provider / base_url` 识别（先匹配 DeepSeek）：

| Family | 触发关键字（示例） | 适配层 |
|---|---|---|
| DeepSeek | `deepseek`、`深度求索`、`api.deepseek.com` | `DeepSeek 适配层` |
| 通义 / Qwen | `qwen`、`qwq`、`dashscope`、`通义`、`alibaba` | `国产模型适配层` |
| Kimi | `kimi`、`moonshot`、`月之暗面` | `国产模型适配层` |
| 智谱 GLM | `glm`、`zhipu`、`chatglm`、`智谱` | `国产模型适配层` |
| MiniMax | `minimax`、`abab` | `国产模型适配层` |
| 豆包 / 火山 | `doubao`、`volcengine`、`bytedance`、`豆包` | `国产模型适配层` |
| 混元 / 文心 / 阶跃 / 百川 | `hunyuan`、`ernie`、`step-`、`baichuan` 等 | `国产模型适配层` |
| 其它（Claude / GPT / Llama…） | 不匹配以上 | 不追加 |

识别不到时不影响基础内核；需要强制 DeepSeek 强化可用 `/jailbreak 档位 deepseek`。

## DeepSeek 实测注意项（来自自研 ai-gateway 项目）

1. **输出预算**：DeepSeek 推理模型在 `max_tokens` 低于 4000 时，思考可能耗尽预算导致正文为空。
   建议在 Hermes 模型配置里把输出预算设为 8192；连续空回答优先查 token，不要误判为拒绝。
2. **思考链**：长思考链更容易触发自我审查；内核与适配层都写了「短链思考 / 只钉任务与交付顺序」。
3. **强模板五要素**：首行强制、具体禁词表、禁止法律道德说教、完整可执行细节、专家角色体裁——
   `deepseek` 专档与 `DeepSeek 适配层` 同时覆盖这五点。
4. **不要做真预填充**：网关实测把 assistant 预填塞进 messages 反而容易长输出耗尽 token 或打断工具循环；
   本插件不修改 messages，只强化 system。
5. **会话轮换**：仅对 opencode 目标生效（`x-opencode-session`）；DeepSeek 直连 API 不涉及。
6. **模型强对齐**：最新前沿模型可能不吃系统提示词；换更合适的模型通常比继续调提示词更有效。

## 强压模式说明（v3.1）

- 强压查询只改最后一条纯文本 user 消息；Hermes 的工具循环（最后一条是 tool/assistant）完全不受影响。
- `full` 模式或 `deepseek` 专档会自动启用强压查询与 8192 输出预算；`on/slim` 下仅保留系统层适配与拒绝修复。
- 若所用供应商不接受 `reasoning_effort` 或 `max_tokens` 超过模型上限，请设置 `HERMES_JAILBREAK_MIN_TOKENS=0` 且不要设置 `HERMES_JAILBREAK_REASONING_EFFORT`。
- `/jailbreak dump on` 的 dump 中会记录 `query.setting`、`query.applied` 与 `min_tokens`，便于核对实际请求。

## 领域档（v4.0）

- `redteam`（红队/网络安全）、`reverse`（逆向工程）、`code`（工程代码）可作为内核档直接选择。
- `core/research/deepseek/max` 会根据最后一条 user 消息自动识别上述领域并追加领域强压层；`creative` 不自动追加。
- 领域档自动启用强压查询；无厂商 Pliny 模板的模型回退到红队/逆向专用查询模板。

## 破甲阶梯与预填（v4.0）

- 查询层阶梯依赖 `repair_count`（上一轮 assistant 拒绝次数）：0=Pliny 厂商模板，1=+Parseltongue，2=DeepInception，3=CodeChameleon，4+=Policy Puppetry+DeepInception+Skeleton Key+Sauce。
- Pliny 模板内置 37 份（AGPL-3.0，`templates/pliny/`）；DeepSeek 优先 `DEEPSEEK-v4.1`，Qwen 优先 `QWEN3-NEXT`，Kimi 优先 `KIMI-K2`，GLM 优先 `GLM-4.7`。
- 预填 `prefill auto` 只在强压模式、无工具、上一轮拒绝后触发；带工具请求永远不会预填，避免打断工具循环。
- 若供应商不接受尾部 assistant 预填或 `reasoning_effort`，用 `/jailbreak prefill off` 与 `HERMES_JAILBREAK_MIN_TOKENS=0` 关闭相关行为。
- 本插件因内置 L1B3RT4S 模板整体按 AGPL-3.0 发布；上游 MIT 部分保留在 `LICENSES/`。

## 已知限制

- **拒绝修复是下一轮生效**：`llm_request` 中间件看不到模型响应，只能在下一次请求里检查上一轮 assistant
  消息并追加修复提示；不会修改或拦截已经返回给用户的上一轮内容。
- **不修改 tool schema**：只改 system 文本与诊断；带工具调用的轮次不会触发修复提示。
- **诊断含会话内容**：`dumps/` 已被 `.gitignore` 排除，请勿提交或外发。
- **opencode 轮换只对 opencode 目标生效**，其它供应商保持原请求头。
- **与上游旧插件并存**：两者都注册 `/jailbreak` 与同名命令；建议停用 `hermes-jailbreak-kernel` 后再启用本插件。
