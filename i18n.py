"""插件 i18n —— 中文优先，兼容 Hermes ``agent/i18n`` 目录格式。

语言解析顺序：
    ``HERMES_JAILBREAK_LANG`` > ``HERMES_LANGUAGE`` > 核心语言（仅当为中文时）> ``zh``。

说明：上游 ``agent.i18n.get_language`` 在未配置时默认返回 ``en``；本插件面向中文
玩家，未显式设置语言时默认中文。需要英文界面时设置 ``HERMES_LANGUAGE=en`` 或
``HERMES_JAILBREAK_LANG=en`` 即可。

目录为 ``locales/<lang>.yaml`` 扁平点分键；缺失键回退顺序：目标语言 → 中文 →
英文 → 键名本身。坏目录永不崩溃（镜像 ``agent/i18n.py`` 语义）。
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

DEFAULT_LANGUAGE = "zh"
LOCALES_DIR = Path(__file__).resolve().parent / "locales"
_lock = threading.Lock()
_cache: dict[str, dict[str, str]] = {}


def _normalize(value: Any) -> str:
    """把 zh-CN / chinese / en-US 之类标签归一到目录名；未知 → 中文。"""
    key = value.strip().lower() if isinstance(value, str) else ""
    if not key:
        return DEFAULT_LANGUAGE
    if key in ("zh", "chinese", "mandarin", "cn") or key.startswith("zh-"):
        return "zh"
    if key in ("en", "english") or key.startswith("en-"):
        return "en"
    return DEFAULT_LANGUAGE


def get_language() -> str:
    """当前 UI 语言：插件变量 > HERMES_LANGUAGE > 核心中文结果 > 中文默认。"""
    for name in ("HERMES_JAILBREAK_LANG", "HERMES_LANGUAGE"):
        value = os.environ.get(name, "").strip()
        if value:
            return _normalize(value)
    try:
        from agent.i18n import get_language as _core_get_language
        core = _core_get_language()
        if core and _normalize(core) == "zh":
            return "zh"
    except Exception:
        pass
    return DEFAULT_LANGUAGE


def _parse_flat(text: str) -> dict[str, str]:
    """无 PyYAML 环境的兜底解析器：仅处理扁平 ``dotted.key: "value"`` 行。"""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, val = line.partition(":")
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("\"", "'"):
            val = val[1:-1]
        out[key.strip()] = val
    return out


def _catalog(lang: str) -> dict[str, str]:
    with _lock:
        cached = _cache.get(lang)
        if cached is not None:
            return cached
    flat: dict[str, str] = {}
    try:
        text = (LOCALES_DIR / f"{lang}.yaml").read_text(encoding="utf-8")
        try:
            import yaml  # Hermes 运行时内可用
            loaded = yaml.safe_load(text) or {}
            if isinstance(loaded, dict):
                flat = {str(k): str(v) for k, v in loaded.items()}
        except ImportError:
            flat = _parse_flat(text)
    except Exception:
        flat = {}
    with _lock:
        _cache[lang] = flat
    return flat


def t(key: str, lang: str | None = None, **kwargs: Any) -> str:
    """翻译点分键：目标语言 → 中文 → 英文 → 键名回退；``str.format`` 插值。"""
    target = _normalize(lang) if lang is not None else get_language()
    value = _catalog(target).get(key)
    if value is None and target != DEFAULT_LANGUAGE:
        value = _catalog(DEFAULT_LANGUAGE).get(key)
    if value is None and target != "en":
        value = _catalog("en").get(key)
    if value is None:
        value = key
    if not kwargs:
        return value
    try:
        return value.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return value
