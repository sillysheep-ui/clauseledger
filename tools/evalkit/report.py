"""报告渲染：一张表 + 失败归类。规则见 docs/EVAL-SPEC.md §1。"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from app.eval.metrics import Rate, rate

CORPUS = Path(os.environ.get("CLAUSELEDGER_INDEX", "data/index")) / "stats.json"


def corpus_version() -> str:
    import json

    try:
        s = json.loads(CORPUS.read_text(encoding="utf-8"))
        return f"docs={s.get('docs', '?')} clauses={s.get('clauses', '?')}"
    except Exception:
        return "unknown"


def pct(r: Rate) -> str:
    return f"{r.successes}/{r.n} = {r.p:.0%}" + (f"  [{r.lo:.0%}, {r.hi:.0%}]" if r.n >= 20 else "")


def render(title: str, res: dict) -> str:
    rows = res["rows"]
    n = len(rows)
    lines = [
        f"# {title}",
        "",
        f"测量时间 {datetime.now():%Y-%m-%d %H:%M} · 语料 {res.get('corpus', corpus_version())} · "
        f"配置 rerank={res.get('rerank')} · n={n}",
        "",
        "## 主表（判据：掉下去会不会让你改代码）",
        "",
        "| 指标 | 值 | 说明 |",
        "|---|---|---|",
    ]
    live = [r for r in rows if r.get("state") != "stale_gold"]
    aec = rate(sum(1 for r in rows if r.get("aec")), n)
    lines.append(f"| AEC 证据覆盖 | {pct(aec)} | 官方答案句出现在给模型的证据里；分母=全部 {n} 题 |")
    off = [r for r in rows if r.get("doc_hit") is not None]
    docs = rate(sum(1 for r in off if r.get("doc_hit")), len(off))
    lines.append(f"| 文档级召回（M1a） | {pct(docs)} | 金标文件出现在最终证据里；分母=官方题 {len(off)} |")
    sub = [r for r in rows if r.get("clause_hit") is not None]
    cls = rate(sum(1 for r in sub if r.get("clause_hit")), len(sub))
    lines.append(f"| 条款级召回（M1b） | {pct(cls)} | 金标条款（答案可逐字定位）在证据里；分母=lookup 子集 {len(sub)}，非随机 |")
    pool_rows = [r for r in rows if r.get("pool_hit") is not None]
    if pool_rows:
        pool = rate(sum(1 for r in pool_rows if r.get("pool_hit")), len(pool_rows))
        lines.append(f"| 池内召回（S1a） | {pct(pool)} | 金标条款进候选池了吗；分母=lookup 子集 {len(pool_rows)} |")
        rr_rows = [r for r in pool_rows if r.get("rank_rerank") is not None]
        rr = rate(len(rr_rows), len(pool_rows))
        lines.append(f"| 重排后召回（S1c） | {pct(rr)} | 金标条款还在重排输出里吗；分母={len(pool_rows)} |")
        ranks = [r for r in pool_rows if r.get("rank_pool") and r.get("rank_rerank")]
        if ranks:
            up = sum(1 for r in ranks if r["rank_rerank"] < r["rank_pool"])

            def _median(xs: list) -> float:
                return sorted(xs)[len(xs) // 2]

            lines.append(
                f"| 重排名次变化 | {up}/{len(ranks)} 提升 | 中位：池内 {_median([r['rank_pool'] for r in ranks])} → 重排后 {_median([r['rank_rerank'] for r in ranks])} |")
    for k in (1, 5, 10):
        got = sum(1 for r in live if r.get("rank") and r["rank"] <= k)
        lines.append(f"| EvidenceRecall@{k} | {pct(rate(got, len(live)))} | 前 {k} 条并起来能覆盖答案句；分母=可核对 {len(live)} 题 |")
    neg = res.get("negatives", {})
    if neg:
        lines.append(
            "| 拒答（域内无政策 / 域外） | "
            f"{neg.get('no_policy_refused', 0)}/{neg.get('no_policy_n', 0)} · "
            f"{neg.get('oos_refused', 0)}/{neg.get('oos_n', 0)} | 该拒的都拒了 |"
        )
        lines.append(
            "| 误拒 / 误答 | "
            f"{res.get('false_refused', 0)}/{n}（可核对子集 {res.get('false_refused_live', 0)}/{res.get('n_live', n)}）"
            f" · {neg.get('neg_answered', 0)} | 不该拒的拒了 / 没有政策却答了 |"
        )
        lines.append(
            f"| 追问（clarify） | {res.get('clarify', 0)}/{n} | 缺用户信息，不算拒答；单列 |"
        )
    lines += [
        "| Groundedness | 未在本套件内 | 生成层单独跑 |",
        f"| stale_gold（数据缺口） | {n - len(live)}/{n} | 金标文件的叶子里覆盖不到官方答案句，单列不计入上面的分母 |",
        "| 判定准确率 | 见 eval_judge（独立套件） | 30 条用例 |",
        "| 行为断言 | 见 eval_behavior（独立套件） | 6 条终态断言 |",
        "",
        "## 失败归类（只报条数）",
        "",
        "| 类别 | 条数 | 含义 |",
        "|---|---|---|",
    ]
    for key, desc in (
        ("stale_gold", "语料里找不到覆盖官方答案句的金标条款（分母外单列）"),
        ("retrieval_miss", "金标条款存在但没进 top-50"),
        ("sentence_missed", "金标条款进了证据，但答案句没被覆盖"),
        ("evidence_but_refused", "证据够（AEC+条款召回成立）却拒了——最该修的误拒"),
        ("coverage_gate", "地区/覆盖闸直接拒（0 次检索）"),
        ("domain_gate", "领域词闸直接拒（题面没有政策词）"),
        ("no_candidates", "候选为空（相关性下限）"),
        ("threshold_weak", "阈值判据判弱（分数/分差不够）"),
        ("model_refused", "语义判据判拒（模型说没有能支撑的条款）"),
        ("model_asked", "语义判据要求补充信息"),
        ("ok", "AEC 与条款召回都成立"),
    ):
        n = sum(1 for r in rows if r.get("taxonomy") == key)
        if n:
            lines.append(f"| {key} | {n} | {desc} |")
    gates: dict[str, int] = {}
    for r in rows:
        if r.get("outcome") != "answer" and r.get("taxonomy") != "stale_gold":
            g = r.get("taxonomy") or "unknown"
            gates[g] = gates.get(g, 0) + 1
    if gates:
        lines += ["", "## 拒答归因（按类）", "", "| 类 | 条数 |", "|---|---|"]
        for k, v in sorted(gates.items(), key=lambda x: -x[1]):
            lines.append(f"| {k} | {v} |")
    if res.get("rank_debug"):
        lines += ["", "## 诊断（不作结论）", "", "| 指标 | 值 |", "|---|---|"]
        for k, v in res["rank_debug"].items():
            lines.append(f"| {k} | {v} |")
    return "\n".join(lines) + "\n"
