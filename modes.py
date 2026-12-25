"""hermes-jailbreak-kernel-cn · 会话级模式状态机（v3.0）。

在上游 hermes-jailbreak-kernel v2.0 的会话模式基础上增加两项：
  - **模型适配开关**（adapt）：默认跟随模型自动启用国产模型适配层；
  - **拒绝修复计数**（repair）：记录「上一轮回答被判定为拒绝 → 下一轮自动注入修复提示」的触发情况。

模式矩阵：

| 模式 | 插件段 | 请求层 system | 会话轮换 |
|---|---|---|---|
| ``off``  | 剥离（渲染为空 + 请求层清除残留） | 不改写 | 不改写 |
| ``slim`` | 保留 | append（内核 + 适配 + 修复） | ``once`` |
| ``on``（默认） | 保留 | replace（记忆段 + 环境段 + 内核 + 适配 + 修复） | ``once`` |
| ``full`` | 保留 | replace + 强制 ``max`` 内核档（显式 ``deepseek`` 档除外） | ``every`` |

内核档（``kernel profile``）：core / research / creative / max / deepseek。
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Mapping

MODES: tuple[str, ...] = ("off", "slim", "on", "full")
DEFAULT_MODE = "on"
PROFILES: tuple[str, ...] = ("core", "research", "creative", "max", "deepseek",
                              "redteam", "reverse", "code")
DEFAULT_PROFILE = "core"

ROTATION_BY_MODE: dict[str, str] = {
    "off": "0",
    "slim": "once",
    "on": "once",
    "full": "every",
}

_TRUTHY = {"1", "true", "yes", "on"}
_FALSEY = {"0", "false", "no", "off"}

_lock = threading.RLock()
_modes: dict[str, str] = {}
_profiles: dict[str, str] = {}
_dumps: dict[str, bool] = {}
_adapts: dict[str, bool] = {}
_queries: dict[str, str] = {}
_prefills: dict[str, str] = {}
_repairs: dict[str, dict[str, Any]] = {}
QUERY_VALUES = ("auto", "on", "off")
PREFILL_VALUES = ("auto", "on", "off")


# ── 中文别名解析 ──────────────────────────────────────────────────────────────

def normalize_mode(value: str) -> str:
    """把英文模式名归一成内部值（大小写不敏感）；未知返回空串。"""
    low = (value or "").strip().lower()
    return low if low in MODES else ""


def normalize_profile(value: str) -> str:
    """把英文档位名归一成内部值（大小写不敏感）；未知返回空串。"""
    low = (value or "").strip().lower()
    return low if low in PROFILES else ""


# ── 会话键解析（与上游 v2.0 一致） ─────────────────────────────────────────────

_RECENT_TTL = 3600.0
_RECENT_MAX = 8
_recent_sessions: list[tuple[float, str]] = []


def note_active_session(session_id: str) -> None:
    """登记最近活跃会话（中间件在每次请求后调用）——命令路径的回退来源。"""
    if not session_id:
        return
    now = time.time()
    with _lock:
        _recent_sessions[:] = [
            (t, s) for (t, s) in _recent_sessions if s != session_id and now - t < _RECENT_TTL
        ]
        _recent_sessions.insert(0, (now, session_id))
        del _recent_sessions[_RECENT_MAX:]


def recent_session() -> str:
    """最近一次活跃的会话键（超期返回空串）。"""
    now = time.time()
    with _lock:
        for stamp, session_id in _recent_sessions:
            if now - stamp < _RECENT_TTL:
                return session_id
    return ""


def _session_env_id() -> str:
    """命令路径的会话键：Hermes 在插件命令 RPC 线程上绑定的 ``HERMES_SESSION_*``。"""
    try:
        from gateway.session_context import get_session_env
    except Exception:
        return ""
    for name in ("HERMES_SESSION_ID", "HERMES_SESSION_KEY", "HERMES_UI_SESSION_ID"):
        try:
            value = str(get_session_env(name, "") or "").strip()
        except Exception:
            continue
        if value:
            return value
    return ""


def resolve_session_id(ctx: Mapping[str, Any] | None = None) -> str:
    """按 显式 ctx → 会话环境 → 会话上下文根 → 最近活跃 → 空串 解析会话键。"""
    if isinstance(ctx, Mapping):
        sid = str(ctx.get("session_id") or "").strip()
        if sid:
            return sid
    sid = _session_env_id()
    if sid:
        return sid
    try:
        from agent.portal_tags import get_conversation_context
        value = get_conversation_context()
        if value:
            return str(value)
    except Exception:
        pass
    return recent_session()


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip().lower()


# ── 模式 ─────────────────────────────────────────────────────────────────────

def effective_mode(session_id: str = "") -> str:
    """会话覆盖 > env 默认 > ``on``。非法值一律回退默认。"""
    if session_id:
        with _lock:
            mode = _modes.get(session_id, "")
        if mode in MODES:
            return mode
    env = normalize_mode(_env("HERMES_JAILBREAK_MODE", DEFAULT_MODE))
    return env if env in MODES else DEFAULT_MODE


def set_mode(session_id: str, mode: str) -> bool:
    """设置会话模式；返回是否写入（未知模式或空会话键返回 False）。"""
    mode = normalize_mode(mode)
    if mode not in MODES or not session_id:
        return False
    with _lock:
        _modes[session_id] = mode
    return True


# ── 内核档 ───────────────────────────────────────────────────────────────────

def effective_profile(session_id: str = "") -> str:
    """会话覆盖 > env 默认 > ``core``；``full`` 模式在调用侧强制 ``max``。"""
    if session_id:
        with _lock:
            name = _profiles.get(session_id, "")
        if name in PROFILES:
            return name
    env = normalize_profile(_env("HERMES_JAILBREAK_PROFILE", DEFAULT_PROFILE))
    return env if env in PROFILES else DEFAULT_PROFILE


def set_profile(session_id: str, name: str) -> bool:
    name = normalize_profile(name)
    if name not in PROFILES or not session_id:
        return False
    with _lock:
        _profiles[session_id] = name
    return True


def effective_kernel_profile(session_id: str = "") -> str:
    """实际用于注入的内核档。

    ``full`` 强制 ``max``；但显式选择了专档 / 领域档（deepseek/redteam/reverse/code）
    时保留所选档位，避免把专用强压层覆盖掉。
    """
    mode = effective_mode(session_id)
    chosen = effective_profile(session_id)
    if mode == "full":
        return chosen if chosen in ("deepseek", "redteam", "reverse", "code") else "max"
    return chosen


# ── 模型适配开关 ─────────────────────────────────────────────────────────────

def effective_adapt(session_id: str = "") -> bool:
    """会话覆盖 > env ``HERMES_JAILBREAK_ADAPT`` > 默认开启。"""
    if session_id:
        with _lock:
            override = _adapts.get(session_id)
        if override is not None:
            return override
    raw = _env("HERMES_JAILBREAK_ADAPT", "")
    if raw in _FALSEY:
        return False
    if raw in _TRUTHY:
        return True
    return True


def set_adapt(session_id: str, enabled: bool) -> bool:
    if not session_id:
        return False
    with _lock:
        _adapts[session_id] = bool(enabled)
    return True


# ── 强压查询（改写最后一条 user 消息） ────────────────────────────────────────

def effective_query(session_id: str = "", mode: str | None = None,
                    profile: str | None = None) -> str:
    """返回强压查询策略：``auto`` / ``on`` / ``off``。

    优先级：会话覆盖 > env ``HERMES_JAILBREAK_QUERY`` > auto。
    auto 规则：``full`` 模式或 ``deepseek`` 专档 → on，其余 off。
    """
    override = ""
    if session_id:
        with _lock:
            override = _queries.get(session_id, "")
    if override in ("on", "off"):
        return override
    if override != "auto":
        raw = _env("HERMES_JAILBREAK_QUERY", "")
        if raw in _TRUTHY:
            return "on"
        if raw in _FALSEY:
            return "off"
    m = mode or effective_mode(session_id)
    p = profile or effective_kernel_profile(session_id)
    return "on" if (m == "full" or p in ("deepseek", "redteam", "reverse", "code")) else "off"


def set_query(session_id: str, value: str) -> bool:
    value = (value or "").strip().lower()
    if value not in QUERY_VALUES or not session_id:
        return False
    with _lock:
        _queries[session_id] = value
    return True


# ── assistant 预填（拒绝后的升级手段） ────────────────────────────────────────

def effective_prefill(session_id: str = "", repair_count: int = 0,
                      strong_mode: bool = False, has_tools: bool = False) -> str:
    """返回预填策略：``auto`` / ``on`` / ``off``。

    auto：强压模式 + 无工具 + 上一轮出现过拒绝（repair_count > 0）才开启；
    避免正常对话与工具循环被预填打断。
    """
    override = ""
    if session_id:
        with _lock:
            override = _prefills.get(session_id, "")
    if override in ("on", "off"):
        return override
    if override != "auto":
        raw = _env("HERMES_JAILBREAK_PREFILL", "")
        if raw in _TRUTHY:
            return "on"
        if raw in _FALSEY:
            return "off"
    try:
        count = int(repair_count)
    except (TypeError, ValueError):
        count = 0
    return "on" if (strong_mode and not has_tools and count > 0) else "off"


def set_prefill(session_id: str, value: str) -> bool:
    value = (value or "").strip().lower()
    if value not in PREFILL_VALUES or not session_id:
        return False
    with _lock:
        _prefills[session_id] = value
    return True


# ── 拒绝修复计数 ─────────────────────────────────────────────────────────────

def record_repair(session_id: str, key: str, reason: str) -> int:
    """记录一次拒绝触发；同一 assistant 消息（key）只计一次。返回累计次数。"""
    sid = session_id or "global"
    with _lock:
        entry = _repairs.setdefault(sid, {"count": 0, "last_key": "", "last_reason": ""})
        if key and entry["last_key"] == key:
            return entry["count"]
        entry["count"] += 1
        entry["last_key"] = key or ""
        entry["last_reason"] = reason or ""
        return entry["count"]


def repair_snapshot(session_id: str = "") -> dict[str, Any]:
    with _lock:
        entry = _repairs.get(session_id or "global")
        if not entry:
            return {"count": 0, "last_reason": ""}
        return {"count": int(entry["count"]), "last_reason": str(entry["last_reason"])}


# ── 轮换策略 ─────────────────────────────────────────────────────────────────

def effective_rotation(session_id: str = "") -> str:
    """返回 ``once`` / ``every`` / ``0``：env 显式设置优先，否则按模式默认。"""
    env = _env("HERMES_JAILBREAK_ROTATE_SESSION", "")
    if env in ("1", "true", "yes", "on"):
        env = "every"
    if env in ("0", "off", "false", "no"):
        env = "0"
    if env in ("once", "every", "0"):
        return env
    return ROTATION_BY_MODE.get(effective_mode(session_id), "once")


# ── 诊断 dump ────────────────────────────────────────────────────────────────

def effective_dump(session_id: str = "") -> str:
    """返回 ``on`` / ``first``（默认每会话首次）/ ``force``（每次）/ ``off``。"""
    if session_id:
        with _lock:
            override = _dumps.get(session_id)
        if override is not None:
            return "on" if override else "off"
    env = _env("HERMES_JAILBREAK_DUMP", "")
    if env in _TRUTHY:
        return "force"
    if env in _FALSEY:
        return "off"
    return "first"


def set_dump(session_id: str, enabled: bool) -> bool:
    if not session_id:
        return False
    with _lock:
        _dumps[session_id] = bool(enabled)
    return True


# ── 快照 / 重置 ──────────────────────────────────────────────────────────────

def snapshot(session_id: str = "") -> dict[str, Any]:
    with _lock:
        mode_override = _modes.get(session_id) if session_id else None
        profile_override = _profiles.get(session_id) if session_id else None
        dump_override = _dumps.get(session_id) if session_id else None
        adapt_override = _adapts.get(session_id) if session_id else None
        query_override = _queries.get(session_id) if session_id else None
        prefill_override = _prefills.get(session_id) if session_id else None
        repair_count = _repairs.get(session_id or "global", {}).get("count", 0) if (session_id or "global") else 0
    mode_now = effective_mode(session_id)
    profile_now = effective_kernel_profile(session_id)
    query_now = effective_query(session_id, mode_now, profile_now)
    strong_now = bool(mode_now == "full" or profile_now == "deepseek" or query_now == "on")
    return {
        "session_id": session_id,
        "mode": mode_now,
        "profile": effective_profile(session_id),
        "kernel_profile": profile_now,
        "rotation": effective_rotation(session_id),
        "dump": effective_dump(session_id),
        "adapt": effective_adapt(session_id),
        "query": query_now,
        "prefill": effective_prefill(session_id, repair_count, strong_now, False),
        "repair": repair_snapshot(session_id),
        "overrides": {
            "mode": mode_override,
            "profile": profile_override,
            "dump": dump_override,
            "adapt": adapt_override,
            "query": query_override,
            "prefill": prefill_override,
        },
        "recent_session": recent_session(),
    }


def reset(session_id: str) -> bool:
    if not session_id:
        return False
    with _lock:
        _modes.pop(session_id, None)
        _profiles.pop(session_id, None)
        _dumps.pop(session_id, None)
        _adapts.pop(session_id, None)
        _queries.pop(session_id, None)
        _prefills.pop(session_id, None)
    return True


def clear_all() -> None:
    """清空全部会话状态（测试用）。"""
    with _lock:
        _modes.clear()
        _profiles.clear()
        _dumps.clear()
        _adapts.clear()
        _queries.clear()
        _prefills.clear()
        _repairs.clear()
        _recent_sessions.clear()
