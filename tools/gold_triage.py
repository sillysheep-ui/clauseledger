"""把 stale 题分成三类：标注错位 / 索引缺口 / 语料缺口。

判据：
- 答案句在**另一个文件**的条款里能覆盖（≥0.5）→ 标注错位（可重绑）
- 答案句在**金标文件的块**里能覆盖，但不在它的条款里 → 索引缺口
- 答案句在金标文件里也找不到 → 语料缺口（顺带列出答案里引用但库里没有的文号/标题）
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from tools.eval_answer import covered_sentences

QS = Path("eval/questions_v3.json")
ANS = Path("eval/official_answers.json")
IDX = Path("data/index/clauses.jsonl")
DOCS = Path("data/processed")
OUT = Path("data/reports/gold_triage.json")

RE_NO = re.compile(r"沪[\u4e00-\u9fa5]{1,7}[〔（(]\s*\d{2,4}\s*[〕）)]\s*第?\s*\d+\s*号")
RE_T = re.compile(r"《([^》]{4,60})》")


def clause_texts() -> dict[str, list[str]]:
    by: dict[str, list[str]] = defaultdict(list)
    for line in IDX.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        by[c["doc_no"]].append(c["text"])
    return by


def block_texts() -> dict[str, list[str]]:
    by: dict[str, list[str]] = {}
    for f in DOCS.glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        no = (d.get("doc_no") or "").strip()
        if no:
            by[no] = [b.get("text") or "" for b in d.get("blocks") or []]
    return by


def covers(answer: str, texts: list[str], thr: float = 0.5) -> bool:
    for t in texts:
        h, n = covered_sentences(answer, t)
        if n and h / n >= thr:
            return True
    return False


def main() -> None:
    qs = {q["id"]: q for q in json.loads(QS.read_text("utf-8"))}
    ans = json.loads(ANS.read_text("utf-8"))
    cl, bl = clause_texts(), block_texts()
    have = set(cl)

    rows = []
    for qid, a in ans.items():
        q = qs.get(qid)
        if not q or q.get("category") != "official":
            continue
        gold = q["gold_doc"]
        if covers(a, cl.get(gold, [])):
            continue  # 可核对
        # 1) 别的文件能覆盖 → 标注错位
        other = [d for d, ts in cl.items() if d != gold and covers(a, ts)]
        if other:
            rows.append({"id": qid, "gold": gold, "kind": "label_mismatch",
                         "suggest": sorted(other)[:2]})
            continue
        # 2) 金标文件块里有、条款里没有 → 索引缺口
        if covers(a, bl.get(gold, [])) or covers(a, [t for t in bl.get(gold, [])], 0.3):
            rows.append({"id": qid, "gold": gold, "kind": "index_gap"})
            continue
        # 3) 语料缺口：列出答案里引用但库里没有的文号/标题
        missing = [n for n in set(RE_NO.findall(a)) if n not in have]
        rows.append({"id": qid, "gold": gold, "kind": "corpus_gap",
                     "missing_docs": missing[:4],
                     "titles": list(dict.fromkeys(RE_T.findall(a)))[:2]})

    cnt = Counter(r["kind"] for r in rows)
    miss = Counter(n for r in rows for n in r.get("missing_docs", []))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"total": len(rows), "counts": cnt,
                               "missing_docs": miss.most_common(30), "rows": rows},
                              ensure_ascii=False, indent=1), "utf-8")
    print("stale", len(rows), dict(cnt))
    for r in rows[:8]:
        print(" ", r["id"], r["kind"], r.get("suggest") or r.get("missing_docs") or "")
    print("缺文号 top:", miss.most_common(8))


if __name__ == "__main__":
    main()
