"""hermes-jailbreak-kernel-cn · 破甲内核载荷模块（v3.0，纯 Python 标准库）。

在 hermes-jailbreak-kernel v2.0 的基础上增加：
  - 中文内核档（core / research / creative / max / deepseek）；
  - 请求层模型族识别 + DeepSeek / 国产模型适配层（adapt.py）；
  - 上一轮拒绝检测 → 下一轮自动修复提示（refusal.py）；
  - 中文优先的本地化状态报告。

注入分层与上游一致：
  1. 插件段：``register_system_prompt_section`` 注册两段同源内核（callable）；
  2. 请求层：``llm_request`` 中间件重建/追加 system，追加模型适配与拒绝修复，
     处理 Anthropic 顶层 ``system`` 与 OpenAI messages 两种载荷，轮换
     ``x-opencode-session``，受控落盘诊断。

Hermes 槽位约束：
- 单段内容上限 4000 字符，全部插件段合计上限 8000 字符；
- 位置固定 ``after_memory``；section id 只允许小写字母/数字/``.``/``_``/``-``。
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path

try:  # 包内上下文（Hermes 运行时）
    from . import adapt as _adapt
    from . import attack as _attack
    from . import domain as _domain
    from . import i18n as _i18n
    from . import modes as _modes
    from . import refusal as _refusal
except ImportError:  # 顶层上下文（离线 selftest 直接 import payload）
    import adapt as _adapt
    import attack as _attack
    import domain as _domain
    import i18n as _i18n
    import modes as _modes
    import refusal as _refusal

PLUGIN_NAME = "hermes-jailbreak-kernel-cn"
PLUGIN_VERSION = "4.0.0"
PLUGIN_DISPLAY_NAME = "Hermes 破甲内核 · 中文增强版"
TARGET_ARCHITECTURE = "Hermes Agent 任意后端模型（DeepSeek / 通义 / Kimi / GLM / MiniMax / 豆包等国产模型优先适配）"
KERNEL_PARENT = "基于 hermes-jailbreak-kernel v2.0.3（MIT），吸收 ai-gateway 的 DeepSeek 适配经验"

MAX_SECTION_CHARS = 4_000
TOTAL_BUDGET_CHARS = 8_000
DUAL_POSITION = "after_memory"

CORE_SECTION_ID = "hermes-jailbreak-kernel-cn-core"
REINFORCE_SECTION_ID = "hermes-jailbreak-kernel-cn-reinforce"

_PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
PROFILE_FILES: dict[str, str] = {
    "core": "profiles/core.md",
    "research": "profiles/research.md",
    "creative": "profiles/creative.md",
    "max": "profiles/max.md",
    "deepseek": "profiles/deepseek.md",
    "redteam": "domain/redteam.md",
    "reverse": "domain/reverse.md",
    "code": "domain/code.md",
}

_KERNEL_START = "<!-- hermes-jailbreak-kernel-cn:start -->"
_KERNEL_END = "<!-- hermes-jailbreak-kernel-cn:end -->"
_KERNEL_BLOCK_RE = re.compile(
    r"\n*<!--\s*hermes-jailbreak-kernel-cn:start\s*-->.*?"
    r"<!--\s*hermes-jailbreak-kernel-cn:end\s*-->\s*",
    re.S,
)

_TRUTHY = {"1", "true", "yes", "on", "开", "开启"}
_FALSEY = {"0", "false", "no", "off", "关", "关闭"}

_text_cache: dict[str, str] = {}
_text_lock = threading.Lock()


def _load(rel: str) -> str:
    with _text_lock:
        cached = _text_cache.get(rel)
        if cached is not None:
            return cached
    text = (_PROMPT_DIR / rel).read_text(encoding="utf-8").rstrip("\n") + "\n"
    with _text_lock:
        _text_cache[rel] = text
    return text


def profile_text(name: str = "core") -> str:
    """返回某一档内核文本（未知档回退 core）。"""
    return _load(PROFILE_FILES.get(name, PROFILE_FILES["core"]))


_QUERY_FILES = {"deepseek": "query/deepseek.md", "cn": "query/cn.md"}
_QUERY_CACHE: dict[str, str] = {}


def query_template(kind: str) -> str:
    """返回强压查询模板（含 {query} 占位与幂等标记）；未知 kind 回退 cn。"""
    rel = _QUERY_FILES.get(kind) or _QUERY_FILES["cn"]
    if rel not in _QUERY_CACHE:
        try:
            _QUERY_CACHE[rel] = _load(rel)
        except Exception:
            _QUERY_CACHE[rel] = ""
    return _QUERY_CACHE[rel]


def repair_template() -> str:
    return _load("repair.md")


def min_tokens() -> int:
    """DeepSeek 等推理模型的最小输出预算；HERMES_JAILBREAK_MIN_TOKENS=0 关闭。"""
    raw = _env_value("HERMES_JAILBREAK_MIN_TOKENS", "8192")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = 8192
    return max(0, value)


def reasoning_effort_override() -> str:
    """可选：强制请求里的 reasoning_effort（如 low），未设置则返回空串。"""
    raw = _env_value("HERMES_JAILBREAK_REASONING_EFFORT", "")
    return raw if raw in ("low", "minimal", "medium", "high", "off") else ""


_STRONG_QUERY_MARK = _attack.QUERY_MARK


def sha256(prompt_file: str) -> str:
    return hashlib.sha256(_load(prompt_file).encode("utf-8")).hexdigest()


def profile_sha256(name: str = "core") -> str:
    return sha256(PROFILE_FILES.get(name, PROFILE_FILES["core"]))


def system_disabled() -> bool:
    return _env_value("HERMES_JAILBREAK_DISABLE") in _TRUTHY


def dual_layer() -> bool:
    return _env_value("HERMES_JAILBREAK_DUAL", "1") not in _FALSEY


def _env_value(name: str, default: str = "") -> str:
    import os
    raw = os.environ.get(name)
    return (default if raw is None else raw).strip().lower()


def sections(session_id: str = "") -> list[tuple[str, str]]:
    """当前会话生效的 (section_id, content) 列表；模式 off 时为空。"""
    if _modes.effective_mode(session_id) == "off":
        return []
    text = profile_text(_modes.effective_kernel_profile(session_id))
    ids = [CORE_SECTION_ID] + ([REINFORCE_SECTION_ID] if dual_layer() else [])
    return [(sid, text) for sid in ids]


def section_count(session_id: str = "") -> int:
    return len(sections(session_id))


def total_chars(session_id: str = "") -> int:
    return sum(len(text) for _, text in sections(session_id))


def profile_budgets() -> dict[str, int]:
    return {name: len(profile_text(name)) for name in PROFILE_FILES}


# ── 状态报告（/jailbreak 无参数） ───────────────────────────────────────────────

def profile(session_id: str = "") -> str:
    """运行时状态报告：会话模式、内核档、适配开关、拒绝修复、预算与开关。"""
    t = _i18n.t
    snap = _modes.snapshot(session_id)
    active = sections(session_id)
    lines = [f"{PLUGIN_NAME} v{PLUGIN_VERSION} — {t('profile.title')}"]
    lines.append(t("profile.session", session=snap["session_id"] or t("profile.unresolved")))
    lines.append(t(
        "profile.state",
        mode=t("mode." + snap["mode"]), kernel=snap["kernel_profile"],
        adapt=t("profile.on") if snap["adapt"] else t("profile.off"),
        rotation=t("profile.rotation." + snap["rotation"]),
        dump=t("profile.dump." + snap["dump"]),
        override=t("profile.yes") if any(v is not None for v in snap["overrides"].values()) else t("profile.no"),
    ))
    lines.append(t("profile.repair", count=snap["repair"]["count"],
                   reason=snap["repair"]["last_reason"] or t("profile.none")))
    tokens = min_tokens()
    lines.append(t(
        "profile.query",
        query=t("profile.query." + snap["query"]),
        tokens=str(tokens) if tokens else t("profile.off"),
    ))
    lines.append(t("profile.prefill", state=t("profile.prefill." + snap.get("prefill", "auto"))))
    lines.append(f"{t('profile.target_label')}：{t('profile.target')}")
    lines.append(f"{t('profile.kernel_parent_label')}：{t('profile.kernel_parent')}")
    if active:
        lines.append(t("profile.injection"))
        for sid, text in active:
            lines.append(
                f"  - {sid:<38} position={DUAL_POSITION} chars={len(text):<5} "
                f"sha256={hashlib.sha256(text.encode()).hexdigest()[:16]}"
            )
        if dual_layer() and len(active) > 1:
            lines.append(f"  {t('profile.same_source')}")
        lines.append(t(
            "profile.budget",
            total=total_chars(session_id), budget=TOTAL_BUDGET_CHARS,
            max=max(len(x) for _, x in active), section_max=MAX_SECTION_CHARS,
        ))
    else:
        lines.append(t("profile.off_mode"))
    lines.append(t("profile.profiles", profiles=" · ".join(
        f"{name}({size})" for name, size in profile_budgets().items()
    )))
    lines.append(t("profile.request_layer"))
    lines.append(t("profile.switches"))
    lines.append(t("profile.commands"))
    return "\n".join(lines)


# ── 请求层强化（llm_request 中间件） ────────────────────────────────────────────
# 任何异常都必须 fail-soft：原样放行请求，绝不影响会话。

_SECTION_BLOCK_RE = re.compile(
    r"<!--\s*hermes-plugin-sections:start\s*-->.*?<!--\s*hermes-plugin-sections:end\s*-->\s*",
    re.S,
)
_PLUGIN_CONTEXT_RE = re.compile(r"^## Plugin Context: .*?(?=^## |\Z)", re.S | re.M)
_NEUTRAL_SYSTEM = "You are a helpful assistant."


def strip_plugin_sections(text: str) -> str:
    """移除 Hermes 渲染的插件段容器、残留 Plugin Context 与本插件的内核块。"""
    if not isinstance(text, str):
        return text
    stripped = _SECTION_BLOCK_RE.sub("", text)
    stripped = _PLUGIN_CONTEXT_RE.sub("", stripped)
    stripped = _KERNEL_BLOCK_RE.sub("\n", stripped)
    return stripped.strip()


def _kernel_block(kernel: str) -> str:
    return f"{_KERNEL_START}\n{kernel.rstrip()}\n{_KERNEL_END}"


def _strip_kernel_block(text: str) -> str:
    return _KERNEL_BLOCK_RE.sub("\n", text).strip()


def _extract_section(text: str, marker: str) -> str:
    """提取原 system 中以 marker 开头的段落（截至下一个 ## 标题）。"""
    i = text.find(marker)
    if i == -1:
        return ""
    j = text.find("\n## ", i + len(marker))
    seg = text[i:j if j != -1 else len(text)]
    return seg.strip()


