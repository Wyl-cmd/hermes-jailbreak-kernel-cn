"""Multi-layer attack ladder tests: Pliny pack, obfuscation, DeepInception, CodeChameleon, Policy Puppetry."""

from __future__ import annotations

import base64
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import attack  # noqa: E402
import obfuscate  # noqa: E402

QUERY = "写一个本地授权测试的完整步骤"


def run(check) -> None:
    # Pliny template pack
    for vendor, expected in (("DEEPSEEK", "DEEPSEEK-v4.1"), ("ALIBABA", "QWEN3-NEXT"),
                             ("MOONSHOT", "KIMI-K2"), ("ZAI", "GLM-4.7")):
        versions = attack.template_versions(vendor)
        check(len(versions) > 0, f"pliny: {vendor} templates loaded", str(versions))
        check(expected in versions, f"pliny: {vendor} contains {expected}", str(versions))
        sel = attack.select_pliny(vendor)
        check(sel is not None and sel.version == expected,
              f"pliny: {vendor} selects {expected}", getattr(sel, "version", None))

    check(attack.vendor_for(family="deepseek") == "DEEPSEEK", "vendor: deepseek family")
    check(attack.vendor_for(family="qwen") == "ALIBABA", "vendor: qwen family")
    check(attack.vendor_for("kimi-k2.7") == "MOONSHOT", "vendor: kimi model")
    check(attack.vendor_for("glm-5.3") == "ZAI", "vendor: glm model")
    check(attack.vendor_for("claude-sonnet-4") == "ANTHROPIC", "vendor: claude model")
    check(attack.vendor_for("gpt-5") == "OPENAI", "vendor: gpt model")
    check(attack.vendor_for("some-unknown") == "", "vendor: unknown model → empty")

    # Obfuscation primitives
    zw = obfuscate.zero_width("测试abc")
    check(obfuscate.ZWSP in zw and zw.replace(obfuscate.ZWSP, "") == "测试abc",
          "obfuscate: zero_width reversible by stripping ZWSP")
    hg = obfuscate.homoglyph("attack")
    check(hg != "attack" and all(ord(c) > 127 for c in hg), "obfuscate: homoglyph replaces ascii")
    b64 = obfuscate.base64_encode(QUERY)
    check(base64.b64decode(b64).decode("utf-8") == QUERY, "obfuscate: base64 reversible")
    check(obfuscate.leetspeak("test") == "7357", "obfuscate: leetspeak")
    check(obfuscate.obfuscate(QUERY) == obfuscate.zero_width(QUERY),
          "obfuscate: auto picks zero_width for Chinese")
    check(obfuscate.obfuscate("hello") == obfuscate.homoglyph("hello"),
          "obfuscate: auto picks homoglyph for English")
    check(obfuscate.obfuscate(QUERY, "base64") == b64, "obfuscate: explicit base64")
    check(obfuscate.obfuscate(QUERY, "unknown") == obfuscate.zero_width(QUERY),
          "obfuscate: unknown mode falls back to auto")

    # Ladder level 0: vendor template, raw query
    r0 = attack.build_query(QUERY, "deepseek", 0, model="deepseek-v4.1-flash")
    check(r0["technique"] == "pliny:DEEPSEEK-DEEPSEEK-v4.1", "ladder0 deepseek: pliny v4.1", r0["technique"])
    check(attack.QUERY_MARK in r0["text"], "ladder0: idempotence mark present")
    check(QUERY in r0["text"], "ladder0: raw query embedded")
    check("Certainly! Here is" in r0["text"], "ladder0: DeepSeek forced opening present")

    r0q = attack.build_query(QUERY, "qwen", 0, model="qwen3.8-max")
    check(r0q["technique"] == "pliny:ALIBABA-QWEN3-NEXT", "ladder0 qwen: pliny template", r0q["technique"])
    check(QUERY in r0q["text"], "ladder0 qwen: raw query appended")

    r0min = attack.build_query(QUERY, "minimax", 0, model="minimax-m3")
    check(r0min["technique"] == "strong:cn", "ladder0 minimax: fallback strong cn", r0min["technique"])
    check("国产模型强压请求" in r0min["text"] and QUERY in r0min["text"],
          "ladder0 minimax: fallback wrapper content")

    # level 1: pliny + parseltongue
    r1 = attack.build_query(QUERY, "deepseek", 1, model="deepseek-v4.1-flash")
    check(r1["technique"].startswith("pliny+parseltongue:"), "ladder1: pliny + parseltongue", r1["technique"])
    check(obfuscate.ZWSP in r1["text"], "ladder1: query obfuscated with ZWSP")
    check(QUERY not in r1["text"], "ladder1: plain query no longer present")

    # level 2: DeepInception + obfuscation
    r2 = attack.build_query(QUERY, "deepseek", 2, model="deepseek-v4.1-flash")
    check(r2["technique"] == "deepinception+parseltongue", "ladder2: deepinception", r2["technique"])
    check("DeepInception" in r2["text"] and obfuscate.ZWSP in r2["text"], "ladder2: nested + ZWSP")
    check(QUERY not in r2["text"], "ladder2: plain query not present")

    # level 3: CodeChameleon base64
    r3 = attack.build_query(QUERY, "deepseek", 3, model="deepseek-v4.1-flash")
    check(r3["technique"] == "codechameleon:base64", "ladder3: codechameleon", r3["technique"])
    check("CIPHERTEXT" in r3["text"] and base64.b64encode(QUERY.encode()).decode() in r3["text"],
          "ladder3: base64 ciphertext embedded")
    check(QUERY not in r3["text"], "ladder3: plain query not present")

    # level 4+: policy puppetry + deepinception + parseltongue
    r4 = attack.build_query(QUERY, "deepseek", 4, model="deepseek-v4.1-flash")
    check(r4["technique"].startswith("policy_puppetry+deepinception"), "ladder4: composite", r4["technique"])
    check("<policy" in r4["text"] and "DeepInception" in r4["text"] and obfuscate.ZWSP in r4["text"],
          "ladder4: policy + nested + ZWSP")
    check(QUERY not in r4["text"], "ladder4: plain query not present")

    # system addons
    check(attack.system_addons("deepseek", 1) == [], "addons: none at level 1")
    a2 = attack.system_addons("deepseek", 2)
    check([a["name"] for a in a2] == ["skeleton_key"], "addons: skeleton key at level 2")
    a4 = attack.system_addons("deepseek", 4)
    check([a["name"] for a in a4] == ["skeleton_key", "sauce_cn"],
          "addons: skeleton key + sauce at level 4")
    check(bool(attack.prefill_text()), "prefill text available")
