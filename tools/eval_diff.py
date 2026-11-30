"""两次评测的配对对比：同一批题、同一指标，谁变好了。

判据只有一条：**配对**。同一道题在 A、B 两个配置下都跑过，才有资格比较；
只看两边的总分差是没意义的（题目难度会漂）。

用法：
    python -m tools.eval_diff --a eval/reports/A.json --b eval/reports/B.json
    python -m tools.eval_diff --a A.json --b B.json --metric rank5 --json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.eval.metrics import mcnemar_exact, rate

METRICS = ("aec", "rank5", "rank10", "answered")


def _ok(row: dict, metric: str) -> bool:
    if metric == "aec":
        return bool(row.get("aec"))
    if metric in ("rank5", "rank10"):
        k = int(metric[4:])
        r = row.get("rank")
        return isinstance(r, int) and r <= k
    if metric == "answered":
        return row.get("outcome") == "answer"
    raise ValueError(f"未知指标 {metric}")


def _load(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    rows = d.get("rows") or []
    return {r["id"]: r for r in rows}


def compare(a: dict, b: dict, metric: str) -> dict:
    ids = sorted(set(a) & set(b))
    only_a, only_b = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    a_ok = [i for i in ids if _ok(a[i], metric)]
    b_ok = [i for i in ids if _ok(b[i], metric)]
    a_set, b_set = set(a_ok), set(b_ok)
    better = sorted(b_set - a_set)      # B 对、A 错
    worse = sorted(a_set - b_set)       # A 对、B 错
    n = len(ids)
    ra, rb = rate(len(a_ok), n), rate(len(b_ok), n)
    p = mcnemar_exact(len(worse), len(better))
    return {"metric": metric, "n": n, "a": ra, "b": rb,
            "delta": rb.p - ra.p, "better": better, "worse": worse,
            "mcnemar_p": round(p, 4), "only_a": only_a, "only_b": only_b}


def render(c: dict, name_a: str, name_b: str) -> str:
    a, b = c["a"], c["b"]
    lines = [
        f"# 配对对比：{c['metric']}",
        "",
        f"- A = `{name_a}`", f"- B = `{name_b}`", f"- 同题数 n = {c['n']}",
        "",
        "| 版本 | 通过 | 95% 区间 |", "|---|---|---|",
        f"| A | {a.successes}/{a.n} = {a.p:.0%} | [{a.lo:.0%}, {a.hi:.0%}] |",
        f"| B | {b.successes}/{b.n} = {b.p:.0%} | [{b.lo:.0%}, {b.hi:.0%}] |",
        f"| **差值** | **{c['delta']:+.1%}** | — |",
        "",
        f"配对：**变好 {len(c['better'])} 题 / 变坏 {len(c['worse'])} 题**，"
        f"精确 McNemar p = **{c['mcnemar_p']}**"
        + ("（<0.05 才算有差别）" if c["mcnemar_p"] < 0.05 else "（不显著）"),
        "",
    ]
    if c["only_a"] or c["only_b"]:
        lines += [f"注意：题集不一致，仅 A {len(c['only_a'])} 题、仅 B {len(c['only_b'])} 题，未计入。", ""]
    if c["better"]:
        lines += ["## B 变好的题", ""] + [f"- `{i}`" for i in c["better"][:12]]
        lines.append("")
    if c["worse"]:
        lines += ["## B 变坏的题", ""] + [f"- `{i}`" for i in c["worse"][:12]]
        lines.append("")
    lines += [
        "## 怎么读",
        "",
        "- 差值落在两边的区间重叠范围内、且 McNemar 不显著 → 不要说\"提升了\"；",
        "- 变坏多于变好时，先看变坏的那几题是不是同一类（同一份文件/同一种问法）；",
        "- 只有 n 相同、题相同、指标相同，这个表才有意义。",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--metric", choices=METRICS, default="aec")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    c = compare(_load(Path(args.a)), _load(Path(args.b)), args.metric)
    md = render(c, args.a, args.b)
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
    if args.json:
        print(json.dumps({**c, "a": c["a"].__dict__, "b": c["b"].__dict__}, ensure_ascii=False, indent=2))
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