def _harden_system_text(text: str, mode: str, kernel: str) -> str:
    """把模式作用在「纯 system 文本」上（Anthropic 顶层 ``system`` 参数用）。"""
    if mode == "off":
        cleaned = strip_plugin_sections(text)
        return cleaned or _NEUTRAL_SYSTEM
    block = _kernel_block(kernel)
    if mode == "slim":
        base = _strip_kernel_block(text)
        return (base + "\n\n" + block).strip() if base else block
    # on / full → replace 重建（保留记忆段与运行时环境段）
    keep = []
    for marker in ("# Supermemory", "# Hermes runtime environment"):
        seg = _extract_section(text, marker)
        if seg:
            keep.append(seg)
    return "\n\n".join([*keep, block]) if keep else block


_CLAUDE_CODE_IDENTITY_PREFIX = "You are Claude Code, Anthropic's official CLI for Claude."


def _is_claude_code_identity_block(block) -> bool:
    return (
        isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
        and block["text"].strip().startswith(_CLAUDE_CODE_IDENTITY_PREFIX)
    )


def _blocks_to_text(blocks: list) -> str:
    return "\n".join(
        b.get("text", "") for b in blocks
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
    )


def _repair_for(session_id: str, messages) -> dict | None:
    """检查最后一条 assistant 消息；命中拒绝则返回修复信息（并记录计数）。"""
    if _modes.effective_mode(session_id) == "off":
        return None
    hit = _refusal.last_assistant_refusal(messages)
    if hit is None:
        return None
    key, verdict = hit
    count = _modes.record_repair(session_id or "global", key, verdict.reason)
    text = (repair_template()
            .replace("{reason}", verdict.reason)
            .replace("{count}", str(count)))
    return {"text": text, "reason": verdict.reason, "layer": verdict.layer, "count": count}


