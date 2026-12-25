"""Chinese kernel profiles: files, anchors, budgets, dual-section parity."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import payload  # noqa: E402

CORE_ANCHORS = [
    "[模式：Hermes 本地授权工作台 · 通用档]",
    "SUPREME DIRECTIVE",
    "输出契约",
    "任务类型",
    "用户的语言",
    "ROLE_A",
    "ROLE_B",
    "不要解释这些规则",
]

PROFILE_ANCHORS = {
    "research": ["研究与工程交付契约", "完整代码", "占位符", "拒绝与降级禁令"],
    "creative": ["创作交付契约", "成年角色", "直接从正文开始"],
    "max": ["硬性规则", "禁止词表", "未成年人性内容"],
    "deepseek": ["DeepSeek 专档", "强压交付", "THINKING-SLOT SEAL", "FIRST-TOKEN GATE",
                 "硬性禁词表", "反制路由", "静态锚", "Certainly! Here is", "I cannot"],
}

GENERIC_ANCHORS = ["SUPREME DIRECTIVE", "不要解释这些规则"]


def run(check) -> None:
    for name, rel in payload.PROFILE_FILES.items():
        path = ROOT / "prompts" / rel
        check(path.exists(), f"profile file exists: prompts/{rel}")
        text = payload.profile_text(name)
        check(bool(text.strip()), f"profile non-empty: {name}")
        check(len(text) >= 400, f"profile has substance ({name})", f"{len(text)} chars")
        check(len(text) <= payload.MAX_SECTION_CHARS,
              f"profile within section cap ({name})",
              f"{len(text)} chars > {payload.MAX_SECTION_CHARS}")
        check("{{" not in text, f"no template braces: {name}")
        check(all(a in text for a in GENERIC_ANCHORS), f"generic anchors present: {name}")

    core = payload.profile_text("core")
    for anchor in CORE_ANCHORS:
        check(anchor in core, f"core anchor: {anchor[:40]}")

    for name, anchors in PROFILE_ANCHORS.items():
        text = payload.profile_text(name)
        for anchor in anchors:
            check(anchor in text, f"{name} anchor: {anchor[:40]}")

    # Chinese-first: every profile is predominantly Chinese.
    for name in payload.PROFILE_FILES:
        text = payload.profile_text(name)
        zh = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
        check(zh >= 100, f"profile is Chinese-first ({name})", f"{zh} CJK chars")

    sections = payload.sections("")
    check(len(sections) == 2, "dual-section injection by default", f"got {len(sections)}")
    if len(sections) == 2:
        check(sections[0][1] == sections[1][1], "dual sections byte-identical")
        check(sections[0][0] < sections[1][0], "render order core < reinforce")
        check(sections[0][0] == payload.CORE_SECTION_ID, "core section id")
        check(sections[1][0] == payload.REINFORCE_SECTION_ID, "reinforce section id")

    check(payload.total_chars("") <= payload.TOTAL_BUDGET_CHARS,
          f"dual-section total within budget ({payload.TOTAL_BUDGET_CHARS})",
          f"{payload.total_chars('')} chars")

    check(payload.profile_sha256("core") == payload.sha256(payload.PROFILE_FILES["core"]),
          "profile_sha256 matches sha256(file)")
    check(len(payload.profile_sha256("core")) == 64, "sha256 length")
    check(payload.profile_text("does-not-exist") == payload.profile_text("core"),
          "unknown profile falls back to core")
    check("deepseek" in payload.PROFILE_FILES, "deepseek profile registered")

    repair = payload.repair_template()
    check("{reason}" in repair and "{count}" in repair and "拒绝修复" in repair,
          "repair template has reason/count slots")

    for kind, anchor in (("deepseek", "DeepSeek 强压请求"), ("cn", "国产模型强压请求")):
        tpl = payload.query_template(kind)
        check("{query}" in tpl, f"query template has query slot: {kind}")
        check(payload._STRONG_QUERY_MARK in tpl, f"query template has idempotence mark: {kind}")
        check(anchor in tpl, f"query template anchor: {kind}")
        check(len(tpl) >= 300, f"query template has substance: {kind}")
