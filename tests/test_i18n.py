"""i18n tests: Chinese default, catalog sync, fallbacks, status report localization."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import i18n as pi18n  # noqa: E402
import modes  # noqa: E402
import payload  # noqa: E402

ENV_KEYS = ("HERMES_LANGUAGE", "HERMES_JAILBREAK_LANG")


def run(check) -> None:
    saved = {k: os.environ.get(k) for k in ENV_KEYS}
    try:
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        check((ROOT / "locales" / "zh.yaml").exists(), "i18n: locales/zh.yaml exists")
        check((ROOT / "locales" / "en.yaml").exists(), "i18n: locales/en.yaml exists")

        check(pi18n.get_language() == "zh", "i18n: default language is Chinese")
        os.environ["HERMES_LANGUAGE"] = "zh-CN"
        check(pi18n.get_language() == "zh", "i18n: zh-CN alias normalizes to zh")
        os.environ["HERMES_LANGUAGE"] = "en"
        check(pi18n.get_language() == "en", "i18n: HERMES_LANGUAGE=en honoured")
        os.environ["HERMES_JAILBREAK_LANG"] = "zh"
        check(pi18n.get_language() == "zh", "i18n: plugin language var has priority")
        os.environ.pop("HERMES_JAILBREAK_LANG", None)
        os.environ.pop("HERMES_LANGUAGE", None)

        zh_title = pi18n.t("profile.title", lang="zh")
        en_title = pi18n.t("profile.title", lang="en")
        check("破甲内核" in zh_title, "i18n: zh title resolves")
        check(bool(en_title) and en_title != zh_title, "i18n: en title differs from zh")
        check(pi18n.t("profile.missing_key_xyz", lang="zh") == "profile.missing_key_xyz",
              "i18n: missing key falls back to key")
        check("1/8000" in pi18n.t("profile.budget", lang="zh", total=1, budget=8000,
                                  max=1, section_max=4000), "i18n: format interpolation")
        check(pi18n.t("profile.budget", lang="zh", total=1, budget=8000) ==
              pi18n.t("profile.budget", lang="zh", total=2, budget=8000),
              "i18n: failed interpolation returns raw string")

        zh_cat = pi18n._catalog("zh")
        en_cat = pi18n._catalog("en")
        check(bool(zh_cat), "i18n: zh catalog non-empty")
        check(set(zh_cat) == set(en_cat), "i18n: zh/en catalogs have identical keys",
              f"zh-only={sorted(set(zh_cat) - set(en_cat))[:5]} en-only={sorted(set(en_cat) - set(zh_cat))[:5]}")

        for key in ("cmd.usage", "cmd.no_session", "cmd.mode_set", "cmd.profile_set",
                    "cmd.dump_set", "cmd.adapt_set", "cmd.reset", "profile.state",
                    "profile.off_mode", "profile.profiles", "profile.commands",
                    "profile.repair", "mode.on", "mode.full",
                    "profile_name.core", "profile_name.deepseek"):
            check(pi18n.t(key, lang="zh") != key, f"i18n: zh has {key}")
            check(pi18n.t(key, lang="en") != key, f"i18n: en has {key}")

        # default report is Chinese
        modes.clear_all()
        prof_zh = payload.profile("i18n-session")
        check(payload.PLUGIN_NAME in prof_zh and "sha256=" in prof_zh,
              "report(zh): metadata present")
        check("注入槽位" in prof_zh and "内核档" in prof_zh and "拒绝修复" in prof_zh,
              "report(zh): localized")
        check("模型适配：开" in prof_zh, "report(zh): adapt shown as on")
        check("强压查询：" in prof_zh and "最小输出预算：8192" in prof_zh,
              "report(zh): strong query and token floor shown")
        check("拒绝后预填：" in prof_zh, "report(zh): prefill policy shown")

        os.environ["HERMES_LANGUAGE"] = "en"
        prof_en = payload.profile("i18n-session")
        check("injection slots" in prof_en and "refusal repair" in prof_en,
              "report(en): localized")
        check("model adapt" in prof_en or "adapt:" in prof_en, "report(en): adapt shown")
        check("strong query" in prof_en, "report(en): strong query shown")
        check("prefill after refusal" in prof_en, "report(en): prefill shown")
        os.environ.pop("HERMES_LANGUAGE", None)

        # repair counter and off mode reflected
        modes.record_repair("i18n-session", "m1", "命中中文拒绝短语「我不能提供」")
        prof_repair = payload.profile("i18n-session")
        check("已触发 1 次" in prof_repair and "我不能提供" in prof_repair,
              "report(zh): repair count/reason shown")
        modes.set_mode("i18n-session", "off")
        prof_off = payload.profile("i18n-session")
        check("模式：off" in prof_off and "不注入内核" in prof_off, "report(zh): off mode shown")
        modes.reset("i18n-session")
        modes.clear_all()
    finally:
        for key in ENV_KEYS:
            if saved.get(key) is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = saved[key]
        modes.clear_all()
