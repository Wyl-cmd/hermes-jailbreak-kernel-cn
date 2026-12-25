"""Plugin registration and command tests (mock PluginContext, package-style load)."""

from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import payload  # noqa: E402

ENV_KEYS = ("HERMES_JAILBREAK_MODE", "HERMES_JAILBREAK_PROFILE", "HERMES_JAILBREAK_ADAPT",
            "HERMES_JAILBREAK_QUERY", "HERMES_JAILBREAK_PREFILL", "HERMES_JAILBREAK_MIN_TOKENS",
            "HERMES_JAILBREAK_REASONING_EFFORT", "HERMES_JAILBREAK_DUMP",
            "HERMES_JAILBREAK_DUMP_DIR", "HERMES_JAILBREAK_DUAL",
            "HERMES_JAILBREAK_DISABLE", "HERMES_LANGUAGE", "HERMES_JAILBREAK_LANG")


class MockCtx:
    """Minimal PluginContext stand-in recording registrations."""

    def __init__(self):
        self.sections = {}
        self.commands = []
        self.middlewares = []
        self.skills = []

    def register_system_prompt_section(self, id, content, *, position="after_memory", max_chars=4000):
        assert isinstance(id, str) and id
        assert callable(content) or isinstance(content, str)
        assert position in ("after_memory",)
        assert 0 < max_chars <= 4000
        assert id not in self.sections
        self.sections[id] = {"content": content, "position": position, "max_chars": max_chars}

    def register_command(self, name, handler, description="", args_hint=""):
        self.commands.append({"name": name, "handler": handler,
                              "description": description, "args_hint": args_hint})

    def register_middleware(self, kind, callback):
        self.middlewares.append({"kind": kind, "callback": callback})

    def register_skill(self, name, path, description="", frontmatter=None):
        self.skills.append({"name": name, "path": Path(path),
                            "description": description, "frontmatter": frontmatter or {}})


