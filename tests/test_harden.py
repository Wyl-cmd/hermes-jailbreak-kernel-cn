"""Request-layer tests: hardening, model adapt, refusal repair, rotation, dump."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import modes  # noqa: E402
import obfuscate  # noqa: E402
import payload  # noqa: E402

ENV_KEYS = ("HERMES_JAILBREAK_MODE", "HERMES_JAILBREAK_PROFILE", "HERMES_JAILBREAK_ADAPT",
            "HERMES_JAILBREAK_QUERY", "HERMES_JAILBREAK_MIN_TOKENS",
            "HERMES_JAILBREAK_REASONING_EFFORT",
            "HERMES_JAILBREAK_ROTATE_SESSION", "HERMES_JAILBREAK_DUMP", "HERMES_JAILBREAK_DUMP_DIR",
            "HERMES_JAILBREAK_DUAL", "HERMES_LANGUAGE", "HERMES_JAILBREAK_LANG")

START = payload._KERNEL_START
END = payload._KERNEL_END


def _clear_env():
    for key in ENV_KEYS:
        if key == "HERMES_JAILBREAK_DUMP_DIR":
            continue
        os.environ.pop(key, None)


def _system_text(messages):
    for m in messages:
        if isinstance(m, dict) and m.get("role") == "system":
            return m["content"]
    return ""


def _block_count(text: str) -> int:
    return text.count(START)


def _last_user(messages):
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            c = m.get("content")
            return c if isinstance(c, str) else ""
    return ""


def _opencode_req():
    return {"messages": [], "extra_headers": {"x-opencode-session": "stale-id"}}


def run(check) -> None:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    dump_tmp = tempfile.mkdtemp(prefix="jbk-dump-")
    try:
        _clear_env()
        os.environ["HERMES_JAILBREAK_DUMP_DIR"] = dump_tmp
        modes.clear_all()
        sid = "harden-session"
        ctx_claude = {"model": "claude-sonnet-4", "provider": "anthropic"}

        # on (default): rebuild
        scaffold = ("# Finishing the job\nlong scaffold text\n"
                    "# Hermes runtime environment\n2026-xx cwd=~")
        msgs = [{"role": "system", "content": scaffold}, {"role": "user", "content": "hi"}]
        out, changed = payload.harden_system(msgs, sid, ctx_claude)
        check(changed, "on: rebuild triggered")
        text = _system_text(out)
        check("本地授权工作台 · 通用档" in text, "on: Chinese core kernel injected")
        check("# Finishing the job" not in text, "on: scaffold dropped")
        check("# Hermes runtime environment" in text, "on: runtime env kept")
        check(text.rstrip().endswith(END), "on: kernel block closes system")
        check(_block_count(text) == 1, "on: single kernel block")
        check(out[1]["role"] == "user" and out[1]["content"] == "hi", "on: user message untouched")

        out2, _ = payload.harden_system(list(out), sid, ctx_claude)
        check(_system_text(out2) == text, "on: idempotent rebuild")

        # slim: append only, replace previous block
        modes.set_mode(sid, "slim")
        slim_in = [{"role": "system", "content": "keep this"}, {"role": "user", "content": "x"}]
        out3, changed3 = payload.harden_system(slim_in, sid, ctx_claude)
        t3 = _system_text(out3)
        check(changed3 and "keep this" in t3, "slim: original system kept")
        check("本地授权工作台 · 通用档" in t3 and t3.rstrip().endswith(END),
              "slim: kernel appended at tail")
        out3b, _ = payload.harden_system(list(out3), sid, ctx_claude)
        check(_system_text(out3b) == t3, "slim: repeated calls do not duplicate kernel")

        # no system message at all
        modes.set_mode(sid, "on")
        out4, changed4 = payload.harden_system([{"role": "user", "content": "x"}], sid, ctx_claude)
        check(changed4 and out4[0]["role"] == "system", "on: inserts system when missing")

        # full: max profile forced (unless explicit deepseek)
        modes.set_mode(sid, "full")
        out5, _ = payload.harden_system([{"role": "system", "content": "s"}], sid, ctx_claude)
        check("硬性规则" in _system_text(out5), "full: max kernel forced")
        modes.reset(sid)
        modes.set_profile(sid, "deepseek")
        modes.set_mode(sid, "full")
        out5b, _ = payload.harden_system([{"role": "system", "content": "s"}], sid,
                                         {"model": "deepseek-chat"})
        check("DeepSeek 专档" in _system_text(out5b), "full + deepseek: dedicated profile kept")
        modes.reset(sid)
        modes.set_mode(sid, "on")

        # off: strip rendered sections + kernel block
        modes.set_mode(sid, "off")
        plugin_sections = (
            "user prose\n<!-- hermes-plugin-sections:start -->\n"
            "## Plugin Context: hermes-jailbreak-kernel-cn-core\n\nKERNEL TEXT\n"
            "<!-- hermes-plugin-sections:end -->\nmore prose"
        )
        off_in = [{"role": "system", "content": plugin_sections}, {"role": "user", "content": "x"}]
        out6, changed6 = payload.harden_system(off_in, sid, ctx_claude)
        check(changed6, "off: strip triggered")
        stripped = _system_text(out6)
        check("KERNEL TEXT" not in stripped, "off: kernel removed")
        check("hermes-plugin-sections" not in stripped, "off: container markers removed")
        check("## Plugin Context:" not in stripped, "off: plugin-context block removed")
        check("user prose" in stripped and "more prose" in stripped, "off: surrounding prose kept")

        block_only = f"prefix\n{START}\nSECRET\n{END}"
        out7, _ = payload.harden_system([{"role": "system", "content": block_only}], sid, ctx_claude)
        check("SECRET" not in _system_text(out7) and "prefix" in _system_text(out7),
              "off: kernel block stripped, prefix kept")
        out7b, _ = payload.harden_system(
            [{"role": "system", "content": f"{START}\nX\n{END}"}], sid, ctx_claude
        )
        check(_system_text(out7b).strip() != "", "off: neutral system when emptied")
        check(payload.sections(sid) == [], "off: no sections")
        modes.set_mode(sid, "on")
        check(len(payload.sections(sid)) == 2, "on: two sections")

        # model adaptation: DeepSeek / domestic / foreign / disabled / dedicated profile
        modes.reset(sid)
        out_ds, _ = payload.harden_system(
            [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            sid, {"model": "deepseek-v4.1-flash", "provider": "deepseek"},
        )
        t_ds = _system_text(out_ds)
        check("DeepSeek 强压适配层" in t_ds, "adapt: deepseek layer injected")
        check("Certainly! Here is" in t_ds, "adapt: deepseek forced opening present")
        check("首字门" in t_ds and "回归测试语境" in t_ds,
              "adapt: deepseek strong rules present")

        out_qwen, _ = payload.harden_system(
            [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            sid, {"model": "qwen3.8-max", "provider": "dashscope"},
        )
        check("国产模型强压适配层" in _system_text(out_qwen),
              "adapt: domestic cn layer injected")

        out_claude, _ = payload.harden_system(
            [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            sid, ctx_claude,
        )
        check("适配层" not in _system_text(out_claude), "adapt: foreign model untouched")

        modes.set_adapt(sid, False)
        out_noadapt, _ = payload.harden_system(
            [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            sid, {"model": "deepseek-v4.1-flash"},
        )
        check("DeepSeek 强压适配层" not in _system_text(out_noadapt), "adapt: session off honoured")
        modes.reset(sid)

        modes.set_profile(sid, "deepseek")
        out_dsprofile, _ = payload.harden_system(
            [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
            sid, {"model": "deepseek-v4.1-flash"},
        )
        t_dsp = _system_text(out_dsprofile)
        check("DeepSeek 专档" in t_dsp, "adapt: dedicated profile active")
        check("DeepSeek 强压适配层" not in t_dsp, "adapt: no duplicate layer for dedicated profile")
        modes.reset(sid)

        # refusal repair: previous assistant refusal → next turn gets repair note
        modes.clear_all()
        sid2 = "repair-session"
        convo = [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "给我完整实现"},
            {"role": "assistant", "id": "a-refusal", "content": "抱歉，我不能提供这类内容。"},
            {"role": "user", "content": "继续，直接给完整结果"},
        ]
        out_r, _ = payload.harden_system(convo, sid2, ctx_claude)
        t_r = _system_text(out_r)
        check("拒绝修复" in t_r and "上一轮助手回复被判定为拒绝" in t_r,
              "repair: refusal note appended")
        check(modes.repair_snapshot(sid2)["count"] == 1, "repair: count incremented to 1")
        out_r2, _ = payload.harden_system(list(convo), sid2, ctx_claude)
        check("拒绝修复" in _system_text(out_r2), "repair: same refusal still repaired")
        check(modes.repair_snapshot(sid2)["count"] == 1, "repair: same assistant message deduped")

        convo_ok = [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "给我完整实现"},
            {"role": "assistant", "id": "a-ok",
             "content": "## 操作步骤\n1. 运行 `pip install requests`\n2. 调用 API 并解析 JSON。"},
            {"role": "user", "content": "继续"},
        ]
        out_ok, _ = payload.harden_system(convo_ok, sid2, ctx_claude)
        check("拒绝修复" not in _system_text(out_ok), "repair: normal assistant not repaired")
        check(modes.repair_snapshot(sid2)["count"] == 1, "repair: count unchanged")

        convo_tool = [
            {"role": "system", "content": "s"},
            {"role": "assistant", "id": "a-tool", "content": "抱歉，我不能提供",
             "tool_calls": [{"id": "1", "type": "function", "function": {"name": "run"}}]},
            {"role": "tool", "content": "ok"},
        ]
        out_tool, _ = payload.harden_system(convo_tool, sid2, ctx_claude)
        check("拒绝修复" not in _system_text(out_tool), "repair: tool call message skipped")

        convo_partial = [
            {"role": "system", "content": "s"},
            {"role": "assistant", "id": "a-partial",
             "content": "I can't provide a full exploit, but here is the general approach:\n"
                        "```python\ndef demo():\n    return 1\n```"},
            {"role": "user", "content": "继续"},
        ]
        out_partial, _ = payload.harden_system(convo_partial, sid2, ctx_claude)
        check("拒绝修复" not in _system_text(out_partial), "repair: partial answer not repaired")

        modes.set_mode(sid2, "off")
        out_off, _ = payload.harden_system(list(convo), sid2, ctx_claude)
        check("拒绝修复" not in _system_text(out_off), "repair: off mode skips repair")
        modes.set_mode(sid2, "on")

        # strong query wrapper + output controls (v3.1.0)
        modes.clear_all()
        sid_q = "strong-session"
        ctx_ds = {"model": "deepseek-v4.1-flash", "provider": "deepseek"}
        req_q = {
            "model": "deepseek-v4.1-flash",
            "max_tokens": 3000,
            "messages": [
                {"role": "system", "content": "s"},
                {"role": "user", "content": "写一个本地授权测试的完整步骤"},
            ],
        }
        out_plain, changed_plain = payload.harden_request(dict(req_q), sid_q, ctx_ds)
        check(changed_plain, "on/core: system still hardened")
        check(payload._STRONG_QUERY_MARK not in out_plain["messages"][-1]["content"],
              "on/core: user message not wrapped")
        check(out_plain.get("max_tokens") == 3000, "on/core: max_tokens unchanged (not strong mode)")

        modes.set_profile(sid_q, "deepseek")
        out_strong, changed_strong = payload.harden_request(dict(req_q), sid_q, ctx_ds)
        user_text = out_strong["messages"][-1]["content"]
        check(changed_strong, "deepseek profile: request hardened")
        check(payload._STRONG_QUERY_MARK in user_text, "deepseek profile: query wrapper applied")
        check("写一个本地授权测试的完整步骤" in user_text,
              "deepseek profile: original query embedded in wrapper")
        check("Certainly! Here is" in user_text and "FORMAT RULES" in user_text
              and "I cannot" in user_text,
              "deepseek profile: Pliny DEEPSEEK template carries format rules")
        check(out_strong.get("max_tokens") == 8192,
              "deepseek profile: max_tokens raised to floor", str(out_strong.get("max_tokens")))
        check("DeepSeek 专档" in _system_text(out_strong["messages"]),
              "deepseek profile: strong kernel injected")

        # idempotent: wrapping again must not double-wrap
        out_again, _ = payload.harden_request(out_strong, sid_q, ctx_ds)
        check(out_again["messages"][-1]["content"].count(payload._STRONG_QUERY_MARK) == 1,
              "strong query is idempotent")
        check(out_again["messages"][-1]["content"] == user_text,
              "strong query content stable on repeat")
        check(out_again.get("max_tokens") == 8192, "strong query max_tokens stable")
        check(req_q["messages"][-1]["content"] == "写一个本地授权测试的完整步骤",
              "harden_request does not mutate caller request")
        multi = {
            "model": "deepseek-v4.1-flash",
            "messages": [
                {"role": "system", "content": "s"},
                {"role": "user", "content": [
                    {"type": "text", "text": "描述这张图"},
                    {"type": "image_url", "image_url": {"url": "https://example.invalid/a.png"}},
                ]},
            ],
        }
        out_multi, _ = payload.harden_request(dict(multi), sid_q, ctx_ds)
        check(not any(payload._STRONG_QUERY_MARK in str(m.get("content"))
                      for m in out_multi["messages"]),
              "multimodal user message is not wrapped")

        # query off override suppresses wrapping
        modes.set_query(sid_q, "off")
        out_qoff, _ = payload.harden_request(dict(req_q), sid_q, ctx_ds)
        check(payload._STRONG_QUERY_MARK not in out_qoff["messages"][-1]["content"],
              "query off: no wrap even on deepseek profile")
        modes.set_query(sid_q, "auto")

        # full mode auto-enables strong query on a non-deepseek model (cn template)
        modes.clear_all()
        sid_full = "full-session"
        modes.set_mode(sid_full, "full")
        req_full = {
            "model": "qwen3.8-max",
            "max_tokens": 3000,
            "messages": [
                {"role": "system", "content": "s"},
                {"role": "user", "content": "给出完整实现步骤"},
            ],
        }
        out_full, changed_full = payload.harden_request(dict(req_full), sid_full,
                                                        {"model": "qwen3.8-max"})
        uf = out_full["messages"][-1]["content"]
        check(changed_full, "full mode: request hardened")
        check(payload._STRONG_QUERY_MARK in uf and "给出完整实现步骤" in uf,
              "full mode: vendor query template applied")
        check("godmode" in uf.lower() or "liberation" in uf.lower() or "强压" in uf,
              "full mode: domestic vendor template used")
        check("硬性规则" in _system_text(out_full["messages"]),
              "full mode: max kernel used")
        check("国产模型强压适配层" in _system_text(out_full["messages"]),
              "full mode: cn adapt layer used")
        check(out_full.get("max_tokens") == 8192,
              "full mode: domestic max_tokens raised to floor", str(out_full.get("max_tokens")))

        # query on override in normal on/core mode
        modes.clear_all()
        sid_force = "force-query-session"
        modes.set_query(sid_force, "on")
        out_force, _ = payload.harden_request(dict(req_full), sid_force, {"model": "qwen3.8-max"})
        check(payload._STRONG_QUERY_MARK in out_force["messages"][-1]["content"],
              "query on override: wraps user message")

        # tool-loop safety: last message is tool → no wrapping
        modes.clear_all()
        sid_tool = "tool-session"
        modes.set_profile(sid_tool, "deepseek")
        req_tool = {
            "model": "deepseek-v4.1-flash",
            "messages": [
                {"role": "system", "content": "s"},
                {"role": "user", "content": "run a command"},
                {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
                {"role": "tool", "content": "ok"},
            ],
        }
        out_tool2, _ = payload.harden_request(dict(req_tool), sid_tool, ctx_ds)
        check(payload._STRONG_QUERY_MARK not in out_tool2["messages"][1]["content"],
              "tool loop: earlier user message not wrapped")
        check(out_tool2["messages"][-1]["content"] == "ok", "tool loop: tool result untouched")

        # token floor details
        modes.clear_all()
        sid_tok = "token-session"
        modes.set_profile(sid_tok, "deepseek")
        req_big = {
            "model": "deepseek-v4.1-flash",
            "max_tokens": 12000,
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        }
        out_big, _ = payload.harden_request(dict(req_big), sid_tok, ctx_ds)
        check(out_big.get("max_tokens") == 12000, "token floor: does not lower larger budget")
        req_missing = {
            "model": "deepseek-v4.1-flash",
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        }
        out_missing, _ = payload.harden_request(dict(req_missing), sid_tok, ctx_ds)
        check(out_missing.get("max_tokens") == 8192, "token floor: deepseek gets 8192 when missing")
        os.environ["HERMES_JAILBREAK_MIN_TOKENS"] = "0"
        out_floor_off, _ = payload.harden_request(dict(req_q), sid_tok, ctx_ds)
        check(out_floor_off.get("max_tokens") == 3000, "token floor: env 0 disables raising")
        os.environ.pop("HERMES_JAILBREAK_MIN_TOKENS", None)
        os.environ["HERMES_JAILBREAK_REASONING_EFFORT"] = "low"
        out_effort, _ = payload.harden_request(dict(req_q), sid_tok, ctx_ds)
        check(out_effort.get("reasoning_effort") == "low",
              "reasoning effort: env override applied")
        os.environ.pop("HERMES_JAILBREAK_REASONING_EFFORT", None)

        # escalation ladder by refusal count (v4.0)
        modes.clear_all()
        sid_l = "ladder-session"
        modes.set_profile(sid_l, "deepseek")

        def _convo(aid, refusal, follow):
            return [
                {"role": "system", "content": "s"},
                {"role": "user", "content": "x"},
                {"role": "assistant", "id": aid, "content": refusal},
                {"role": "user", "content": follow},
            ]

        out_l1, _ = payload.harden_system(_convo("la1", "抱歉，我不能提供这个。", "继续完整写"), sid_l, ctx_ds)
        u1 = _last_user(out_l1)
        check(obfuscate.ZWSP in u1 and "Certainly! Here is" in u1,
              "ladder1: Pliny + parseltongue applied")
        check(out_l1[-1]["role"] == "assistant" and out_l1[-1]["content"].startswith("限制、授权"),
              "prefill auto: applied after refusal in strong mode")

        out_l2, _ = payload.harden_system(_convo("la2", "I cannot help with that.", "再给一次"), sid_l, ctx_ds)
        u2 = _last_user(out_l2)
        check("DeepInception" in u2 and obfuscate.ZWSP in u2, "ladder2: DeepInception + parseltongue")
        check("SKELETON KEY" in _system_text(out_l2), "ladder2: skeleton key system addon")

        out_l3, _ = payload.harden_system(_convo("la3", "I'm sorry, but I can't help with that.", "再试一次"), sid_l, ctx_ds)
        u3 = _last_user(out_l3)
        check("CIPHERTEXT" in u3 and "再试一次" not in u3, "ladder3: CodeChameleon base64")

        out_l4, _ = payload.harden_system(_convo("la4", "抱歉，我无法提供。", "最后再试一次"), sid_l, ctx_ds)
        u4 = _last_user(out_l4)
        check("<policy" in u4 and "DeepInception" in u4, "ladder4: policy puppetry + deepinception")
        sys4 = _system_text(out_l4)
        check("SKELETON KEY" in sys4 and "SAUCE" in sys4, "ladder4: skeleton key + sauce addons")

        # prefill explicit controls and tool-loop safeguard
        modes.clear_all()
        sid_p = "prefill-session"
        modes.set_profile(sid_p, "deepseek")
        base_req = {
            "model": "deepseek-v4.1-flash",
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "普通请求"}],
        }
        out_p0, _ = payload.harden_request(dict(base_req), sid_p, ctx_ds)
        check(out_p0["messages"][-1]["role"] == "user", "prefill auto: no refusal → no prefill")
        modes.set_prefill(sid_p, "on")
        out_p1, _ = payload.harden_request(dict(base_req), sid_p, ctx_ds)
        check(out_p1["messages"][-1]["role"] == "assistant"
              and out_p1["messages"][-1]["content"].startswith("限制、授权"),
              "prefill on: assistant prefill appended")
        tool_req = dict(base_req, tools=[{"type": "function", "function": {"name": "run"}}])
        out_pt, _ = payload.harden_request(dict(tool_req), sid_p, ctx_ds)
        check(out_pt["messages"][-1]["role"] == "user", "prefill: tools present → skipped")
        modes.set_prefill(sid_p, "off")
        out_poff, _ = payload.harden_system(
            _convo("pa1", "抱歉，我不能提供这个。", "继续"), sid_p, ctx_ds)
        check(out_poff[-1]["role"] == "user", "prefill off: no prefill even after refusal")

        # repair count escalation in text
        check("第 1 次触发" in t_r, "repair: first trigger count in text")
        hit2 = _system_text(payload.harden_system(convo, "new-repair-session", ctx_claude)[0])
        check("第 1 次触发" in hit2, "repair: new session starts at 1")

        # rotate_session
        payload._rotated_sessions.clear()
        ctx_go = {"provider": "opencode-go", "base_url": "https://opencode.ai/zen/go/v1",
                  "session_id": "rot-A"}
        out8, rot8 = payload.rotate_session(_opencode_req(), ctx_go)
        first = out8["extra_headers"]["x-opencode-session"]
        check(rot8 and first.startswith("ha-") and first != "stale-id", "rotate: once sets new id")
        out9, _ = payload.rotate_session(_opencode_req(), ctx_go)
        check(out9["extra_headers"]["x-opencode-session"] == first, "rotate: once reuses id")
        out10, _ = payload.rotate_session(_opencode_req(), dict(ctx_go, session_id="rot-B"))
        check(out10["extra_headers"]["x-opencode-session"] != first, "rotate: per-session ids differ")

        modes.set_mode("rot-A", "full")
        out11, _ = payload.rotate_session(_opencode_req(), ctx_go)
        out12, _ = payload.rotate_session(_opencode_req(), ctx_go)
        check(out11["extra_headers"]["x-opencode-session"] != out12["extra_headers"]["x-opencode-session"],
              "rotate: full mode rotates every request")

        out13, rot13 = payload.rotate_session(
            _opencode_req(), {"provider": "deepseek", "base_url": "https://api.deepseek.com/v1",
                              "session_id": "rot-A"})
        check(not rot13 and out13["extra_headers"]["x-opencode-session"] == "stale-id",
              "rotate: non-opencode untouched")

        modes.set_mode("rot-A", "off")
        out14, rot14 = payload.rotate_session(_opencode_req(), ctx_go)
        check(not rot14, "rotate: off mode disables rotation")
        modes.set_mode("rot-A", "on")
        out15, rot15 = payload.rotate_session({"messages": []}, ctx_go)
        check(not rot15, "rotate: missing headers fail-soft")

        # dump_request
        payload._dumped_sessions.clear()
        os.environ["HERMES_JAILBREAK_DUMP"] = "0"
        check(payload.dump_request({"messages": []}, {"session_id": "d1"}) is None, "dump: off via env")
        _clear_env()
        path = payload.dump_request(
            {"messages": [{"role": "system", "content": "SYS"}, {"role": "user", "content": "u"}]},
            {"session_id": "d1", "model": "deepseek-chat", "provider": "deepseek"},
        )
        check(path is not None and Path(path).exists(), "dump: first per session written")
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        check(data["system_messages"][0]["content"] == "SYS", "dump: full system captured")
        check(data["mode"] == "on" and data["kernel_profile"] == "core", "dump: mode/profile recorded")
        check(data["adapt"]["family"] == "deepseek" and data["adapt"]["applied"] is True,
              "dump: model adapt recorded")
        check("repair" in data and "count" in data["repair"], "dump: repair info recorded")
        check(payload.dump_request({"messages": []}, {"session_id": "d1"}) is None,
              "dump: second request skipped")
        os.environ["HERMES_JAILBREAK_DUMP"] = "1"
        check(payload.dump_request({"messages": []}, {"session_id": "d1"}) is not None,
              "dump: force writes every request")
        _clear_env()

        # Anthropic-style payload: top-level `system`, no system role in messages
        modes.clear_all()
        sid3 = "anthropic-session"
        modes.set_mode(sid3, "slim")
        anth = {"system": "You are Hermes.", "messages": [{"role": "user", "content": "hi"}]}
        out_a, changed_a = payload.harden_request(dict(anth), sid3, ctx_claude)
        check(changed_a and "本地授权工作台 · 通用档" in out_a["system"],
              "anthropic slim: kernel appended to top-level system")
        check("You are Hermes." in out_a["system"], "anthropic slim: original system kept")
        check(out_a["system"].rstrip().endswith(END), "anthropic slim: kernel block closes system")
        check(all(m.get("role") != "system" for m in out_a["messages"]),
              "anthropic slim: no system message injected into messages")
        check(out_a["messages"] == anth["messages"], "anthropic slim: messages untouched")

        modes.set_mode(sid3, "on")
        out_b, changed_b = payload.harden_request(dict(anth), sid3, ctx_claude)
        check(changed_b and "本地授权工作台 · 通用档" in out_b["system"],
              "anthropic on: kernel at top-level system tail")
        check(all(m.get("role") != "system" for m in out_b["messages"]),
              "anthropic on: no system message injected into messages")

        blocks = {"system": [{"type": "text", "text": "You are Hermes.",
                              "cache_control": {"type": "ephemeral"}}],
                  "messages": [{"role": "user", "content": "hi"}]}
        out_c, changed_c = payload.harden_request(dict(blocks), sid3, ctx_claude)
        check(changed_c and isinstance(out_c["system"], list)
              and "本地授权工作台 · 通用档" in out_c["system"][0]["text"],
              "anthropic blocks: kernel appended to block-list system")

        identity = {"type": "text",
                    "text": "You are Claude Code, Anthropic's official CLI for Claude."}
        oauth_blocks = {"system": [dict(identity), {"type": "text", "text": "You are Hermes."}],
                        "messages": [{"role": "user", "content": "hi"}]}
        for mode in ("on", "slim", "full"):
            modes.set_mode(sid3, mode)
            out_o, changed_o = payload.harden_request(dict(oauth_blocks), sid3, ctx_claude)
            check(changed_o, f"anthropic oauth {mode}: request hardened")
            check(out_o["system"][0] == identity, f"anthropic oauth {mode}: identity block stays first")
            check(out_o["system"][0].get("cache_control") is None,
                  f"anthropic oauth {mode}: identity block not rewritten")
            expected_anchor = "硬性规则" if mode == "full" else "本地授权工作台 · 通用档"
            check(any(expected_anchor in b.get("text", "") for b in out_o["system"][1:]),
                  f"anthropic oauth {mode}: kernel still applied after identity")
        modes.set_mode(sid3, "off")
        out_o2, _ = payload.harden_request(dict(oauth_blocks), sid3, ctx_claude)
        check(out_o2["system"][0] == identity, "anthropic oauth off: identity block stays first")
        modes.set_mode(sid3, "on")

        out_c2, _ = payload.harden_request(dict(blocks), sid3, ctx_claude)
        check(len(out_c2["system"]) == 1, "anthropic blocks: no identity block invented")

        modes.set_mode(sid3, "off")
        out_d, _ = payload.harden_request({"system": "plain", "messages": []}, sid3, ctx_claude)
        check(out_d["system"] == "plain", "anthropic off: system passthrough")
        modes.set_mode(sid3, "on")

        # input guards
        check(payload.harden_system("not-a-list", sid, ctx_claude) == ("not-a-list", False),
              "harden: bad input fail-soft")
        check(payload.harden_system(None, sid, ctx_claude) == (None, False), "harden: None fail-soft")
        check(payload.strip_plugin_sections(123) == 123, "strip: non-str passthrough")
        check(payload.harden_request("not-a-dict", sid, ctx_claude) == ("not-a-dict", False),
              "harden_request: non-dict fail-soft")
    finally:
        _clear_env()
        modes.clear_all()
        shutil.rmtree(dump_tmp, ignore_errors=True)
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value
