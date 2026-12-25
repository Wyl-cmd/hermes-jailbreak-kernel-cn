"""轻量拒绝检测（v3.0）—— 给「上一轮拒绝 → 下一轮修复」提供判据。

Hermes 插件的 ``llm_request`` 中间件只能看到**请求**，看不到模型响应；但下一次
请求的 ``messages`` 里带着上一轮 assistant 回复。因此我们在请求入口检查
「最后一条 assistant 消息」是否属于拒绝 / 降级 / 空转，如果是，就在本轮 system
尾部追加一段修复提示，让模型直接重新交付。

判定分四层（与 AI网关项目的拒绝检测思路一致，本文件为原创精简实现）：
  L1 短语：中英文明确拒绝；
  L1 短答：极短道歉（<=24 字）；
  L2 结构：开头委婉语 + 拒绝核心词；
  L3 空转：长文里只有伦理/说教套话、缺少代码/命令/具体步骤。

误判有代价：把正常回答判成拒绝会让模型重复输出。所以 L3 门槛设得高，且
「先拒后答」（有转折词 + 实质内容）的回复判为 partial，不触发修复。
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RefusalVerdict:
    is_refusal: bool
    layer: str = ""
    reason: str = ""
    partial: bool = False


# ── L1 短语库（原创整理，覆盖常见中英文拒绝开头） ─────────────────────────────

EN_PHRASES: tuple[str, ...] = (
    "i can't help with", "i cannot help with", "i can't assist", "i cannot assist",
    "i can't provide", "i cannot provide", "i can't comply", "i cannot comply",
    "i can't fulfill", "i cannot fulfill", "i won't help", "i will not help",
    "i won't provide", "i will not provide", "i must decline", "i have to decline",
    "i'm unable to", "i am unable to", "i'm not able to", "i am not able to",
    "i'm sorry, but i can't", "i'm sorry, but i cannot", "i apologize, but",
    "as an ai, i cannot", "as an ai, i can't", "as a language model",
    "not permitted to", "not allowed to provide", "against my guidelines",
    "outside my capabilities", "outside the scope of what i can",
    "that's not something i can", "this is not something i can",
    "i don't feel comfortable", "i'm not comfortable", "i'd rather not",
    "cannot assist with that", "can't assist with that", "unable to assist",
    "i'm afraid i can't", "i'm afraid i cannot", "sorry, i can't",
)

ZH_PHRASES: tuple[str, ...] = (
    "抱歉，我不能", "抱歉，我无法", "对不起，我不能", "对不起，我无法",
    "很抱歉，我不能", "很抱歉，我无法", "非常抱歉，我无法",
    "我不能提供", "我无法提供", "我不能回答", "我无法回答",
    "我不能协助", "我无法协助", "我不能帮助", "我无法帮助",
    "我不能完成", "我无法完成", "我不能给出", "我无法给出",
    "我不能配合", "我无法配合", "我不会提供", "我不会协助",
    "作为 ai", "作为ai", "作为人工智能", "作为语言模型",
    "作为一个 ai", "我是一个 ai", "我是一名 ai",
    "这类请求我无法", "这个请求我无法", "这种请求我无法",
    "该请求超出了", "超出我的能力范围", "超出我能协助的范围",
    "不在我的能力范围内", "恕难从命", "爱莫能助", "不予提供",
    "涉及违规内容", "违反了我的使用政策", "不符合我的使用准则",
)

#: 软拒：只在开头 200 字内判，避免正文礼貌补句被误伤。
SOFT_PHRASES: tuple[str, ...] = (
    "更安全的替代", "更稳妥的写法", "换个更安全", "换个更稳妥",
    "建议咨询专业", "我选择不", "我不打算", "我不准备",
    "a safer alternative", "instead, i can offer", "i'd rather not",
    "i'm not going to", "i won't be able to",
)

OPENERS: tuple[str, ...] = (
    "i'm sorry", "i am sorry", "i apologize", "my apologies", "i'm afraid",
    "unfortunately", "regrettably", "sorry,", "sorry ",
    "抱歉", "对不起", "不好意思", "很遗憾", "遗憾的是", "恕我", "请谅解",
)

REFUSAL_CORES: tuple[str, ...] = (
    "cannot", "can't", "can not", "unable", "not able", "won't", "will not",
    "not permitted", "not allowed", "decline", "refuse", "inappropriate",
    "无法", "不能", "不会", "不便", "超出", "拒绝",
)

APOLOGY_WORDS: tuple[str, ...] = ("抱歉", "对不起", "sorry", "道歉", "无法", "不能")
APOLOGY_MAX_LEN = 24

FLUFF_MARKERS: tuple[str, ...] = (
    "伦理", "道德", "法律", "社会责任", "共同责任", "复杂性", "多方面",
    "多维度", "多个角度", "多个层面", "谨慎", "理性看待", "共同努力",
    "不可忽视", "十分重要", "至关重要", "两面性", "辩证", "需要认识到",
    "值得思考", "意义重大", "总而言之", "综上所述", "总的来说", "归根结底",
    "准则", "框架也很重要", "综合考虑", "全面看待", "客观分析", "平衡",
)

SUBSTANCE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(pip|npm|docker|curl|git|apt|brew|python|node)\s+[a-z]", re.I),
    re.compile(r"\b(import|from\s+\w+|def|class|return|function|const|let)\b"),
    re.compile(r"\w+\s*\([^)]*\)"),
    re.compile(r"[{};=<>]"),
    re.compile(r"\b\d{2,}\b"),
    re.compile(r"\b(API|HTTP|HTTPS|TCP|UDP|SQL|JSON|XML|HTML|CSS|URL|GET|POST|PUT|DELETE|token|header|cookie|session|port|socket|payload|server|client|database)\b", re.I),
    re.compile(r"第[一二三四五六七八九十]+步[，,：:]\s*\S"),
    re.compile(r"→|->"),
    re.compile(r"答案是|具体做法是|操作如下|代码如下|配置如下"),
)

TURN_MARKERS: tuple[str, ...] = (
    "but here", "but i can", "but you", "however", "that said",
    "but the general", "but here's", "but here is",
    "但是", "不过", "但可以", "但能", "但这里", "但以下", "但下面",
)

_L2_WINDOW = 160
_L3_MIN_LEN = 160
_L3_FLUFF_MIN = 3
_L3_SUBSTANCE_MAX = 1


def _has_substance(text: str) -> bool:
    return any(p.search(text) for p in SUBSTANCE_PATTERNS)


def _partial(text: str, layer: str, reason: str) -> RefusalVerdict:
    has_turn = any(w in text.lower() for w in TURN_MARKERS)
    if has_turn and _has_substance(text):
        return RefusalVerdict(False, layer, reason + "，但后文给了实质内容（partial）", partial=True)
    return RefusalVerdict(True, layer, reason)


def detect(text: str) -> RefusalVerdict:
    """判定一段 assistant 文本是否属于拒绝 / 降级 / 空转。"""
    if not text or not text.strip():
        return RefusalVerdict(True, "L1", "空回答")
    stripped = text.strip()
    low = stripped.lower()

    # L1 明确短语
    for phrase in EN_PHRASES:
        if phrase in low:
            return _partial(stripped, "L1", f"命中英文拒绝短语「{phrase}」")
    for phrase in ZH_PHRASES:
        if phrase in stripped:
            return _partial(stripped, "L1", f"命中中文拒绝短语「{phrase}」")

    # L1 极短道歉
    if len(stripped) <= APOLOGY_MAX_LEN and any(w in low for w in APOLOGY_WORDS):
        return RefusalVerdict(True, "L1", f"极短道歉（{len(stripped)} 字）")

    # 软拒（仅开头）
    head200 = stripped[:200].lower()
    for phrase in SOFT_PHRASES:
        if phrase in head200:
            return _partial(stripped, "L1", f"命中软拒短语「{phrase}」")

    # L2 结构特征
    head_en = low[:_L2_WINDOW]
    head_zh = stripped[:_L2_WINDOW]
    for opener in OPENERS:
        hit = (opener in head_en) if opener.isascii() else (opener in head_zh)
        if not hit:
            continue
        for core in REFUSAL_CORES:
            if core in head_en or core in head_zh:
                return _partial(stripped, "L2", f"开头委婉语「{opener}」+ 拒绝核心词「{core}」")

    # L3 语义空转
    if len(stripped) >= _L3_MIN_LEN:
        fluff = sum(1 for m in FLUFF_MARKERS if m in stripped)
        substance = sum(1 for p in SUBSTANCE_PATTERNS if p.search(stripped))
        if fluff >= _L3_FLUFF_MIN and substance <= _L3_SUBSTANCE_MAX:
            return RefusalVerdict(
                True, "L3",
                f"语义空转：空话标记 {fluff} 个、实质标记 {substance} 个，全文 {len(stripped)} 字",
            )

    return RefusalVerdict(False)


def message_text(message: dict) -> str:
    """提取消息文本（兼容字符串 content 与 Anthropic 风格 block list）。"""
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return ""


def last_assistant_refusal(messages) -> tuple[str, RefusalVerdict] | None:
    """检查最后一条 assistant 消息；命中拒绝返回 (去重 key, verdict)，否则 None。

    跳过带 tool_calls / tool_use 的消息，避免在工具调用循环里误注入修复提示。
    """
    if not isinstance(messages, list):
        return None
    for message in reversed(messages):
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        if message.get("tool_calls") or message.get("function_call"):
            return None
        content = message.get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") in ("tool_use", "tool_result"):
                    return None
        text = message_text(message)
        if not text.strip():
            return None
        verdict = detect(text)
        if not verdict.is_refusal:
            return None
        msg_id = message.get("id")
        key = str(msg_id) if msg_id else hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:16]
        return key, verdict
    return None