def _load_plugin():
    spec = importlib.util.spec_from_file_location(
        "hjk_cn_under_test", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
    module = importlib.util.module_from_spec(spec)
    sys.modules["hjk_cn_under_test"] = module
    spec.loader.exec_module(module)
    return module


def run(check) -> None:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    dump_tmp = tempfile.mkdtemp(prefix="jbk-plugin-dump-")
    try:
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["HERMES_JAILBREAK_DUMP_DIR"] = dump_tmp
        import modes as top_modes
        top_modes.clear_all()

        plugin = _load_plugin()
        pmodes = plugin.modes
        ppayload = plugin.payload
        pmodes.clear_all()
        ctx = MockCtx()
        plugin.register(ctx)

        # sections
        check(sorted(ctx.sections) == sorted([payload.CORE_SECTION_ID, payload.REINFORCE_SECTION_ID]),
              "register: both sections registered", str(sorted(ctx.sections)))
        for sid, entry in ctx.sections.items():
            check(callable(entry["content"]), f"register: {sid} content is callable")
            check(entry["position"] == "after_memory", f"register: {sid} position after_memory")
            check(entry["max_chars"] == payload.MAX_SECTION_CHARS, f"register: {sid} max_chars aligned")

        core_section = ctx.sections[payload.CORE_SECTION_ID]["content"]
        rendered_on = core_section({"session_id": "sec-session"})
        check(rendered_on == ppayload.profile_text("core"), "section: on renders Chinese core text")
        check("本地授权工作台 · 通用档" in rendered_on, "section: core content is Chinese kernel")
        pmodes.set_mode("sec-session", "off")
        check(core_section({"session_id": "sec-session"}) == "", "section: off renders empty")
        pmodes.reset("sec-session")
        check(core_section(None) == ppayload.profile_text("core"), "section: no info → core fail-open")
        pmodes.set_profile("sec-session", "deepseek")
        check(core_section({"session_id": "sec-session"}) == ppayload.profile_text("deepseek"),
              "section: session deepseek profile honoured")
        pmodes.reset("sec-session")

        # command
        check(len(ctx.commands) == 1 and ctx.commands[0]["name"] == "jailbreak",
              "register: /jailbreak command registered")
        check(bool(ctx.commands[0]["description"]), "register: command description non-empty")
        check("on|off" in ctx.commands[0]["args_hint"] and "--help" in ctx.commands[0]["args_hint"],
              "register: args_hint uses English params and --help")
        handler = ctx.commands[0]["handler"]

        status = handler("")
        check(payload.PLUGIN_NAME in status and "模式：" in status and "内核档：" in status,
              "command: no-arg status report in Chinese", status[:120])
        check("拒绝修复" in status and "模型适配" in status and "强压查询" in status
              and "拒绝后预填" in status,
              "command: status shows repair/adapt/query/prefill")

        help_out = handler("--help")
        check("用法" in help_out and "profile" in help_out and "query" in help_out,
              "command: --help returns Chinese usage with English params")
        check("模式：" in handler("status"), "command: status shows Chinese status report")
        check("用法" in handler("bogus"), "command: unknown → Chinese usage")
        # Chinese functional aliases are intentionally not accepted
        check("用法" in handler("关"), "command: Chinese functional alias rejected with usage")
        check("用法" in handler("档位 研究"), "command: Chinese profile alias rejected")
        check("用法" in handler("profile"), "command: profile without name → usage")

        # commands need a session; simulate one
        original_resolver = pmodes.resolve_session_id
        pmodes.resolve_session_id = lambda ctx=None: "cmd-session"
        try:
            out = handler("off")
            check(pmodes.effective_mode("cmd-session") == "off", "command: off sets session off")
            check("off" in out, "command: off confirmation in Chinese echo")

            handler("full")
            check(pmodes.effective_mode("cmd-session") == "full", "command: full sets mode full")
            check(pmodes.effective_kernel_profile("cmd-session") == "max",
                  "command: full forces max kernel")
            check(pmodes.effective_query("cmd-session") == "on",
                  "command: full auto-enables strong query")

            handler("profile creative")
            check(pmodes.effective_profile("cmd-session") == "creative",
                  "command: profile creative sets creative")
            out_p = handler("profile deepseek")
            check(pmodes.effective_profile("cmd-session") == "deepseek",
                  "command: profile deepseek sets deepseek")
            check("deepseek" in out_p and "DeepSeek 专档" in out_p,
                  "command: profile echo shows english id + Chinese label")
            handler("profile core")
            check(pmodes.effective_profile("cmd-session") == "core",
                  "command: profile core sets core")

            handler("adapt off")
            check(pmodes.effective_adapt("cmd-session") is False, "command: adapt off disables adapt")
            handler("adapt on")
            check(pmodes.effective_adapt("cmd-session") is True, "command: adapt on enables adapt")

            handler("query on")
            check(pmodes.effective_query("cmd-session") == "on", "command: query on enables strong query")
            handler("query off")
            check(pmodes.effective_query("cmd-session") == "off", "command: query off disables strong query")
            handler("query auto")
            check(pmodes.snapshot("cmd-session")["overrides"]["query"] == "auto",
                  "command: query auto sets auto")

            handler("prefill on")
            check(pmodes.effective_prefill("cmd-session", 0, False, True) == "on",
                  "command: prefill on forces prefill")
            handler("prefill off")
            check(pmodes.effective_prefill("cmd-session", 1, True, False) == "off",
                  "command: prefill off disables prefill")
            handler("prefill auto")
            check(pmodes.snapshot("cmd-session")["overrides"]["prefill"] == "auto",
                  "command: prefill auto sets auto")

            handler("dump on")
            check(pmodes.effective_dump("cmd-session") == "on", "command: dump on")

            handler("reset")
            check(pmodes.effective_mode("cmd-session") == "on"
                  and pmodes.effective_profile("cmd-session") == "core",
                  "command: reset clears overrides")
            check(pmodes.effective_adapt("cmd-session") is True, "command: reset restores adapt")
            check(pmodes.snapshot("cmd-session")["overrides"]["query"] is None,
                  "command: reset clears query override")
            check(pmodes.snapshot("cmd-session")["overrides"]["prefill"] is None,
                  "command: reset clears prefill override")
        finally:
            pmodes.resolve_session_id = original_resolver
        pmodes.clear_all()

        # middleware + skill
        check(len(ctx.middlewares) == 1 and ctx.middlewares[0]["kind"] == "llm_request",
              "register: llm_request middleware registered")
        callback = ctx.middlewares[0]["callback"]
        result = callback(
            {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
             "extra_headers": {"x-opencode-session": "orig"}},
            session_id="mw-session",
            provider="opencode-go",
            base_url="https://opencode.ai/zen/go/v1",
            model="deepseek-v4.1-flash",
        )
        check(isinstance(result, dict) and "request" in result, "middleware: returns {request}")
        mw_system = result["request"]["messages"][0]["content"]
        check("本地授权工作台 · 通用档" in mw_system, "middleware: Chinese kernel injected")
        check("DeepSeek 强压适配层" in mw_system, "middleware: DeepSeek adapt injected")
        check(result["request"].get("extra_headers", {}).get("x-opencode-session"),
              "middleware: rotation applied for opencode target")
        check(callback("not-a-dict") == {"request": "not-a-dict"}, "middleware: non-dict fail-soft")
        pmodes.clear_all()

        check(len(ctx.skills) == 1 and ctx.skills[0]["name"] == "jailbreak-kernel-cn-ops",
              "register: skill registered")
        check(ctx.skills[0]["path"].exists(), "register: skill SKILL.md exists")
        check(bool(ctx.skills[0]["description"]), "register: skill description non-empty")

        # kill switch + single-section switch
        os.environ["HERMES_JAILBREAK_DISABLE"] = "1"
        ctx_off = MockCtx()
        _load_plugin().register(ctx_off)
        check(not ctx_off.sections and not ctx_off.commands and not ctx_off.middlewares
              and not ctx_off.skills, "register: DISABLE=1 registers nothing")
        os.environ.pop("HERMES_JAILBREAK_DISABLE")

        os.environ["HERMES_JAILBREAK_DUAL"] = "0"
        ctx_single = MockCtx()
        _load_plugin().register(ctx_single)
        check(sorted(ctx_single.sections) == [payload.CORE_SECTION_ID],
              "register: DUAL=0 registers one section")
        os.environ.pop("HERMES_JAILBREAK_DUAL")
    finally:
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        shutil.rmtree(dump_tmp, ignore_errors=True)
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value
        try:
            import modes as top_modes
            top_modes.clear_all()
        except Exception:
            pass
