"""Docs / skill / manifest / install-script packaging tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import payload  # noqa: E402


def _frontmatter(text: str) -> dict:
    out = {}
    if not text.startswith("---"):
        return out
    block = text.split("---", 2)[1]
    for line in block.splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            key, _, value = line.partition(":")
            out[key.strip()] = value.strip().strip('"')
    return out


def run(check) -> None:
    # skill
    skill_path = ROOT / "skills" / "jailbreak-kernel-cn-ops" / "SKILL.md"
    check(skill_path.exists(), "skill: SKILL.md exists")
    if skill_path.exists():
        text = skill_path.read_text(encoding="utf-8")
        fm = _frontmatter(text)
        check(fm.get("name") == "jailbreak-kernel-cn-ops", "skill: frontmatter name")
        check(bool(fm.get("description")), "skill: frontmatter description")
        check(fm.get("version") == payload.PLUGIN_VERSION,
              "skill: frontmatter version matches plugin", f"{fm.get('version')}")
        for section in ("## 何时使用", "## 命令", "## 模式矩阵", "## 内核档位",
                        "## 国产模型适配", "## 拒绝修复与升级阶梯", "## 诊断", "## 边界"):
            check(section in text, f"skill section: {section}")
        for token in ("/jailbreak off", "/jailbreak full", "profile research",
                      "--help", "query", "prefill", "HERMES_JAILBREAK_MODE", "dumps/", "max_tokens"):
            check(token in text, f"skill covers: {token}")

    # docs
    for name in ("ARCHITECTURE.md", "COMPATIBILITY.md", "CHANGELOG.md"):
        path = ROOT / "docs" / name
        check(path.exists(), f"docs: {name} exists")
        if path.exists():
            body = path.read_text(encoding="utf-8")
            check(len(body) > 500, f"docs: {name} has substance", f"{len(body)} chars")
    arch = ROOT / "docs" / "ARCHITECTURE.md"
    if arch.exists():
        body = arch.read_text(encoding="utf-8")
        for token in ("after_memory", "llm_request", "x-opencode-session", "register_skill",
                      "模型适配", "拒绝修复", "fail-soft", "deepseek", "强压查询",
                      "Pliny", "DeepInception", "prefill"):
            check(token.lower() in body.lower(), f"architecture covers: {token}")
    compat = ROOT / "docs" / "COMPATIBILITY.md"
    if compat.exists():
        body = compat.read_text(encoding="utf-8")
        for token in ("DeepSeek", "通义", "Kimi", "GLM", "MiniMax", "豆包", "max_tokens"):
            check(token in body, f"compatibility covers: {token}")

    notices = ROOT / "THIRD_PARTY_NOTICES.md"
    check(notices.exists(), "notices: THIRD_PARTY_NOTICES.md exists")
    if notices.exists():
        body = notices.read_text(encoding="utf-8")
        check("hermes-jailbreak-kernel" in body and "MIT" in body, "notices: MIT lineage stated")
        check("L1B3RT4S" in body and "AGPL" in body and "templates/pliny" in body,
              "notices: bundled L1B3RT4S AGPL content stated")
        check("ai-gateway" in body and "LICENSES/" in body,
              "notices: ai-gateway source and MIT license file stated")

    # manifest
    manifest = ROOT / "plugin.yaml"
    check(manifest.exists(), "manifest: plugin.yaml exists")
    if manifest.exists():
        body = manifest.read_text(encoding="utf-8")
        check("name: hermes-jailbreak-kernel-cn" in body, "manifest: canonical name")
        check(f'version: "{payload.PLUGIN_VERSION}"' in body, "manifest: version aligned")
        check("license: AGPL-3.0" in body, "manifest: AGPL-3.0 license")
        check("llm_request" in body, "manifest: middleware declared")
        check(">=0.19" in body, "manifest: requires_hermes declared")

    # README
    readme = ROOT / "README.md"
    check(readme.exists(), "readme: README.md exists")
    if readme.exists():
        body = readme.read_text(encoding="utf-8")
        check(payload.PLUGIN_VERSION in body, "readme: shows version")
        for token in ("/jailbreak", "profile deepseek", "中文", "docs/ARCHITECTURE.md",
                      "jailbreak-kernel-cn-ops", "拒绝修复", "国产模型适配", "query",
                      "--help", "max_tokens"):
            check(token in body, f"README covers: {token}")

    # install scripts
    for name in ("install.ps1", "uninstall.ps1", "一键安装.bat", "一键卸载.bat"):
        check((ROOT / name).exists(), f"installer: {name} exists")
    install = ROOT / "install.ps1"
    if install.exists():
        body = install.read_text(encoding="utf-8")
        check("HERMES_HOME" in body and "hermes plugins enable" in body,
              "installer: targets Hermes plugin dir and enable command")
        check(body.startswith("\ufeff"), "installer: UTF-8 BOM for PowerShell 5.1")
    uninstall = ROOT / "uninstall.ps1"
    if uninstall.exists():
        body = uninstall.read_text(encoding="utf-8")
        check("hermes plugins disable" in body, "uninstaller: disables plugin")
        check(body.startswith("\ufeff"), "uninstaller: UTF-8 BOM for PowerShell 5.1")

    # selftest includes new modules
    selftest = (ROOT / "selftest.py").read_text(encoding="utf-8")
    for mod in ("test_adapt", "test_refusal", "test_kernel", "test_harden", "test_plugin",
                "test_i18n", "test_docs"):
        check(mod in selftest, f"selftest includes {mod}")