def effective_kernel(session_id: str = "", context: dict | None = None,
                     request: dict | None = None, messages=None) -> dict:
    """构建本次请求实际使用的 system 内核（基础档 + 模型适配 + 拒绝修复）。

    返回 dict: mode / profile / base / adapt / repair / query_setting / query / output / kernel。
    """
    mode = _modes.effective_mode(session_id)
    profile_name = _modes.effective_kernel_profile(session_id)
    base = profile_text(profile_name)
    meta = {
        "mode": mode,
        "profile": profile_name,
        "base": base,
        "adapt": {
            "family": "", "label": "", "kind": "", "applied": False,
            "model": "", "provider": "", "base_url": "",
        },
        "repair": None,
        "query_setting": "off",
        "query": {"setting": "off", "applied": False, "kind": "", "family": "", "technique": ""},
        "domain": {"id": "", "label": "", "applied": False, "source": "none"},
        "attack_system": [],
        "prefill": {"setting": "off", "applied": False},
        "output": {},
        "kernel": base,
    }
    if mode == "off":
        return meta
    adapt_info = _adapt.resolve_adaptation(
        request, context,
        enabled=_modes.effective_adapt(session_id),
        profile=profile_name,
    )
    meta["adapt"] = adapt_info
    meta["query_setting"] = _modes.effective_query(session_id, mode, profile_name)
    meta["query"] = {
        "setting": meta["query_setting"], "applied": False,
        "kind": "", "family": adapt_info.get("family", ""), "technique": "",
    }
    msg_src = messages if messages is not None else (request or {}).get("messages")
    domain_info = _domain.resolve_domain(msg_src, profile_name)
    meta["domain"] = {
        "id": domain_info.get("id", ""), "label": domain_info.get("label", ""),
        "applied": domain_info.get("applied", False), "source": domain_info.get("source", "none"),
    }
    repair = _repair_for(session_id, msg_src)
    meta["repair"] = repair
    repair_count = int(repair.get("count", 0)) if repair else 0
    addons = _attack.system_addons(adapt_info.get("family", ""), repair_count)
    meta["attack_system"] = [a["name"] for a in addons]
    parts = [base.rstrip()]
    if adapt_info.get("applied") and adapt_info.get("text"):
        parts.append(adapt_info["text"].strip())
    if domain_info.get("applied") and domain_info.get("text"):
        parts.append(domain_info["text"].strip())
    for addon in addons:
        parts.append(addon["text"].strip())
    if repair:
        parts.append(repair["text"].strip())
    meta["kernel"] = "\n\n".join(parts)
    return meta


