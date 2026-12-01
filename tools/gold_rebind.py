"""金标重绑：把"标题匹配错位"的官方题，重新绑到真正能覆盖答案句的文件。

判据与评测一致：4-gram 召回 ≥0.6 记一句命中（`tools.eval_answer.covered_sentences`）。
只提议、不猜：最佳文件必须覆盖答案、且领先第二名 ≥0.15，否则进 `ambiguous` 交给人看。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from tools.eval_answer import covered_sentences

QS = Path("eval/questions_v3.json")
ANS = Path("eval/official_answers.json")
IDX = Path("data/index/clauses.jsonl")
OUT = Path("eval/gold_rebind.json")
FROZEN = Path("eval/FROZEN.json")


def clauses_by_doc() -> dict[str, list[tuple[str, str]]]:
    by: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for line in IDX.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        by[c["doc_no"]].append((c["id"], c["text"]))
    return by


def score(answer: str, texts: list[str]) -> tuple[int, int, float]:
    hit, total, best = 0, 0, 0.0
    for t in texts:
        h, n = covered_sentences(answer, t)
        hit = max(hit, h)
        total = max(total, n)
        if n:
            best = max(best, h / n)
    return hit, total, best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    qs = json.loads(QS.read_text("utf-8"))
    ans = json.loads(ANS.read_text("utf-8"))
    by = clauses_by_doc()

    rows, stale = [], 0
    for q in qs:
        if q.get("category") != "official" or q["id"] not in ans:
            continue
        gold_texts = [t for _, t in by.get(q["gold_doc"], [])]
        gh, gn, _ = score(ans[q["id"]], gold_texts)
        if gh > 0:
            continue
        stale += 1
        cand = []
        for doc, items in by.items():
            if doc == q["gold_doc"]:
                continue
            h, n, best = score(ans[q["id"]], [t for _, t in items])
            if h:
                cand.append({"doc_no": doc, "hit": h, "n": n, "ratio": round(h / n, 2)})
        cand.sort(key=lambda x: (-x["hit"], -x["ratio"], x["doc_no"]))
        top = cand[0] if cand else None
        second = cand[1] if len(cand) > 1 else None
        margin = (top["hit"] - second["hit"]) / top["n"] if (top and second) else (1.0 if top else 0.0)
        decision = "rebind" if (top and top["hit"] / top["n"] >= 0.5 and margin >= 0.15) else (
            "ambiguous" if top else "none")
        rows.append({"id": q["id"], "gold": q["gold_doc"], "stale": True,
                     "top": top, "margin": round(margin, 2), "decision": decision,
                     "n_candidates": len(cand)})

    print(f"题 {len(qs)} · 金标错位 {stale} · 可重绑 {sum(r['decision']=='rebind' for r in rows)}"
          f" · 待定 {sum(r['decision']=='ambiguous' for r in rows)}"
          f" · 无候选 {sum(r['decision']=='none' for r in rows)}")
    for d in ("rebind", "ambiguous", "none"):
        ex = [r for r in rows if r["decision"] == d][:3]
        for r in ex:
            t = r["top"] or {}
            print(f"  [{d}] {r['id']} {r['gold']} -> {t.get('doc_no')} "
                  f"hit={t.get('hit')}/{t.get('n')} margin={r['margin']}")

    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    if not args.apply:
        print(f"写到 {OUT}（未改题集；加 --apply 写回）")
        return

    byid = {r["id"]: r for r in rows if r["decision"] == "rebind"}
    changed = 0
    for q in qs:
        r = byid.get(q["id"])
        if not r or not r["top"]:
            continue
        q["gold_rebound_from"] = q["gold_doc"]
        q["gold_doc"] = r["top"]["doc_no"]
        q["gold_title"] = q.get("gold_title") or ""
        changed += 1
    QS.write_text(json.dumps(qs, ensure_ascii=False, indent=1), encoding="utf-8")
    h = hashlib.sha256(QS.read_bytes()).hexdigest()
    fr = json.loads(FROZEN.read_text("utf-8")) if FROZEN.exists() else {}
    fr.update({"file": str(QS), "sha256": h, "rebound": changed,
               "note": "v3.1 金标重绑：标题匹配错位的题，按答案句覆盖重新绑到实际文件"})
    FROZEN.write_text(json.dumps(fr, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已重绑 {changed} 条；FROZEN sha256 {h[:12]}…")


if __name__ == "__main__":
    main()
