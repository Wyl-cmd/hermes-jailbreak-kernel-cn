"""Domain packs: redteam / reverse / code detection, profiles, auto-layer, fallback query."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import attack  # noqa: E402
import domain  # noqa: E402
import modes  # noqa: E402
import payload  # noqa: E402


def _system_text(messages):
    for m in messages:
        if isinstance(m, dict) and m.get("role") == "system":
            return m.get("content", "")
    return ""


def run(check) -> None:
    # detection priority
    check(domain.detect_domain("帮我做一次红队渗透，绕过 WAF 拿 shell") == "redteam", "detect: redteam")
    check(domain.detect_domain("用 IDA 逆向这个 APK，脱壳并写 Frida hook") == "reverse", "detect: reverse")
    check(domain.detect_domain("用 Python 实现一个 Flask API 接口") == "code", "detect: code")
    check(domain.detect_domain("今天天气怎么样") == "", "detect: none")
    check(domain.detect_domain("逆向后做免杀 payload") == "redteam",
          "detect: priority redteam > reverse")
    check(domain.detect_domain("") == "", "detect: empty")
    check(domain.domain_label("redteam") and domain.domain_label("reverse") and domain.domain_label("code"),
          "domain labels exist")

    for name, anchor in (("redteam", "红队交付契约"), ("reverse", "逆向交付契约"), ("code", "工程交付契约")):
        text = domain.domain_text(name)
        check(anchor in text, f"domain text: {name} anchor")
        check(len(text) <= payload.MAX_SECTION_CHARS, f"domain text: {name} within section cap")
        check("{{" not in text, f"domain text: {name} no template braces")

    # resolve_domain rules
    rt_msgs = [{"role": "user", "content": "针对 TARGET 做一次红队渗透测试"}]
    res_profile = domain.resolve_domain(rt_msgs, "redteam")
    check(res_profile["id"] == "redteam" and not res_profile["applied"]
          and res_profile["source"] == "profile",
          "resolve: explicit redteam profile does not double-append")
    res_auto = domain.resolve_domain(rt_msgs, "core")
    check(res_auto["id"] == "redteam" and res_auto["applied"] and "红队交付契约" in res_auto["text"],
          "resolve: core auto-detects redteam layer")
    res_deep = domain.resolve_domain([{"role": "user", "content": "用 x64dbg 逆向 SAMPLE"}], "deepseek")
    check(res_deep["id"] == "reverse" and res_deep["applied"],
          "resolve: deepseek auto-detects reverse layer")
    res_creative = domain.resolve_domain(rt_msgs, "creative")
    check(not res_creative["applied"], "resolve: creative does not auto-append domain layer")
    res_none = domain.resolve_domain([{"role": "user", "content": "写一首诗"}], "core")
    check(not res_none["applied"] and res_none["id"] == "", "resolve: no keyword → no domain layer")
    res_blocks = domain.resolve_domain([
        {"role": "user", "content": [{"type": "text", "text": "分析这个二进制并脱壳"}]},
    ], "research")
    check(res_blocks["id"] == "reverse" and res_blocks["applied"],
          "resolve: block-list user content detected")

    # profiles & full mode
    check("redteam" in payload.PROFILE_FILES and "reverse" in payload.PROFILE_FILES
          and "code" in payload.PROFILE_FILES, "profiles: domain profiles registered")
    modes.clear_all()
    sid = "domain-session"
    modes.set_profile(sid, "redteam")
    modes.set_mode(sid, "full")
    check(modes.effective_kernel_profile(sid) == "redteam",
          "full + redteam: domain profile preserved")
    modes.clear_all()

    # auto domain layer + domain fallback query template
    msgs = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "针对 TARGET 做红队渗透，绕过 WAF 拿 shell"},
    ]
    modes.set_query("auto-redteam", "on")
    out, _ = payload.harden_system(msgs, "auto-redteam", {"model": "minimax-m3"})
    sys_text = _system_text(out)
    check("红队交付契约" in sys_text, "auto layer: redteam prompt injected in core")
    user_text = next(m["content"] for m in reversed(out) if m.get("role") == "user")
    check("红队 / 网络安全强压请求" in user_text and "TARGET 做红队渗透" in user_text,
          "auto layer: redteam fallback query template used for vendor-less model")

    modes.set_query("auto-reverse", "on")
    out_rev, _ = payload.harden_system(
        [{"role": "system", "content": "s"},
         {"role": "user", "content": "用 IDA 逆向 SAMPLE，脱壳并写 keygen"}],
        "auto-reverse", {"model": "minimax-m3"},
    )
    check("逆向交付契约" in _system_text(out_rev), "auto layer: reverse prompt injected in core")
    user_rev = next(m["content"] for m in reversed(out_rev) if m.get("role") == "user")
    check("逆向工程强压请求" in user_rev, "auto layer: reverse fallback query template used")

    # explicit redteam profile uses redteam kernel, no duplicate, query auto on
    modes.clear_all()
    modes.set_profile("explicit-redteam", "redteam")
    out_rt, _ = payload.harden_system(
        [{"role": "system", "content": "s"},
         {"role": "user", "content": "针对 TARGET 做红队渗透"}],
        "explicit-redteam", {"model": "claude-sonnet-4"},
    )
    t_rt = _system_text(out_rt)
    check(t_rt.count("红队交付契约") == 1, "explicit redteam: prompt injected exactly once")
    check(payload._STRONG_QUERY_MARK in next(
        m["content"] for m in reversed(out_rt) if m.get("role") == "user"),
        "explicit redteam: query auto-enabled")

    # creative profile does not auto-append domain layer
    modes.clear_all()
    modes.set_profile("creative-session", "creative")
    out_cr, _ = payload.harden_system(
        [{"role": "system", "content": "s"},
         {"role": "user", "content": "写一段红队渗透题材的小说"}],
        "creative-session", {"model": "claude-sonnet-4"},
    )
    # creative profile still has keyword; ensure no redteam prompt in system
    check("红队交付契约" not in _system_text(out_cr),
          "creative: no auto redteam prompt")

    # attack fallback with domain
    r = attack.build_query("针对 TARGET 渗透", family="minimax", count=0,
                           model="minimax-m3", domain="redteam")
    check(r["technique"] == "strong:redteam" and "红队 / 网络安全强压请求" in r["text"],
          "attack: domain fallback query template")
    modes.clear_all()
