"""评测套件注册表：一个地方说清"有哪些套件、要什么、怎么调"。

设计约束（见 docs/EVAL-AUTOMATION.md）：
  * 套件之间只共享文件，不共享进程——重排模型多线程会 segfault；
  * 每个套件是"可单独跑、可单独失败"的，退出码即结论；
  * 需要语料的套件在无语料机器上标 skipped，而不是失败。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Suite:
    name: str
    module: str
    args: tuple[str, ...] = ()
    needs_corpus: bool = True
    kind: str = "report"  # report | json_stdout | artifact | check
    note: str = ""


SUITES: dict[str, Suite] = {
    "judge": Suite("judge", "tools.eval_judge", ("--gate",), needs_corpus=False,
                   kind="json_stdout", note="判定 30 条用例 + 红线"),
    "behavior": Suite("behavior", "tools.eval_behavior", ("--json",), needs_corpus=True,
                      kind="json_stdout", note="6 条终态断言"),
    "freeze": Suite("freeze", "tools.eval_freeze", ("--check-latest",), needs_corpus=False,
                    kind="check", note="报告是否符合冻结口径"),
    "smoke": Suite("smoke", "tools.evalkit.run", ("--suite", "smoke"), needs_corpus=True,
                   kind="report", note="10 题冒烟"),
    # 单线程：重排/embedding 在多线程首次加载时会死锁甚至 SIGSEGV（实测 3 小时无进展）。
    "full": Suite("full", "tools.evalkit.run", ("--suite", "full", "--workers", "1"),
                  needs_corpus=True, kind="report", note="三个 split 全量（单线程）"),
    "memory": Suite("memory", "tools.eval_memory", ("--json",), needs_corpus=True,
                    kind="json_stdout", note="记忆继承 / 改口 / 泄漏"),
    "citation": Suite("citation", "tools.eval_citation", ("--sample", "50"), needs_corpus=True,
                      kind="artifact", note="引用抽样（产出待人工标注的 CSV）"),
}

# 套件集合：pr 要快、只读、能拦红线；nightly 才跑重活。
SUITE_SETS: dict[str, list[str]] = {
    "pr": ["judge", "behavior", "smoke", "freeze"],
    "nightly": ["judge", "behavior", "full", "memory", "citation", "freeze"],
    "all": list(SUITES),
}

# 受模型随机性影响、做 pass^k 有意义的套件
TRIAL_SUITES = {"smoke", "full"}


def resolve(only: str | None = None, skip: str | None = None, set_name: str = "pr") -> list[Suite]:
    names = SUITE_SETS.get(set_name, SUITE_SETS["pr"])
    if only:
        names = [n.strip() for n in only.split(",") if n.strip()]
    skip_set = {n.strip() for n in (skip or "").split(",") if n.strip()}
    unknown = [n for n in names if n not in SUITES]
    if unknown:
        raise SystemExit(f"未知套件：{unknown}；可选 {sorted(SUITES)}")
    return [SUITES[n] for n in names if n not in skip_set]
