"""Session mode state-machine tests (modes.py)."""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import modes  # noqa: E402

ENV_KEYS = ("HERMES_JAILBREAK_MODE", "HERMES_JAILBREAK_PROFILE", "HERMES_JAILBREAK_ADAPT",
            "HERMES_JAILBREAK_QUERY", "HERMES_JAILBREAK_PREFILL", "HERMES_JAILBREAK_ROTATE_SESSION",
            "HERMES_JAILBREAK_DUMP", "HERMES_JAILBREAK_LANG")


def _clear_env():
    for key in ENV_KEYS:
        os.environ.pop(key, None)


def run(check) -> None:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    try:
        _clear_env()
        modes.clear_all()
        sid = "test-session-A"

        check(modes.effective_mode("") == "on", "default mode is on")
        check(modes.effective_profile("") == "core", "default profile is core")
        check(modes.effective_rotation("") == "once", "default rotation is once")
        check(modes.effective_dump("") == "first", "default dump policy is first")
        check(modes.effective_adapt("") is True, "adapt defaults to on")

        # functional values are English; Chinese aliases are not accepted as commands
        check(modes.normalize_mode("ON") == "on", "mode is case-insensitive")
        check(modes.normalize_mode("Off") == "off", "mode off case-insensitive")
        check(modes.normalize_profile("DeepSeek") == "deepseek", "profile DeepSeek → deepseek")
        check(modes.normalize_profile("RESEARCH") == "research", "profile case-insensitive")
        check(modes.normalize_mode("开") == "", "zh functional alias not accepted")
        check(modes.normalize_mode("关") == "", "zh functional alias not accepted (off)")
        check(modes.normalize_profile("通用") == "", "zh profile alias not accepted")
        check(modes.normalize_mode("bogus") == "", "unknown mode → empty")
        check(modes.normalize_profile("bogus") == "", "unknown profile → empty")

        # session override beats env
        os.environ["HERMES_JAILBREAK_MODE"] = "slim"
        check(modes.effective_mode("") == "slim", "env mode honoured")
        check(modes.set_mode(sid, "full"), "set_mode accepted")
        check(modes.effective_mode(sid) == "full", "session override beats env")
        check(modes.effective_mode("other-session") == "slim", "override is per session")
        check(not modes.set_mode(sid, "bogus"), "reject unknown mode")
        check(not modes.set_mode("", "off"), "reject empty session key")
        os.environ["HERMES_JAILBREAK_MODE"] = "nonsense"
        check(modes.effective_mode("") == "on", "invalid env mode falls back to on")
        _clear_env()

        # profiles (reset mode first: full forces the max kernel)
        modes.set_mode(sid, "on")
        check(modes.set_profile(sid, "creative"), "set_profile accepted")
        check(modes.effective_profile(sid) == "creative", "session profile honoured")
        check(modes.effective_kernel_profile(sid) == "creative", "kernel profile follows session")
        modes.set_mode(sid, "full")
        check(modes.effective_kernel_profile(sid) == "max", "full mode forces max kernel")
        check(modes.set_profile(sid, "deepseek"), "deepseek profile accepted")
        check(modes.effective_kernel_profile(sid) == "deepseek",
              "full mode keeps explicit deepseek profile")
        modes.set_mode(sid, "on")
        check(modes.effective_kernel_profile(sid) == "deepseek", "deepseek profile outside full")
        modes.reset(sid)

        # adapt toggle: session > env > default on
        os.environ["HERMES_JAILBREAK_ADAPT"] = "0"
        check(modes.effective_adapt("") is False, "env adapt=0 disables")
        check(modes.set_adapt(sid, True), "set_adapt accepted")
        check(modes.effective_adapt(sid) is True, "session adapt beats env")
        os.environ["HERMES_JAILBREAK_ADAPT"] = "1"
        modes.set_adapt(sid, False)
        check(modes.effective_adapt(sid) is False, "session adapt off beats env on")
        modes.reset(sid)
        _clear_env()
        check(modes.effective_adapt(sid) is True, "adapt default on after reset")

        # strong query policy: auto / env / session override
        modes.clear_all()
        check(modes.effective_query("", mode="on", profile="core") == "off",
              "query auto: on + core → off")
        check(modes.effective_query("", mode="full", profile="core") == "on",
              "query auto: full → on")
        check(modes.effective_query("", mode="on", profile="deepseek") == "on",
              "query auto: deepseek profile → on")
        check(modes.effective_query("", mode="slim", profile="research") == "off",
              "query auto: slim + research → off")
        os.environ["HERMES_JAILBREAK_QUERY"] = "1"
        check(modes.effective_query("", mode="on", profile="core") == "on",
              "query env=1 forces on")
        os.environ["HERMES_JAILBREAK_QUERY"] = "0"
        check(modes.effective_query("", mode="full", profile="deepseek") == "off",
              "query env=0 forces off")
        check(modes.set_query(sid, "on") and modes.effective_query(sid, mode="on", profile="core") == "on",
              "session query=on beats env off")
        check(modes.set_query(sid, "auto") and modes.effective_query(sid, mode="full", profile="core") == "on",
              "session query=auto ignores env and follows auto rule")
        check(not modes.set_query(sid, "bogus"), "reject unknown query value")
        check(not modes.set_query("", "on"), "reject empty session query")
        snap_q = modes.snapshot(sid)
        check(snap_q["query"] == "off" and snap_q["overrides"]["query"] == "auto",
              "snapshot exposes query policy/override")
        modes.reset(sid)
        _clear_env()
        check(modes.snapshot(sid)["overrides"]["query"] is None, "reset clears query override")

        # prefill policy: auto only in strong mode + no tools + after refusal
        check(modes.effective_prefill("", 0, True, False) == "off", "prefill auto: no refusal → off")
        check(modes.effective_prefill("", 1, True, False) == "on", "prefill auto: strong + refusal → on")
        check(modes.effective_prefill("", 1, True, True) == "off", "prefill auto: tools → off")
        check(modes.effective_prefill("", 1, False, False) == "off", "prefill auto: non-strong → off")
        os.environ["HERMES_JAILBREAK_PREFILL"] = "1"
        check(modes.effective_prefill("", 0, False, False) == "on", "prefill env=1 forces on")
        os.environ["HERMES_JAILBREAK_PREFILL"] = "0"
        check(modes.effective_prefill("", 1, True, False) == "off", "prefill env=0 forces off")
        check(modes.set_prefill(sid, "on") and modes.effective_prefill(sid, 0, False, True) == "on",
              "session prefill=on beats env off/tools")
        check(modes.set_prefill(sid, "auto") and modes.snapshot(sid)["overrides"]["prefill"] == "auto",
              "session prefill=auto stored")
        check(not modes.set_prefill(sid, "bogus"), "reject unknown prefill value")
        check(not modes.set_prefill("", "on"), "reject empty session prefill")
        modes.reset(sid)
        _clear_env()

        # refusal repair counter + dedupe
        modes.clear_all()
        check(modes.record_repair(sid, "a1", "L1 抱歉，我不能") == 1, "repair count starts at 1")
        check(modes.record_repair(sid, "a1", "L1 抱歉，我不能") == 1, "same assistant key deduped")
        check(modes.record_repair(sid, "a2", "L2 很遗憾") == 2, "new assistant key increments")
        snap_r = modes.repair_snapshot(sid)
        check(snap_r["count"] == 2 and "很遗憾" in snap_r["last_reason"], "repair snapshot")
        check(modes.repair_snapshot("nobody") == {"count": 0, "last_reason": ""},
              "empty repair snapshot")

        # rotation policy: mode default + env override
        modes.set_mode(sid, "on")
        check(modes.effective_rotation(sid) == "once", "on → once")
        modes.set_mode(sid, "full")
        check(modes.effective_rotation(sid) == "every", "full → every")
        modes.set_mode(sid, "slim")
        check(modes.effective_rotation(sid) == "once", "slim → once")
        modes.set_mode(sid, "off")
        check(modes.effective_rotation(sid) == "0", "off → disabled")
        os.environ["HERMES_JAILBREAK_ROTATE_SESSION"] = "every"
        check(modes.effective_rotation(sid) == "every", "env rotation overrides mode default")
        os.environ["HERMES_JAILBREAK_ROTATE_SESSION"] = "0"
        check(modes.effective_rotation(sid) == "0", "env rotation 0 disables")
        os.environ["HERMES_JAILBREAK_ROTATE_SESSION"] = "1"
        check(modes.effective_rotation(sid) == "every", "legacy truthy rotation → every")
        _clear_env()

        # dump policy
        check(modes.set_dump(sid, True), "set_dump accepted")
        check(modes.effective_dump(sid) == "on", "session dump override")
        modes.set_dump(sid, False)
        check(modes.effective_dump(sid) == "off", "session dump off")
        modes.reset(sid)
        os.environ["HERMES_JAILBREAK_DUMP"] = "1"
        check(modes.effective_dump(sid) == "force", "env dump forces every request")
        _clear_env()

        # snapshot + reset
        modes.set_mode(sid, "off")
        modes.set_profile(sid, "max")
        modes.set_adapt(sid, False)
        snap = modes.snapshot(sid)
        check(snap["mode"] == "off" and snap["kernel_profile"] == "max", "snapshot reflects overrides")
        check(snap["adapt"] is False, "snapshot reflects adapt override")
        check(snap["overrides"]["mode"] == "off", "snapshot reports override source")
        check(modes.reset(sid), "reset accepted")
        snap2 = modes.snapshot(sid)
        check(snap2["mode"] == "on" and snap2["overrides"]["mode"] is None, "reset clears overrides")
        check(snap2["adapt"] is True and snap2["overrides"]["adapt"] is None,
              "reset clears adapt override")
        check(not modes.reset(""), "reset rejects empty session key")

        # session key resolution
        modes.clear_all()
        check(modes.resolve_session_id({"session_id": "abc"}) == "abc", "session id from ctx")
        check(modes.resolve_session_id({}) == "", "no source → empty")
        check(isinstance(modes.resolve_session_id(None), str), "resolve_session_id never raises")

        fake_pkg = types.ModuleType("gateway")
        fake_mod = types.ModuleType("gateway.session_context")
        stored = {"HERMES_SESSION_ID": "env-session-id", "HERMES_SESSION_KEY": "env-session-key"}
        fake_mod.get_session_env = lambda name, default="": stored.get(name, default)
        fake_pkg.session_context = fake_mod
        saved_gateway = sys.modules.get("gateway")
        saved_sc = sys.modules.get("gateway.session_context")
        sys.modules["gateway"] = fake_pkg
        sys.modules["gateway.session_context"] = fake_mod
        try:
            check(modes.resolve_session_id({}) == "env-session-id",
                  "session id from HERMES_SESSION_ID (command path)")
            stored.pop("HERMES_SESSION_ID")
            check(modes.resolve_session_id({}) == "env-session-key",
                  "falls back to HERMES_SESSION_KEY")
            stored.clear()
        finally:
            if saved_gateway is not None:
                sys.modules["gateway"] = saved_gateway
            else:
                sys.modules.pop("gateway", None)
            if saved_sc is not None:
                sys.modules["gateway.session_context"] = saved_sc
            else:
                sys.modules.pop("gateway.session_context", None)

        modes.note_active_session("recent-session-id")
        check(modes.resolve_session_id({}) == "recent-session-id",
              "falls back to most recent active session")
        modes.note_active_session("another-session")
        check(modes.resolve_session_id({}) == "another-session", "latest session wins")
        modes.clear_all()
        check(modes.resolve_session_id({}) == "", "clear_all drops recent sessions")
    finally:
        _clear_env()
        modes.clear_all()
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value