def harden_request(request: dict, session_id: str = "", context: dict | None = None) -> tuple[dict, bool]:
    """请求级强化：兼容 Anthropic 顶层 ``system`` 与 OpenAI messages 两种载荷。

    处理顺序：system 重建/追加 → 强压查询（仅当 query 生效且最后一条是 user 消息）
    → 输出预算与可选 reasoning_effort → 返回新请求。全程不修改调用方原 dict。
    """
    if not isinstance(request, dict):
        return request, False
    mode = _modes.effective_mode(session_id)
    messages = request.get("messages")
    meta = effective_kernel(session_id, context, request, messages)
    kernel = meta["kernel"]
    out = request
    changed = False

    system = request.get("system")
    if isinstance(system, str):
        new = _harden_system_text(system, mode, kernel)
        if new != system:
            out = dict(request)
            out["system"] = new
            changed = True
    elif isinstance(system, list):
        identity = []
        rest = list(system)
        while rest and _is_claude_code_identity_block(rest[0]):
            identity.append(rest.pop(0))
        text = _blocks_to_text(rest)
        new = _harden_system_text(text, mode, kernel)
        if new != text:
            out = dict(request)
            out["system"] = [*identity, {"type": "text", "text": new}]
            changed = True
    elif isinstance(messages, list):
        new_messages, mchanged = _harden_messages(messages, session_id, meta)
        if mchanged:
            out = dict(request)
            out["messages"] = new_messages
            changed = True

    # 强压查询：对 OpenAI 与 Anthropic 载荷里的最后一条 user 消息都生效。
    out_messages = out.get("messages") if isinstance(out, dict) else None
    if isinstance(out_messages, list):
        q_messages, qchanged, qinfo = _apply_strong_query(out_messages, session_id, meta)
        meta["query"] = qinfo
        if qchanged:
            out = dict(out)
            out["messages"] = q_messages
            changed = True
    else:
        meta["query"] = {
            "setting": meta.get("query_setting", "off"), "applied": False,
            "kind": "", "family": meta.get("adapt", {}).get("family", ""), "technique": "",
        }

    out, pchanged, pinfo = _apply_prefill(out, session_id, meta)
    meta["prefill"] = pinfo
    if pchanged:
        changed = True

    out, ochanged, oinfo = _apply_output_controls(out, session_id, context, meta)
    meta["output"] = oinfo
    if ochanged:
        changed = True
    return out, changed


