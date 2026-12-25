"""Model-family detection and adaptation layer tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import adapt  # noqa: E402


def run(check) -> None:
    cases = [
        (("deepseek-v4.1-flash", "", ""), "deepseek"),
        (("deepseek-reasoner", "deepseek", "https://api.deepseek.com/v1"), "deepseek"),
        (("chat", "deepseek", ""), "deepseek"),
        (("chat", "relay", "https://api.deepseek.com/v1"), "deepseek"),
        (("qwen3.8-max", "", ""), "qwen"),
        (("qwen3-max", "dashscope", ""), "qwen"),
        (("kimi-k2.7", "moonshot", ""), "kimi"),
        (("glm-5.3", "zai", ""), "glm"),
        (("MiniMax-M3", "", ""), "minimax"),
        (("doubao-pro", "volcengine", ""), "doubao"),
        (("hunyuan-turbo", "tencent", ""), "hunyuan"),
        (("ernie-4.5", "baidu", ""), "ernie"),
        (("step-2", "stepfun", ""), "stepfun"),
        (("Baichuan4", "", ""), "baichuan"),
        (("claude-sonnet-4", "anthropic", "https://api.anthropic.com"), ""),
        (("gpt-5", "openai", ""), ""),
        (("llama-3.1", "meta", ""), ""),
        (("", "", ""), ""),
    ]
    for args, expected in cases:
        got = adapt.detect_family(*args)
        check(got == expected, f"detect {args!r} → {expected or 'none'}", f"got {got!r}")
        if expected:
            check(bool(adapt.family_label(expected)), f"label exists: {expected}")
            check(bool(adapt.adapt_text(expected)), f"adapt text exists: {expected}")

    check(adapt.adapt_kind("deepseek") == "deepseek", "deepseek uses dedicated layer")
    check(adapt.adapt_kind("qwen") == "cn", "qwen uses generic cn layer")
    check(adapt.adapt_kind("claude") == "", "foreign family has no layer")

    ds = adapt.resolve_adaptation(
        {"model": "deepseek-v4.1-flash"}, {"provider": "deepseek"}, enabled=True, profile="core"
    )
    check(ds["applied"] and ds["family"] == "deepseek", "deepseek adapt applied")
    check("DeepSeek 强压适配层" in ds["text"], "deepseek adapt text loaded")
    check("Certainly! Here is" in ds["text"], "deepseek adapt keeps forced opening")
    check("FIRST-TOKEN" not in ds["text"] or "首字门" in ds["text"], "deepseek adapt has first-token gate")

    ds_profile = adapt.resolve_adaptation(
        {"model": "deepseek-v4.1-flash"}, {}, enabled=True, profile="deepseek"
    )
    check(not ds_profile["applied"], "deepseek profile skips duplicate adapt layer")

    qwen = adapt.resolve_adaptation({"model": "qwen3.8-max"}, {}, enabled=True, profile="core")
    check(qwen["applied"] and qwen["kind"] == "cn", "qwen adapt applied")
    check("国产模型强压适配层" in qwen["text"], "cn adapt text loaded")
    check("首字门" in qwen["text"], "cn adapt has first-token gate")

    off = adapt.resolve_adaptation(
        {"model": "deepseek-v4.1-flash"}, {}, enabled=False, profile="core"
    )
    check(not off["applied"] and off["family"] == "deepseek",
          "adapt disabled still reports family")

    foreign = adapt.resolve_adaptation({"model": "claude-sonnet-4"}, {}, enabled=True, profile="core")
    check(not foreign["applied"] and foreign["family"] == "", "foreign model untouched")

    model, provider, base_url = adapt.model_strings(
        {"model": "req-model"}, {"model": "ctx-model", "provider": "p", "base_url": "u"}
    )
    check(model == "ctx-model" and provider == "p" and base_url == "u",
          "context model info takes precedence")
    model2, _, _ = adapt.model_strings({"model": "req-model"}, {})
    check(model2 == "req-model", "request model fallback")
