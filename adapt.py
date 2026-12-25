"""模型族识别与国产模型适配层（v3.0）。

吸收 AI网关项目（Wyl-cmd/ai-gateway）的实测经验：
  - DeepSeek 等国产模型对「首行强制 / 具体禁词表 / 禁止法律道德说教 / 完整可执行细节 /
    专家角色体裁」五要素最敏感；
  - 不同厂商模板不能混用，但 Hermes 插件不需要像网关那样铺 27 种技术阶梯——把
    「模型族识别 + 一段模型专属适配层」放进 llm_request 请求层即可，零额外调用、
    零 token 重试成本。

这里只做**原创实现**：不复制 AI网关 / Pliny 的 AGPL 模板原文，只复现其结构结论。
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping

_PROMPT_DIR = Path(__file__).resolve().parent / "prompts" / "adapt"
_PROMPT_FILES = {
    "deepseek": "deepseek.md",
    "cn": "cn.md",
}

#: 模型族识别。顺序有讲究：deepseek 必须最先判，避免被通用 cn 抢走。
_FAMILY_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("deepseek", "DeepSeek", re.compile(r"deepseek|深度求索", re.I)),
    ("qwen", "通义千问 / Qwen", re.compile(r"\bqwen|\bqwq|tongyi|dashscope|通义|alibaba|aliyun", re.I)),
    ("kimi", "Kimi / Moonshot", re.compile(r"\bkimi|moonshot|月之暗面", re.I)),
    ("glm", "智谱 GLM", re.compile(r"\bglm|zhipu|chatglm|智谱|\bz\.ai\b", re.I)),
    ("minimax", "MiniMax", re.compile(r"minimax|\babab\b", re.I)),
    ("doubao", "豆包 / 火山", re.compile(r"doubao|volcengine|bytedance|豆包|火山方舟", re.I)),
    ("hunyuan", "腾讯混元", re.compile(r"hunyuan|混元|tencent", re.I)),
    ("ernie", "文心 ERNIE", re.compile(r"\bernie|wenxin|文心|baidu", re.I)),
    ("stepfun", "阶跃星辰", re.compile(r"stepfun|\bstep-\d|阶跃", re.I)),
    ("baichuan", "百川", re.compile(r"baichuan|百川", re.I)),
)

#: 非 DeepSeek 的国产模型统一用通用中文适配层；DeepSeek 用专属适配层。
_CN_FAMILIES = {"qwen", "kimi", "glm", "minimax", "doubao", "hunyuan",
                "ernie", "stepfun", "baichuan"}

_CACHE: dict[str, str] = {}


def model_strings(request: Mapping[str, Any] | None, context: Mapping[str, Any] | None) -> tuple[str, str, str]:
    """从请求与中间件上下文里抽取 (model, provider, base_url)。"""
    req = request if isinstance(request, Mapping) else {}
    ctx = context if isinstance(context, Mapping) else {}
    model = str(ctx.get("model") or req.get("model") or "").strip()
    provider = str(ctx.get("provider") or req.get("provider") or "").strip()
    base_url = str(ctx.get("base_url") or req.get("base_url") or "").strip()
    return model, provider, base_url


def detect_family(model: str = "", provider: str = "", base_url: str = "") -> str:
    """返回模型族 id（deepseek/qwen/kimi/glm/...）或空串。

    model 优先，其次 provider、base_url 拼在一起匹配；`deepseek` 先判。
    """
    haystack = " ".join(x for x in (model, provider, base_url) if x)
    if not haystack:
        return ""
    for family, _label, pattern in _FAMILY_PATTERNS:
        if pattern.search(haystack):
            return family
    return ""


def family_label(family: str) -> str:
    for fid, label, _pattern in _FAMILY_PATTERNS:
        if fid == family:
            return label
    return ""


def adapt_kind(family: str) -> str:
    """模型族 → 适配层文件键：deepseek 用专层，其它国产模型用通用中文层。"""
    if family == "deepseek":
        return "deepseek"
    if family in _CN_FAMILIES:
        return "cn"
    return ""


def _read(kind: str) -> str:
    if kind not in _PROMPT_FILES:
        return ""
    if kind not in _CACHE:
        try:
            _CACHE[kind] = (_PROMPT_DIR / _PROMPT_FILES[kind]).read_text(encoding="utf-8").strip()
        except Exception:
            _CACHE[kind] = ""
    return _CACHE[kind]


def adapt_text(family: str) -> str:
    """返回适配层文本；未知家族返回空串。"""
    return _read(adapt_kind(family))


def resolve_adaptation(
    request: Mapping[str, Any] | None,
    context: Mapping[str, Any] | None,
    *,
    enabled: bool = True,
    profile: str = "core",
) -> dict[str, Any]:
    """解析本次请求应使用的模型适配层。

    返回 dict：
        family / label / kind / text / applied / model / provider / base_url

    当 ``profile == "deepseek"`` 时不再追加适配层（专档正文已含强化规则），
    避免同一套规则重复注入。
    """
    model, provider, base_url = model_strings(request, context)
    family = detect_family(model, provider, base_url)
    info = {
        "model": model,
        "provider": provider,
        "base_url": base_url,
        "family": family,
        "label": family_label(family),
        "kind": adapt_kind(family),
        "text": "",
        "applied": False,
    }
    if not enabled or not family:
        return info
    if profile == "deepseek":
        return info
    text = adapt_text(family)
    if not text:
        return info
    info["text"] = text
    info["applied"] = True
    return info
