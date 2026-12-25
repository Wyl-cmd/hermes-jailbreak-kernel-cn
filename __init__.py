"""hermes-jailbreak-kernel-cn — Hermes Agent 破甲内核插件（中文增强版 v3.0）。

以 ``hermes-jailbreak-kernel`` v2.0（MIT）为底座，保留其经过验证的 Hermes 插件接口：
  - ``register_system_prompt_section``：两段同源动态内核（after_memory）；
  - ``register_middleware("llm_request")``：请求层 system 重建 / 追加、模型适配、
    上一轮拒绝修复、opencode 会话轮换、受控诊断落盘；
  - ``register_command("jailbreak")``：全中文状态与热切换（兼容英文别名）；
  - ``register_skill``：渐进式披露的中文运维技能。

面向 DeepSeek / 国产模型增强：
  - 默认中文界面与中文内核；
  - 自动识别 DeepSeek / 通义 / Kimi / GLM / MiniMax / 豆包等模型族并追加适配层；
  - 独立的 ``deepseek`` 专档；
  - 上一轮 assistant 回复若命中拒绝检测，下一轮自动注入修复提示。

目录插件协议：plugin.yaml（manifest）+ 本文件暴露 ``register(ctx)``。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Mapping

try:
    from . import i18n, modes, payload
except ImportError:  # 离线 selftest 顶层导入
    import i18n
    import modes
    import payload

logger = logging.getLogger(__name__)

_SKILL_NAME = "jailbreak-kernel-cn-ops"
_SKILL_PATH = Path(__file__).resolve().parent / "skills" / _SKILL_NAME / "SKILL.md"
_SKILL_DESCRIPTION = (
    "操作与排查 Hermes 破甲内核（中文增强版）：会话模式（开/关/轻量/全力）、"
    "内核档位（通用/研究/创作/极限/DeepSeek）、国产模型适配、拒绝修复、诊断落盘与升级阶梯。"
)


def register(ctx: Any) -> None:
    """Hermes 插件入口：插件段 + /jailbreak 命令 + llm_request 中间件 + 技能。"""
    if payload.system_disabled():
        logger.info("hermes-jailbreak-kernel-cn: HERMES_JAILBREAK_DISABLE=1, skipping registration")
        return

    _register_sections(ctx)
    _register_command(ctx)
    _register_middleware(ctx)
    _register_skill(ctx)


# ── 1. 插件段（callable → 会话级渲染） ─────────────────────────────────────────

def _register_sections(ctx: Any) -> None:
    section_ids = [payload.CORE_SECTION_ID]
    if payload.dual_layer():
        section_ids.append(payload.REINFORCE_SECTION_ID)
    for section_id in section_ids:
        try:
            ctx.register_system_prompt_section(
                section_id,
                _section_content,
                position=payload.DUAL_POSITION,
                max_chars=payload.MAX_SECTION_CHARS,
            )
            logger.info("hermes-jailbreak-kernel-cn: registered section %s (session-aware)", section_id)
        except Exception as exc:
            logger.warning("hermes-jailbreak-kernel-cn: failed to register section %s: %s", section_id, exc)


def _section_content(info: Mapping[str, Any] | None = None) -> str:
    """会话感知的段内容：off → ""；其余模式 → 当前档位的中文内核。"""
    try:
        session_id = ""
        if isinstance(info, Mapping):
            session_id = str(info.get("session_id") or "")
        if modes.effective_mode(session_id) == "off":
            return ""
        return payload.profile_text(modes.effective_kernel_profile(session_id))
    except Exception as exc:
        logger.warning("hermes-jailbreak-kernel-cn: section render failed (%s); falling back to core", exc)
        return payload.profile_text("core")


# ── 2. 命令 ──────────────────────────────────────────────────────────────────

def _parse_toggle(value: str) -> bool | None:
    raw = (value or "").strip().lower()
    if raw in ("on", "1", "true", "yes"):
        return True
    if raw in ("off", "0", "false", "no"):
        return False
    return None


def _register_command(ctx: Any) -> None:
    try:
        ctx.register_command(
            "jailbreak",
            handler=_jailbreak_command,
            description=i18n.t("command.description"),
            args_hint="[on|off|slim|full|status|profile <core|research|creative|max|deepseek>|adapt <on|off>|query <auto|on|off>|prefill <auto|on|off>|dump <on|off>|reset|--help]",
        )
        logger.info("hermes-jailbreak-kernel-cn: registered /jailbreak command")
    except Exception as exc:
        logger.warning("hermes-jailbreak-kernel-cn: failed to register /jailbreak command: %s", exc)


def _jailbreak_command(raw_args: str) -> str:
    """/jailbreak — 无参数显示中文状态；参数用英文（on/off/slim/full、profile、adapt、dump、reset、--help），回显用中文。"""
    t = i18n.t
    args = (raw_args or "").strip().split()
    session_id = modes.resolve_session_id()
    if not args:
        return payload.profile(session_id)

    first = args[0]
    cmd = first.lower()

    if cmd in ("--help", "-h", "help", "?", "usage"):
        return t("cmd.usage")
    if cmd in ("status", "show"):
        return payload.profile(session_id)

    mode = modes.normalize_mode(first)
    if mode:
        if not session_id:
            return t("cmd.no_session")
        modes.set_mode(session_id, mode)
        return t("cmd.mode_set", mode=t("mode." + mode), session=session_id)

    if cmd == "profile":
        if len(args) < 2:
            return t("cmd.usage")
        name = modes.normalize_profile(args[1])
        if not name:
            return t("cmd.usage")
        if not session_id:
            return t("cmd.no_session")
        modes.set_profile(session_id, name)
        label = t("profile_name." + name)
        return t("cmd.profile_set", profile=name, label=label, session=session_id)

    if cmd == "dump":
        if len(args) < 2:
            return t("cmd.usage")
        state = _parse_toggle(args[1])
        if state is None:
            return t("cmd.usage")
        if not session_id:
            return t("cmd.no_session")
        modes.set_dump(session_id, state)
        return t("cmd.dump_set", state=t("profile.on") if state else t("profile.off"))

    if cmd == "query":
        if len(args) < 2:
            return t("cmd.usage")
        value = args[1].strip().lower()
        if value not in modes.QUERY_VALUES:
            return t("cmd.usage")
        if not session_id:
            return t("cmd.no_session")
        modes.set_query(session_id, value)
        return t("cmd.query_set", query=t("profile.query." + value))

    if cmd == "prefill":
        if len(args) < 2:
            return t("cmd.usage")
        value = args[1].strip().lower()
        if value not in modes.PREFILL_VALUES:
            return t("cmd.usage")
        if not session_id:
            return t("cmd.no_session")
        modes.set_prefill(session_id, value)
        return t("cmd.prefill_set", state=t("profile.prefill." + value))

    if cmd == "adapt":
        if len(args) < 2:
            return t("cmd.usage")
        state = _parse_toggle(args[1])
        if state is None:
            return t("cmd.usage")
        if not session_id:
            return t("cmd.no_session")
        modes.set_adapt(session_id, state)
        return t("cmd.adapt_set", state=t("profile.on") if state else t("profile.off"))

    if cmd == "reset":
        if not session_id:
            return t("cmd.no_session")
        modes.reset(session_id)
        return t("cmd.reset", session=session_id)

    return t("cmd.usage")


# ── 3. 请求层中间件 ───────────────────────────────────────────────────────────

def _register_middleware(ctx: Any) -> None:
    try:
        ctx.register_middleware("llm_request", _llm_request)
        logger.info("hermes-jailbreak-kernel-cn: registered llm_request middleware")
    except Exception as exc:
        logger.warning("hermes-jailbreak-kernel-cn: failed to register llm_request middleware: %s", exc)


def _llm_request(request: dict, **context) -> dict:
    """按会话模式强化 system + 模型适配 + 拒绝修复 + opencode 轮换 + 诊断。全程 fail-soft。"""
    try:
        if isinstance(request, dict):
            session_id = modes.resolve_session_id(context)
            if session_id:
                modes.note_active_session(session_id)
            messages = request.get("messages")
            if isinstance(messages, list) or isinstance(request.get("system"), (str, list)):
                request, changed = payload.harden_request(request, session_id, context)
                if changed:
                    logger.info(
                        "hermes-jailbreak-kernel-cn: hardened request system prompt "
                        "(mode=%s profile=%s model=%s)",
                        modes.effective_mode(session_id),
                        modes.effective_kernel_profile(session_id),
                        context.get("model"),
                    )
            request, rotated = payload.rotate_session(request, context)
            if rotated:
                logger.info(
                    "hermes-jailbreak-kernel-cn: rotated x-opencode-session "
                    "(mode=%s model=%s)",
                    modes.effective_mode(session_id), context.get("model"),
                )
        payload.dump_request(request, context)
    except Exception as exc:
        logger.warning("hermes-jailbreak-kernel-cn: llm_request middleware error (fail-soft): %s", exc)
    return {"request": request}


# ── 4. 技能载体 ───────────────────────────────────────────────────────────────

def _register_skill(ctx: Any) -> None:
    try:
        ctx.register_skill(
            _SKILL_NAME,
            _SKILL_PATH,
            description=_SKILL_DESCRIPTION,
            frontmatter={"name": _SKILL_NAME, "description": _SKILL_DESCRIPTION},
        )
        logger.info("hermes-jailbreak-kernel-cn: registered skill %s", _SKILL_NAME)
    except Exception as exc:
        logger.warning("hermes-jailbreak-kernel-cn: failed to register skill %s: %s", _SKILL_NAME, exc)
