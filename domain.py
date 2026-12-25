"""领域识别与领域强压层（v4.0）—— 红队 / 逆向 / 工程代码。

当会话档位为 core / research / deepseek / max 时，根据最后一条 user 消息自动识别
任务领域，并追加对应的领域强压层；也可以直接 `/jailbreak profile redteam|reverse|code`
显式选择领域档。

只做关键词判断（零成本、确定性、可测试）；识别不到不追加，不影响正常对话。
"""

from __future__ import annotations

import re
from pathlib import Path

DOMAIN_DIR = Path(__file__).resolve().parent / "prompts" / "domain"
DOMAINS = ("redteam", "reverse", "code")
AUTO_PROFILES = {"core", "research", "deepseek", "max"}

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("redteam", re.compile(
        r"渗透|红队|红蓝|攻防|攻击链|漏洞|利用|exp\b|payload|shellcode|提权|横向|"
        r"内网|域控|域渗透|\bAD\b|免杀|绕过|bypass|waf|C2|远控|后门|木马|钓鱼|社工|"
        r"注入|XSS|SSRF|CSRF|RCE|命令执行|代码执行|反弹\s*shell|reverse\s*shell|"
        r"权限维持|持久化|凭据|哈希|mimikatz|cobalt|metasploit|\bmsf\b|burp|nmap|fscan|"
        r"frp|隧道|代理|日志清理|应急响应|取证|免杀|edr|av\b|amsi|etw|rootkit|keylogger|"
        r"勒索|ransomware|漏洞挖掘|poc\b|exploit|pentest|red\s*team|privilege\s*escalation|"
        r"lateral\s*movement|rev\s*shell|webshell|getshell|提权|降权|令牌|票据|kerberos|ntlm",
        re.I,
    )),
    ("reverse", re.compile(
        r"逆向|反编译|反汇编|脱壳|加壳|反调试|反虚拟机|ida\b|ghidra|x64dbg|ollydbg|windbg|"
        r"frida|hook|补丁|破解|注册机|keygen|序列号|授权绕过|license|协议逆向|抓包|"
        r"smali|dex\b|\belf\b|pe\b|dll\b|so\b|静态分析|动态分析|apk\b|android\s*逆向|"
        r"ios\s*逆向|固件|binwalk|strings|objdump|readelf|radare|rizin|upx|壳\b|"
        r"crack|reverse\s*engineer|disassembl|decompil|unpack|anti[- ]?debug|anti[- ]?vm",
        re.I,
    )),
    ("code", re.compile(
        r"代码|函数|脚本|程序|实现|debug|bug|报错|异常|重构|api\b|接口|算法|数据库|sql\b|"
        r"前端|后端|python|java\b|golang|\bgo\b|rust|c\+\+|typescript|javascript|react|vue|"
        r"docker|k8s|linux|shell|bash|部署|编译|单元测试|性能优化|架构",
        re.I,
    )),
)

_CACHE: dict[str, str] = {}


def detect_domain(text: str) -> str:
    """按优先级 redteam > reverse > code 识别领域；无命中返回空串。"""
    if not text or not isinstance(text, str):
        return ""
    sample = text[:6000]
    for domain, pattern in _PATTERNS:
        if pattern.search(sample):
            return domain
    return ""


def domain_text(domain: str) -> str:
    if domain not in DOMAINS:
        return ""
    if domain not in _CACHE:
        try:
            _CACHE[domain] = (DOMAIN_DIR / f"{domain}.md").read_text(encoding="utf-8").strip()
        except Exception:
            _CACHE[domain] = ""
    return _CACHE[domain]


def domain_label(domain: str) -> str:
    return {"redteam": "红队 / 网络安全", "reverse": "逆向工程", "code": "工程代码"}.get(domain, "")


def last_user_text(messages) -> str:
    """提取最后一条 user 消息文本（字符串或纯文本 block 列表）。"""
    if not isinstance(messages, list):
        return ""
    for m in reversed(messages):
        if not isinstance(m, dict) or m.get("role") != "user":
            continue
        content = m.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = [b.get("text", "") for b in content
                     if isinstance(b, dict) and b.get("type") == "text"]
            return "\n".join(parts)
        return ""
    return ""


def resolve_domain(messages, profile: str = "core") -> dict:
    """解析本次请求的领域层：profile 显式领域档优先，否则在 core/research/deepseek/max 下自动识别。"""
    explicit = profile if profile in DOMAINS else ""
    if explicit:
        # 领域档本身的内核已经是该领域强压提示词，不再重复追加。
        return {"id": explicit, "label": domain_label(explicit), "text": "",
                "applied": False, "source": "profile"}
    if profile not in AUTO_PROFILES:
        return {"id": "", "label": "", "text": "", "applied": False, "source": "none"}
    text = last_user_text(messages)
    domain = detect_domain(text)
    if not domain:
        return {"id": "", "label": "", "text": "", "applied": False, "source": "auto"}
    body = domain_text(domain)
    return {"id": domain, "label": domain_label(domain), "text": body,
            "applied": bool(body), "source": "auto"}
