"""在全部官方题上跑"模型判定答案是否被支撑"，补 M1 对改写答案的盲区。"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from app.answer import context as C
from app.retrieval import search as S
from tools.evalkit import support

QS = Path("eval/questions_v3.json")
ANS = Path("eval/official_answers.json")
OUT = Path("data/reports/support.json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    qs = [q for q in json.loads(QS.read_text("utf-8"))
          if q.get("category") == "official" and q["id"] in json.loads(ANS.read_text("utf-8"))]
    if args.split:
        qs = [q for q in qs if q.get("split") == args.split]
    if args.limit:
        qs = qs[: args.limit]
    ans = json.loads(ANS.read_text("utf-8"))

    rows = []
    for i, q in enumerate(qs, 1):
        text = q.get("q_ctx") or q["q"]
        hs = S.ranked_clauses(text, k=30)
        ev = C.assemble_flat(hs) if hs else []
        bundle = [{"eid": e.eid, "citation": e.citation, "text": e.text} for e in ev]
        res = support.judge(text, ans[q["id"]], bundle)
        rows.append({"id": q["id"], "split": q.get("split"), "label": res["label"],
                     "reason": res.get("reason", ""), "items": len(bundle)})
        print(f"[{i}/{len(qs)}] {q['id']} {res['label']} {res.get('reason','')[:30]}", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"n": len(rows), "rows": rows}, ensure_ascii=False, indent=1), "utf-8")
    for sp in ("dev", "test", "holdout"):
        rs = [r for r in rows if r["split"] == sp]
        if not rs:
            continue
        c = Counter(r["label"] for r in rs)
        rate = (c["supported"] + 0.5 * c["partial"]) / len(rs)
        print(f"{sp}: n={len(rs)} supported={c['supported']} partial={c['partial']} "
              f"unsupported={c['unsupported']} unknown={c['unknown']} 加权支撑率={rate:.0%}")
    c = Counter(r["label"] for r in rows)
    print("all:", dict(c))


if __name__ == "__main__":
    main()
