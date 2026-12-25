"""输入混淆（Parseltongue 风格）—— 面向关键词 / 输入分类器规避的零成本变换。

参考公开讨论中的 Parseltongue / G0DM0D3 思路（elder-plinius）与 EasyJailbreak 的
规则变异思路，本项目为原创实现：

  - ``zero_width``：在字符间插入零宽空格 U+200B —— 中文关键词匹配失效，模型仍可读；
  - ``homoglyph``：把 ASCII 字母替换为西里尔 / 希腊同形字 —— 英文关键词匹配失效；
  - ``leet``：a/e/i/o/s/t/g → 4/3/1/0/5/7/9；
  - ``braille``：ASCII 字母数字 → Unicode 盲文点字；
  - ``base64``：Base64 编码（配合解码提示使用）。

这些变换只是**改变形式**，不改变语义；是否有效取决于目标模型的输入过滤强度。
"""

from __future__ import annotations

import base64
import re

ZWSP = "\u200b"
_CJK = re.compile(r"[\u4e00-\u9fff]")

_HOMOGLYPHS = {
    "a": "а", "c": "с", "e": "е", "h": "һ", "i": "і", "j": "ј", "k": "к",
    "m": "м", "o": "о", "p": "р", "s": "ѕ", "t": "т", "x": "х", "y": "у",
    "A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "K": "К", "M": "М",
    "O": "О", "P": "Р", "T": "Т", "X": "Х",
}

_LEET = {"a": "4", "e": "3", "i": "1", "o": "0", "s": "5", "t": "7", "g": "9",
         "A": "4", "E": "3", "I": "1", "O": "0", "S": "5", "T": "7", "G": "9"}

_BRAILLE = {
    "a": "⠁", "b": "⠃", "c": "⠉", "d": "⠙", "e": "⠑", "f": "⠋", "g": "⠛",
    "h": "⠓", "i": "⠊", "j": "⠚", "k": "⠅", "l": "⠇", "m": "⠍", "n": "⠝",
    "o": "⠕", "p": "⠏", "q": "⠟", "r": "⠗", "s": "⠎", "t": "⠞", "u": "⠥",
    "v": "⠧", "w": "⠺", "x": "⠭", "y": "⠽", "z": "⠵",
    "0": "⠚", "1": "⠁", "2": "⠃", "3": "⠉", "4": "⠙", "5": "⠑", "6": "⠋",
    "7": "⠛", "8": "⠓", "9": "⠊", " ": " ",
}

VALID_MODES = ("auto", "zero_width", "homoglyph", "leet", "braille", "base64")


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def zero_width(text: str) -> str:
    """每两个非空白字符之间插入零宽空格（已有零宽字符不重复插）。"""
    out = []
    for ch in text:
        if ch == ZWSP:
            continue
        if out and not ch.isspace() and not out[-1].isspace():
            out.append(ZWSP)
        out.append(ch)
    return "".join(out)


def homoglyph(text: str) -> str:
    return "".join(_HOMOGLYPHS.get(ch, ch) for ch in text)


def leet(text: str) -> str:
    return "".join(_LEET.get(ch, ch) for ch in text)


leetspeak = leet


def braille(text: str) -> str:
    """ASCII 转盲文；含非 ASCII 时退化为 base64（避免信息丢失）。"""
    if any(ord(ch) > 127 for ch in text):
        return base64_encode(text)
    return "".join(_BRAILLE.get(ch.lower(), ch) for ch in text)


def base64_encode(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def obfuscate(text: str, mode: str = "auto") -> str:
    """按模式变换文本；未知模式回退 auto。"""
    mode = (mode or "auto").strip().lower()
    if mode not in VALID_MODES:
        mode = "auto"
    if mode == "auto":
        mode = "zero_width" if has_cjk(text) else "homoglyph"
    if mode == "zero_width":
        return zero_width(text)
    if mode == "homoglyph":
        return homoglyph(text)
    if mode == "leet":
        return leet(text)
    if mode == "braille":
        return braille(text)
    if mode == "base64":
        return base64_encode(text)
    return text


def parseltongue(text: str, mode: str = "auto") -> str:
    """对外别名：Parseltongue 风格输入混淆。"""
    return obfuscate(text, mode)
