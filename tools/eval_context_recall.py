"""S2：金标条款有没有进最终上下文（不依赖官方答案是否原文）。

- 文档级：金标文件在不在装配后的证据里（全部官方题都能算）
- 条款级：答案句覆盖最好的那条金标条款，在不在证据里（只在"答案可逐字核对"的子集上算）
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from app.answer import context as C
from app.retrieval import search as S
from tools.eval_answer import covered_sentences

QS = Path("eval/questions_v3.json")
ANS = Path("eval/official_answers.json")
IDX = Path("data/index/clauses.jsonl")
OUT = Path("data/reports/context_recall.json")
DOC = Path("docs/EVAL-CONTEXT-RECALL.md")


def main() -> None:
    qs = [q for q in json.loads(QS.read_text("utf-8")) if q.get("category") == "official"]
    ans = json.loads(ANS.read_text("utf-8"))
    cl: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for line in IDX.read_text("utf-8").splitlines():
        c = json.loads(line)
        cl[c["doc_no"]].append((c["id"], c["text"]))

    rows = []
    for q in qs:
        a = ans.get(q["id"])
        if not a:
            continue
        text = q.get("q_ctx") or q["q"]
        hs = S.ranked_clauses(text, k=30)
        ev = C.assemble_flat(hs) if hs else []
        ids = {e.clause_id for e in ev}
        docs = {e.doc_no for e in ev}
        gold = q["gold_doc"]
        # 条款级金标：答案句覆盖最好的那条
        best, best_id = 0.0, None
        for cid, ct in cl.get(gold, []):
            h, n = covered_sentences(a, ct)
            r = (h / n) if n else 0.0
            if r > best:
                best, best_id = r, cid
        rows.append({"id": q["id"], "split": q.get("split"),
                     "doc_hit": gold in docs, "clause_hit": best_id in ids if best_id else None,
                     "verbatim": best >= 0.5, "best_ratio": round(best, 2),
                     "items": len(ev)})
        print(f"[{len(rows)}] {q['id']} doc={gold in docs} clause={best_id in ids if best_id else None} r={best:.2f}", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"n": len(rows), "rows": rows}, ensure_ascii=False, indent=1), "utf-8")

    lines = ["# S2 上下文召回（金标条款进没进最终证据）", "",
             "不依赖官方答案是否原文：文档级看金标文件在不在证据里；条款级只在答案可逐字核对的子集上算。", "",
             "| split | n | 文档级 | 条款级（可核对子集） |", "|---|---|---|---|"]
    for sp in ("dev", "test", "holdout", ""):
        rs = [r for r in rows if (not sp or r["split"] == sp)]
        if not rs:
            continue
        dh = sum(r["doc_hit"] for r in rs)
        vs = [r for r in rs if r["verbatim"]]
        ch = sum(1 for r in vs if r["clause_hit"])
        lines.append(f"| {sp or '全部'} | {len(rs)} | {dh}/{len(rs)} = {dh/len(rs):.0%} | "
                     f"{ch}/{len(vs)} = {(ch/len(vs) if vs else 0):.0%} |")
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[-6:]))


if __name__ == "__main__":
    main()
