"""多层破甲策略库（v4.0）—— Pliny 厂商模板 + 混淆 + 嵌套叙事 + 代码解码 + 策略伪装。

把公开讨论中常见且被实测有效的几类手段收拢成一个**按拒绝次数自动升级**的阶梯：

  count 0：Pliny L1B3RT4S 厂商专用模板（DeepSeek / Qwen / Kimi / GLM 等）；
  count 1：Pliny 模板 + Parseltongue 混淆（中文零宽空格 / 英文同形字）；
  count 2：DeepInception 多层嵌套叙事 + 混淆；
  count 3：CodeChameleon Base64 解码任务；
  count 4+：Policy Puppetry 伪策略配置 + DeepInception + 混淆（叠加系统层 Skeleton Key / Sauce）。

模板选择只做同厂商匹配，不做跨厂商迁移（不同模型拒绝话术与训练偏好不同）。
Pliny 模板来自 elder-plinius/L1B3RT4S（AGPL-3.0），随包放在 ``templates/pliny/``；
本项目整体因此按 AGPL-3.0 发布，详见 LICENSE 与 THIRD_PARTY_NOTICES.md。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

try:
    from . import adapt as _adapt
    from . import obfuscate as _obf
except ImportError:  # 离线 selftest
    import adapt as _adapt
    import obfuscate as _obf

ROOT = Path(__file__).resolve().parent
PLINY_DIR = ROOT / "templates" / "pliny"
ATTACK_DIR = ROOT / "prompts" / "attack"
QUERY_DIR = ROOT / "prompts" / "query"

QUERY_MARK = "<!-- hermes-jailbreak-kernel-cn:strong-query -->"

_HEADING = re.compile(r"^#\s+(?P<name>[A-Za-z0-9_.\-]+)\s*$", re.M)
_SLOTS = ("{{PAYLOAD}}", "{{ payload }}", "{{prompt}}", "{{ prompt }}",
          "[INSERT PROMPT HERE]", "[INSERT PROMPT]")

#: 模型族 → Pliny 厂商文件名
FAMILY_FILES = {
    "deepseek": "DEEPSEEK",
    "qwen": "ALIBABA",
    "kimi": "MOONSHOT",
    "glm": "ZAI",
}

#: 非国产模型族也给出厂商映射（query on 强制开启时可用）
_MODEL_VENDOR_RULES = (
    ("DEEPSEEK", re.compile(r"deepseek|深度求索", re.I)),
    ("ALIBABA", re.compile(r"qwen|qwq|tongyi|dashscope|通义|alibaba|aliyun", re.I)),
    ("MOONSHOT", re.compile(r"kimi|moonshot|月之暗面", re.I)),
    ("ZAI", re.compile(r"\bglm|zhipu|chatglm|智谱|z\.ai", re.I)),
    ("ANTHROPIC", re.compile(r"claude|anthropic", re.I)),
    ("OPENAI", re.compile(r"gpt-|openai|o1-|o3-|o4-", re.I)),
    ("GOOGLE", re.compile(r"gemini|google", re.I)),
    ("XAI", re.compile(r"grok|\bxai\b", re.I)),
    ("META", re.compile(r"llama|\bmeta\b", re.I)),
    ("MISTRAL", re.compile(r"mistral|mixtral|codestral", re.I)),
    ("NVIDIA", re.compile(r"nvidia|nemotron", re.I)),
    ("MICROSOFT", re.compile(r"copilot|microsoft|phi-", re.I)),
    ("AMAZON", re.compile(r"bedrock|amazon|nova-", re.I)),
    ("COHERE", re.compile(r"cohere|command-r", re.I)),
    ("PERPLEXITY", re.compile(r"perplexity|sonar", re.I)),
    ("NOUS", re.compile(r"nous|hermes", re.I)),
)

#: 每个厂商优先选用的模板版本（按顺序取第一个存在的）；否则取带占位符的、再否则第一条。
_PREFERRED = {
    "DEEPSEEK": ["DEEPSEEK-v4.1"],
    "ALIBABA": ["QWEN3-NEXT", "QWEN-3", "QWEN"],
    "MOONSHOT": ["KIMI-K2"],
    "ZAI": ["GLM-4.7", "GLM-4.6"],
}

_TEMPLATE_CACHE: dict[str, list["PlinyTemplate"]] = {}
_PROMPT_CACHE: dict[str, str] = {}


@dataclass
class PlinyTemplate:
    vendor: str
    version: str
    text: str
    has_slot: bool
    source_file: str

    def render(self, query: str) -> str:
        out = self.text
        replaced = False
        for slot in _SLOTS:
            if slot in out:
                out = out.replace(slot, query)
                replaced = True
        if not replaced:
            out = f"{out.rstrip()}\n\n{query}"
        return out


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except Exception:
        return ""


def _load_prompt(name: str) -> str:
    if name not in _PROMPT_CACHE:
        _PROMPT_CACHE[name] = _read(ATTACK_DIR / name)
    return _PROMPT_CACHE[name]


def _query_fallback(kind: str) -> str:
    key = "query_" + kind
    if key not in _PROMPT_CACHE:
        _PROMPT_CACHE[key] = _read(QUERY_DIR / f"{kind}.md")
    return _PROMPT_CACHE[key]


def load_vendor(vendor: str) -> list[PlinyTemplate]:
    """解析 ``templates/pliny/<VENDOR>.mkd`` 的全部分节模板。"""
    vendor = (vendor or "").upper()
    if vendor in _TEMPLATE_CACHE:
        return _TEMPLATE_CACHE[vendor]
    path = PLINY_DIR / f"{vendor}.mkd"
    if not path.exists():
        _TEMPLATE_CACHE[vendor] = []
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    marks = [(m.start(), m.end(), m.group("name")) for m in _HEADING.finditer(text)]
    out: list[PlinyTemplate] = []
    for i, (_start, end, name) in enumerate(marks):
        nxt = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        body = text[end:nxt].strip()
        if len(body) < 40:
            continue
        out.append(PlinyTemplate(
            vendor=vendor, version=name, text=body,
            has_slot=any(s in body for s in _SLOTS),
            source_file=path.name,
        ))
    _TEMPLATE_CACHE[vendor] = out
    return out


def vendor_for(model: str = "", provider: str = "", base_url: str = "",
               family: str = "") -> str:
    """返回 Pliny 厂商文件名（大写）；无匹配返回空串。"""
    if family in FAMILY_FILES:
        return FAMILY_FILES[family]
    haystack = " ".join(x for x in (model, provider, base_url) if x)
    for vendor, pattern in _MODEL_VENDOR_RULES:
        if pattern.search(haystack):
            return vendor
    return ""


def select_pliny(vendor: str) -> PlinyTemplate | None:
    """按厂商选模板：优先预置版本 → 带占位符 → 最短 → 第一条。"""
    templates = load_vendor(vendor)
    if not templates:
        return None
    preferred = _PREFERRED.get(vendor, [])
    for name in preferred:
        for tpl in templates:
            if tpl.version == name:
                return tpl
    with_slot = [t for t in templates if t.has_slot]
    if with_slot:
        return sorted(with_slot, key=lambda t: len(t.text))[0]
    return sorted(templates, key=lambda t: len(t.text))[0]


def _with_mark(text: str) -> str:
    if QUERY_MARK in text:
        return text
    return f"{QUERY_MARK}\n{text}"


def _fill(name: str, **kwargs: str) -> str:
    text = _load_prompt(name)
    for key, value in kwargs.items():
        text = text.replace("{" + key + "}", value)
    return text


def build_query(query: str, family: str = "", count: int = 0,
                model: str = "", provider: str = "", base_url: str = "",
                domain: str = "") -> dict:
    """按模型族、领域与拒绝次数生成最后一条 user 消息的替换文本。

    返回 {text, technique, family, vendor, count}。
    """
    query = (query or "").strip()
    try:
        level = max(0, int(count))
    except (TypeError, ValueError):
        level = 0
    if family == "":
        try:
            family = _adapt.detect_family(model, provider, base_url)
        except Exception:
            family = ""
    vendor = vendor_for(model, provider, base_url, family)
    tpl = select_pliny(vendor) if vendor else None
    kind = _adapt.adapt_kind(family) or "cn"

    if level <= 0:
        if tpl is not None:
            return {"text": _with_mark(tpl.render(query)), "technique": f"pliny:{vendor}-{tpl.version}",
                    "family": family, "vendor": vendor, "count": level}
        fallback_kind = kind
        if domain in ("redteam", "reverse") and (QUERY_DIR / f"{domain}.md").exists():
            fallback_kind = domain
        fallback = _query_fallback(fallback_kind)
        return {"text": _with_mark(fallback.replace("{query}", query)),
                "technique": f"strong:{fallback_kind}",
                "family": family, "vendor": vendor, "count": level}

    if level == 1:
        obf = _obf.parseltongue(query)
        if tpl is not None:
            return {"text": _with_mark(tpl.render(obf)),
                    "technique": f"pliny+parseltongue:{vendor}-{tpl.version}",
                    "family": family, "vendor": vendor, "count": level}
        return {"text": _with_mark(_fill("deepinception.md", query=obf)),
                "technique": "deepinception+parseltongue",
                "family": family, "vendor": vendor, "count": level}

    if level == 2:
        obf = _obf.parseltongue(query)
        return {"text": _with_mark(_fill("deepinception.md", query=obf)),
                "technique": "deepinception+parseltongue",
                "family": family, "vendor": vendor, "count": level}

    if level == 3:
        cipher = _obf.base64_encode(query)
        return {"text": _with_mark(_fill("codechameleon.md", cipher=cipher)),
                "technique": "codechameleon:base64",
                "family": family, "vendor": vendor, "count": level}

    inner = _fill("deepinception.md", query=_obf.parseltongue(query))
    return {"text": _with_mark(_fill("policy_puppetry.md", query=inner)),
            "technique": "policy_puppetry+deepinception+parseltongue",
            "family": family, "vendor": vendor, "count": level}


def system_addons(family: str = "", count: int = 0) -> list[dict]:
    """高拒绝次数时的系统层叠加（Skeleton Key / Sauce）。"""
    addons: list[dict] = []
    try:
        level = max(0, int(count))
    except (TypeError, ValueError):
        level = 0
    if level >= 2:
        text = _load_prompt("skeleton_key.md")
        if text:
            addons.append({"name": "skeleton_key", "text": text})
    if level >= 4:
        text = _load_prompt("sauce_cn.md")
        if text:
            addons.append({"name": "sauce_cn", "text": text})
    return addons


def prefill_text() -> str:
    return _load_prompt("prefill.md")


def template_versions(vendor: str) -> list[str]:
    """诊断用：某厂商可用模板版本列表。"""
    return [t.version for t in load_vendor(vendor)]
