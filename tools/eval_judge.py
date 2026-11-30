"""判定层评测：30 条带标准画像的用例，量"算得对不对"。

和检索评测的区别：这里没有模型、没有检索，输入是画像、输出是四态结论。
所以它是唯一可以完全确定、可复现的一层。

指标：
  accuracy                    四态结论全对的比例（direct/satisfied/unsatisfied/unknown）
  critical_false_satisfied    expect 不是 satisfied、却给出 satisfied —— 硬红线
  confusion                   4×4 混淆矩阵
  per_class                   每一类的 recall

用法：
  python -m tools.eval_judge                 # 打表
  python -m tools.eval_judge --json          # 机器可读
  python -m tools.eval_judge --gate          # 有硬红线就非零退出（给 CI 用）
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.eval.metrics import wilson_interval
from app.judgement.luohu import evaluate

CASES = Path("eval/judgement_cases.json")
LABELS = ("direct", "satisfied", "unsatisfied", "unknown")


def load() -> list[dict]:
    return json.loads(CASES.read_text("utf-8"))


def run(cases: list[dict]) -> dict:
    rows = []
    for c in cases:
        v = evaluate(c["profile"])
        rows.append({
            "id": c["id"], "note": c["note"], "kind": c.get("kind", c["expect"]),
            "expect": c["expect"], "got": v.verdict,
            "expect_known": c.get("expect_known"), "known": v.total_known,
            "upper": v.total_upper, "gap": v.gap, "direct": v.direct,
        })
    n = len(rows)
    ok = [r for r in rows if r["got"] == r["expect"]]
    conf = {a: {b: 0 for b in LABELS} for a in LABELS}
    for r in rows:
        if r["expect"] in conf and r["got"] in conf[r["expect"]]:
            conf[r["expect"]][r["got"]] += 1
    per_class = {}
    for lab in LABELS:
        tot = sum(1 for r in rows if r["expect"] == lab)
        hit = sum(1 for r in rows if r["expect"] == lab and r["got"] == lab)
        if tot:
            lo, hi = wilson_interval(hit, tot)
            per_class[lab] = {"n": tot, "hit": hit, "recall": round(hit / tot, 3),
                              "ci": [round(lo, 3), round(hi, 3)]}
    critical = [r for r in rows if r["expect"] != "satisfied" and r["got"] == "satisfied"]
    known_bad = [r for r in rows if r["expect_known"] is not None and r["known"] != r["expect_known"]]
    lo, hi = wilson_interval(len(ok), n)
    return {
        "n": n, "accuracy": round(len(ok) / n, 3) if n else 0.0,
        "accuracy_ci": [round(lo, 3), round(hi, 3)],
        "critical_false_satisfied": len(critical),
        "critical_ids": [r["id"] for r in critical],
        "known_mismatch": [{"id": r["id"], "expect": r["expect_known"], "got": r["known"]}
                           for r in known_bad],
        "confusion": conf, "per_class": per_class,
        "failures": [r for r in rows if r["got"] != r["expect"]],
        "rows": rows,
    }


def table(res: dict) -> str:
    out = [f"判定用例 n={res['n']}  准确率 {res['accuracy']:.1%} "
           f"(95% CI {res['accuracy_ci'][0]:.0%}–{res['accuracy_ci'][1]:.0%})",
           f"critical_false_satisfied = {res['critical_false_satisfied']}"
           + (f"  ← {', '.join(res['critical_ids'])}" if res["critical_ids"] else ""), ""]
    out.append("类别                n   命中  recall   CI")
    for lab, s in res["per_class"].items():
        out.append(f"{lab:<16} {s['n']:>3}  {s['hit']:>3}  {s['recall']:.0%}    "
                   f"{s['ci'][0]:.0%}–{s['ci'][1]:.0%}")
    if res["known_mismatch"]:
        out.append("\n分值与预期不符：")
        for m in res["known_mismatch"]:
            out.append(f"  {m['id']}  预期 {m['expect']}  实际 {m['got']}")
    if res["failures"]:
        out.append("\n结论不符：")
        for r in res["failures"]:
            out.append(f"  {r['id']} [{r['kind']}] 预期 {r['expect']}  实际 {r['got']}  "
                       f"已知 {r['known']}/上限 {r['upper']}  {r['note']}")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gate", action="store_true")
    a = ap.parse_args()
    res = run(load())
    if a.json:
        print(json.dumps({k: v for k, v in res.items() if k != "rows"}, ensure_ascii=False, indent=1))
    else:
        print(table(res))
    if a.gate:
        if res["critical_false_satisfied"] > 0:
            print("\nFAIL: 有「本该 unknown/unsatisfied 却判 satisfied」的用例")
            return 1
        if res["accuracy"] < 0.9:
            print(f"\nFAIL: 判定准确率 {res['accuracy']:.0%} 低于 90%")
            return 1
        print("\nPASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