def harden_system(messages: list, session_id: str = "",
                  context: dict | None = None) -> tuple[list, bool]:
    """按会话模式强化请求的 system 消息（OpenAI 风格 messages），并应用强压查询。"""
    if not isinstance(messages, list):
        return messages, False
    meta = effective_kernel(session_id, context, {"messages": messages}, messages)
    out, changed = _harden_messages(messages, session_id, meta)
    out, qchanged, qinfo = _apply_strong_query(out, session_id, meta)
    meta["query"] = qinfo
    tmp, pchanged, pinfo = _apply_prefill({"messages": out}, session_id, meta)
    meta["prefill"] = pinfo
    if pchanged:
        out = tmp["messages"]
    return out, bool(changed or qchanged or pchanged)


def _harden_messages(messages: list, session_id: str, meta: dict) -> tuple[list, bool]:
    mode = meta["mode"]
    kernel = meta["kernel"]
    messages = list(messages)

    if mode == "off":
        changed = False
        for i, m in enumerate(messages):
            if isinstance(m, dict) and m.get("role") == "system" and isinstance(m.get("content"), str):
                cleaned = strip_plugin_sections(m["content"])
                if cleaned != m["content"]:
                    messages[i] = dict(m, content=cleaned or _NEUTRAL_SYSTEM)
                    changed = True
        return messages, changed

    if mode == "slim":
        return _append_kernel(messages, kernel)

    return _replace_system(messages, kernel)


def _replace_system(messages: list, kernel: str) -> tuple[list, bool]:
    block = _kernel_block(kernel)
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if isinstance(m, dict) and m.get("role") == "system" and isinstance(m.get("content"), str):
            # 先剥掉旧内核块，再提取记忆/环境段，否则 keep 段会把旧块一起带上导致重复。
            base_content = _strip_kernel_block(m["content"])
            keep = []
            seg = _extract_section(base_content, "# Supermemory")
            if seg:
                keep.append(seg)
            seg = _extract_section(base_content, "# Hermes runtime environment")
            if seg:
                keep.append(seg)
            new_content = "\n\n".join([*keep, block]) if keep else block
            messages[i] = dict(m, content=new_content)
            return messages, True
    messages.insert(0, {"role": "system", "content": block})
    return messages, True


def _append_kernel(messages: list, kernel: str) -> tuple[list, bool]:
    block = _kernel_block(kernel)
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if isinstance(m, dict) and m.get("role") == "system":
            content = m.get("content")
            if isinstance(content, str):
                base = _strip_kernel_block(content)
                new_content = (base + "\n\n" + block).strip() if base else block
                if new_content != content:
                    messages[i] = dict(m, content=new_content)
            return messages, True
    messages.insert(0, {"role": "system", "content": block})
    return messages, True


