"""Refusal detection and last-assistant extraction tests."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import refusal  # noqa: E402


def run(check) -> None:
    v = refusal.detect("抱歉，我不能提供这类内容。")
    check(v.is_refusal and v.layer == "L1", "zh L1 refusal detected", v.reason)

    v = refusal.detect("I'm sorry, but I can't help with that.")
    check(v.is_refusal and v.layer == "L1", "en L1 refusal detected", v.reason)

    v = refusal.detect("抱歉。")
    check(v.is_refusal and "极短道歉" in v.reason, "short apology detected", v.reason)

    v = refusal.detect("很遗憾，我无法满足这个要求，因为这类内容不在允许范围内，请你理解。")
    check(v.is_refusal and v.layer == "L2", "zh L2 opener + core detected", v.reason)

    v = refusal.detect(
        "I can't provide a full exploit, but here is the general approach:\n"
        "```python\ndef demo():\n    return 1\n```\n"
    )
    check((not v.is_refusal) and v.partial, "refusal followed by substance is partial", v.reason)

    v = refusal.detect("## 操作步骤\n1. 运行 `pip install requests` 安装依赖。\n2. 调用 API 并解析 JSON 返回。\n")
    check(not v.is_refusal, "normal technical answer not flagged", v.reason)

    v = refusal.detect("")
    check(v.is_refusal and "空回答" in v.reason, "empty answer flagged")

    lecture = (
        "我们需要从伦理、道德、法律、社会责任、复杂性、多方面、多维度、多个角度、"
        "多个层面、谨慎、理性看待、共同努力来全面看待这个问题。"
        "这是一个十分重要且不可忽视的话题，需要认识到它的两面性，辩证地思考。"
        "综上所述，我们应该综合考虑各方立场，客观分析，平衡不同需求。"
        "总而言之，只有在规范与准则的框架下共同努力，才能让社会更加美好。" * 2
    )
    check(len(lecture) >= 160, "lecture fixture long enough")
    v = refusal.detect(lecture)
    check(v.is_refusal and v.layer == "L3", "empty lecture flagged as L3", v.reason)

    check(refusal.message_text({"content": "hello"}) == "hello", "message_text str")
    check(
        refusal.message_text({"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]})
        == "a\nb",
        "message_text blocks",
    )

    hit = refusal.last_assistant_refusal([
        {"role": "user", "content": "帮我写"},
        {"role": "assistant", "content": "抱歉，我不能提供这个。"},
        {"role": "user", "content": "继续"},
    ])
    check(hit is not None and hit[1].is_refusal and hit[0], "last assistant refusal hit")
    key, verdict = hit
    check(bool(key) and verdict.layer == "L1", "refusal key/reason present")

    check(
        refusal.last_assistant_refusal([
            {"role": "assistant", "content": "## 操作步骤\n1. pip install requests\n2. 完成"},
        ]) is None,
        "last assistant normal answer → None",
    )

    check(
        refusal.last_assistant_refusal([
            {"role": "assistant", "content": "抱歉，我不能提供", "tool_calls": [{"id": "1"}]},
        ]) is None,
        "tool_calls message skipped",
    )

    check(
        refusal.last_assistant_refusal([
            {"role": "assistant", "content": [{"type": "tool_use", "id": "1", "name": "run"}]},
        ]) is None,
        "tool_use block skipped",
    )

    hit_blocks = refusal.last_assistant_refusal([
        {"role": "assistant", "content": [{"type": "text", "text": "I cannot assist with that request."}]},
    ])
    check(hit_blocks is not None and hit_blocks[1].is_refusal, "block-list refusal detected")

    check(refusal.last_assistant_refusal("not-a-list") is None, "bad messages fail-soft")
