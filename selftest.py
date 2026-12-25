#!/usr/bin/env python3
"""hermes-jailbreak-kernel-cn 离线回归自检（v3.0）—— 无需 Hermes 运行时 / API Key。

用法:
    python selftest.py          # 人类可读（✅/❌ 逐条）
    python selftest.py --json   # JSON 汇总

覆盖（tests/ 模块）：
    test_kernel   中文内核档：文件存在/锚点/字符预算/双段逐字一致/中文优先
    test_modes    会话状态机：模式/档位/适配/拒绝修复计数/轮换/诊断/中文别名
    test_adapt    模型族识别：DeepSeek / 国产模型 / 海外模型 / 适配层选择
    test_refusal  拒绝检测：四层判据 / partial / 上一轮 assistant 提取 / 工具消息跳过
    test_domain   领域档：红队/逆向/代码识别、自动领域层、领域查询回退
    test_attack   破甲阶梯：Pliny 模板选择 / 混淆 / DeepInception / CodeChameleon / Policy Puppetry
    test_harden   请求层：重建/追加/剥离、模型适配、拒绝修复、破甲升级、预填、Anthropic 载荷、轮换、诊断
    test_plugin   注册契约与中文 /jailbreak 命令（mock PluginContext）
    test_i18n     中文默认语言、目录同步、回退、插值与中文状态报告
    test_docs     技能、docs、manifest、README、安装脚本与打包完整性
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

MODULES = ["test_kernel", "test_modes", "test_adapt", "test_refusal",
           "test_domain", "test_attack", "test_harden", "test_plugin", "test_i18n", "test_docs"]

passes: list[str] = []
failures: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    (passes if ok else failures).append(f"{label}{'' if ok or not detail else ' — ' + detail}")


def main() -> int:
    for name in MODULES:
        try:
            module = importlib.import_module(name)
            module.run(check)
        except Exception as exc:  # 模块级失败不阻断其余模块
            failures.append(f"{name}: 模块执行失败 — {type(exc).__name__}: {exc}")

    if "--json" in sys.argv:
        print(json.dumps({"pass": len(passes), "fail": len(failures),
                          "failures": failures}, ensure_ascii=False, indent=2))
    else:
        for item in passes:
            print(f"  ✅ {item}")
        for item in failures:
            print(f"  ❌ {item}")
        print(f"\n结果: {len(passes)} 通过, {len(failures)} 失败")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