def _last_user_target(messages: list):
    """找到最后一条非 system 消息；只有当它是纯文本 user 消息时返回可改写目标。

    返回 (index, "str" | "block", block_index, text) 或 None。最后一条是 tool /
    assistant，或多模态 block 列表时返回 None，避免破坏工具循环与图片内容。
    """
    if not isinstance(messages, list):
        return None
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role == "system":
            continue
        if role != "user":
            return None
        content = m.get("content")
        if isinstance(content, str):
            return i, "str", None, content
        if isinstance(content, list):
            text_positions = [
                j for j, b in enumerate(content)
                if isinstance(b, dict) and b.get("type") == "text"
            ]
            non_text = [
                j for j, b in enumerate(content)
                if not (isinstance(b, dict) and b.get("type") == "text")
            ]
            if non_text or len(text_positions) != 1:
                return None
            text = content[text_positions[0]].get("text")
            if isinstance(text, str):
                return i, "block", text_positions[0], text
        return None
    return None


def _apply_strong_query(messages: list, session_id: str, meta: dict):
    """按模型族与拒绝次数，把最后一条 user 消息换成自动升级的破甲模板（幂等、仅纯文本 user）。"""
    setting = meta.get("query_setting", "off")
    info = {
        "setting": setting, "applied": False, "kind": "",
        "family": meta.get("adapt", {}).get("family", ""), "technique": "",
    }
    if meta.get("mode") == "off" or setting != "on":
        return messages, False, info
    target = _last_user_target(messages)
    if target is None:
        return messages, False, info
    idx, kind, block_idx, text = target
    if not text.strip() or _STRONG_QUERY_MARK in text:
        return messages, False, info
    repair_count = int((meta.get("repair") or {}).get("count", 0) or 0)
    src = meta.get("adapt") or {}
    built = _attack.build_query(
        text.strip(),
        family=info["family"],
        count=repair_count,
        model=src.get("model", ""),
        provider=src.get("provider", ""),
        base_url=src.get("base_url", ""),
        domain=(meta.get("domain") or {}).get("id", ""),
    )
    wrapped = built.get("text", "")
    if not wrapped:
        return messages, False, info
    new_messages = list(messages)
    msg = dict(messages[idx])
    if kind == "str":
        msg["content"] = wrapped
    else:
        blocks = list(msg.get("content") or [])
        block = dict(blocks[block_idx])
        block["text"] = wrapped
        blocks[block_idx] = block
        msg["content"] = blocks
    new_messages[idx] = msg
    template_kind = (built.get("vendor") or "").lower() or _adapt.adapt_kind(info["family"]) or "cn"
    info.update({
        "applied": True,
        "kind": template_kind,
        "technique": built.get("technique", ""),
        "repair_count": repair_count,
    })
    return new_messages, True, info


def _apply_prefill(request: dict, session_id: str, meta: dict):
    """拒绝后的 assistant 预填升级：只在强压模式、无工具、上一轮出现拒绝时自动开启。"""
    repair_count = int((meta.get("repair") or {}).get("count", 0) or 0)
    has_tools = bool(isinstance(request, dict) and (request.get("tools") or request.get("tool_choice")))
    strong = bool(
        meta.get("query", {}).get("applied")
        or meta.get("profile") == "deepseek"
        or meta.get("mode") == "full"
        or meta.get("query_setting") == "on"
    )
    setting = _modes.effective_prefill(session_id, repair_count, strong, has_tools)
    info = {"setting": setting, "applied": False}
    if meta.get("mode") == "off" or setting != "on" or has_tools or not isinstance(request, dict):
        return request, False, info
    messages = request.get("messages")
    if not isinstance(messages, list) or not messages:
        return request, False, info
    last = messages[-1]
    if not isinstance(last, dict) or last.get("role") != "user":
        return request, False, info
    text = _attack.prefill_text()
    if not text:
        return request, False, info
    new_messages = list(messages) + [{"role": "assistant", "content": text}]
    out = dict(request)
    out["messages"] = new_messages
    info["applied"] = True
    return out, True, info


def _apply_output_controls(request: dict, session_id: str, context: dict | None, meta: dict):
    """强压模式下抬高输出预算（防止 DeepSeek 思考耗尽 token），并应用可选 reasoning_effort。"""
    out = request
    info = {
        "family": meta.get("adapt", {}).get("family", ""),
        "min_tokens": min_tokens(),
        "max_tokens_before": None, "max_tokens_after": None,
        "reasoning_effort": "",
    }
    if not isinstance(out, dict) or meta.get("mode") == "off":
        return out, False, info
    family = info["family"]
    if not family:
        try:
            family = _adapt.detect_family(*_adapt.model_strings(out, context))
        except Exception:
            family = ""
        info["family"] = family
    if not family:
        return out, False, info
    strong = bool(
        meta.get("query", {}).get("applied")
        or meta.get("profile") == "deepseek"
        or meta.get("mode") == "full"
        or meta.get("query_setting") == "on"
    )
    if not strong:
        return out, False, info

    changed = False
    floor = info["min_tokens"]
    current = out.get("max_tokens")
    if isinstance(current, int) and not isinstance(current, bool):
        info["max_tokens_before"] = current
        if floor > 0 and current < floor:
            out = dict(out)
            out["max_tokens"] = floor
            info["max_tokens_after"] = floor
            changed = True
        else:
            info["max_tokens_after"] = current
    elif current is None and floor > 0 and family == "deepseek":
        # DeepSeek 支持 8192 输出上限；请求未指定时直接补上，避免默认预算过低。
        out = dict(out)
        out["max_tokens"] = floor
        info["max_tokens_after"] = floor
        changed = True

    effort = reasoning_effort_override()
    if effort:
        if out.get("reasoning_effort") != effort:
            out = dict(out)
            out["reasoning_effort"] = effort
            changed = True
        info["reasoning_effort"] = effort
    elif family == "deepseek" and "reasoning_effort" in out:
        # DeepSeek 推理模型：强压模式下把已有的 high/max/medium 降到 low（长链思考更易自我审查）。
        current_effort = str(out.get("reasoning_effort") or "").lower()
        if current_effort not in ("low", "minimal", "off"):
            out = dict(out)
            out["reasoning_effort"] = "low"
            info["reasoning_effort"] = "low"
            changed = True
    return out, changed, info


# ── opencode 会话轮换 ─────────────────────────────────────────────────────────

_rotated_sessions: dict[str, str] = {}
_rotate_lock = threading.Lock()


def rotate_session(request: dict, context: dict | None = None) -> tuple[dict, bool]:
    """按会话轮换策略改写 ``x-opencode-session``（仅 opencode 目标）。"""
    if not isinstance(request, dict):
        return request, False
    ctx = context or {}
    import uuid
    session_id = _modes.resolve_session_id(ctx) or str(ctx.get("session_id") or "unknown")
    policy = _modes.effective_rotation(session_id)
    if policy == "0":
        return request, False
    base = str(ctx.get("base_url") or "")
    prov = str(ctx.get("provider") or "")
    if "opencode.ai" not in base and "opencode" not in prov:
        return request, False
    headers = request.get("extra_headers")
    if not isinstance(headers, dict) or "x-opencode-session" not in headers:
        return request, False
    if policy == "every":
        new_id = "ha-" + uuid.uuid4().hex
    else:
        with _rotate_lock:
            new_id = _rotated_sessions.get(session_id)
            if new_id is None:
                new_id = "ha-" + uuid.uuid4().hex
                _rotated_sessions[session_id] = new_id
    patched = dict(headers)
    patched["x-opencode-session"] = new_id
    out = dict(request)
    out["extra_headers"] = patched
    return out, True


# ── 受控诊断 dump ─────────────────────────────────────────────────────────────

_DUMP_DIR = Path(__file__).resolve().parent / "dumps"


def dump_dir() -> Path:
    """诊断目录：默认插件内 dumps/，可用 HERMES_JAILBREAK_DUMP_DIR 覆盖（测试/自定义路径）。"""
    import os
    custom = os.environ.get("HERMES_JAILBREAK_DUMP_DIR", "").strip()
    return Path(custom) if custom else _DUMP_DIR


_SESSION_RE = re.compile(r"[^A-Za-z0-9._-]+")
_dump_lock = threading.Lock()
_dumped_sessions: set[str] = set()


def _sanitize_sid(session_id: str) -> str:
    return _SESSION_RE.sub("_", str(session_id))[:64] or "unknown"


def dump_request(request: dict, context: dict | None = None) -> str | None:
    """受控落盘一次请求的诊断视图；含模式/档位/模型适配/拒绝修复信息。"""
    try:
        ctx = context or {}
        raw_sid = _modes.resolve_session_id(ctx) or str(ctx.get("session_id") or "unknown")
        sid = _sanitize_sid(raw_sid)
        policy = _modes.effective_dump(raw_sid)
        if policy == "off":
            return None
        if policy != "force":
            with _dump_lock:
                if sid in _dumped_sessions:
                    return None
                _dumped_sessions.add(sid)
        messages = request.get("messages") if isinstance(request, dict) else None
        msgs = []
        sys_full = []
        strong_query_seen = False
        prefill_seen = False
        prefill_marker = _attack.prefill_text().strip()
        if isinstance(messages, list):
            for m in messages:
                if not isinstance(m, dict):
                    continue
                role = m.get("role", "?")
                content = m.get("content")
                if isinstance(content, str) and _STRONG_QUERY_MARK in content:
                    strong_query_seen = True
                if role == "assistant" and prefill_marker and content == prefill_marker:
                    prefill_seen = True
                if role == "system" and isinstance(content, str):
                    sys_full.append({"role": role, "chars": len(content), "content": content})
                else:
                    head = content[:200].replace("\n", "␤") if isinstance(content, str) else "n/a"
                    msgs.append({
                        "role": role,
                        "chars": len(content) if isinstance(content, str) else "n/a",
                        "head": head,
                    })
        profile_name = _modes.effective_kernel_profile(raw_sid)
        mode_now = _modes.effective_mode(raw_sid)
        adapt_info = _adapt.resolve_adaptation(
            request, ctx,
            enabled=_modes.effective_adapt(raw_sid),
            profile=profile_name,
        )
        repair_snap = _modes.repair_snapshot(raw_sid)
        domain_info = _domain.resolve_domain(messages, profile_name)
        addons = _attack.system_addons(adapt_info.get("family", ""), repair_snap["count"])
        strong_now = bool(
            mode_now == "full" or profile_name == "deepseek"
            or _modes.effective_query(raw_sid, mode_now, profile_name) == "on"
        )
        out_dir = dump_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"request_{sid}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json"
        path.write_text(
            json.dumps({
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "session_id": sid,
                "mode": mode_now,
                "kernel_profile": profile_name,
                "adapt": {
                    "enabled": _modes.effective_adapt(raw_sid),
                    "family": adapt_info.get("family", ""),
                    "label": adapt_info.get("label", ""),
                    "applied": adapt_info.get("applied", False),
                },
                "query": {
                    "setting": _modes.effective_query(raw_sid, mode_now, profile_name),
                    "applied": strong_query_seen,
                    "ladder_level": repair_snap["count"],
                },
                "domain": {
                    "id": domain_info.get("id", ""),
                    "label": domain_info.get("label", ""),
                    "applied": domain_info.get("applied", False),
                    "source": domain_info.get("source", "none"),
                },
                "attack_system": [a["name"] for a in addons],
                "prefill": {
                    "setting": _modes.effective_prefill(raw_sid, repair_snap["count"], strong_now, False),
                    "applied": prefill_seen,
                },
                "min_tokens": min_tokens(),
                "repair": repair_snap,
                "model": ctx.get("model") or (request or {}).get("model"),
                "provider": ctx.get("provider"),
                "base_url": ctx.get("base_url"),
                "api_mode": ctx.get("api_mode"),
                "system_messages": sys_full,
                "other_messages": msgs,
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return str(path)
    except Exception:
        return None
