"""评测运行器：smoke / full，带缓存与并发，落报告。

用法：
    python -m tools.evalkit.run --suite smoke
    python -m tools.evalkit.run --suite full --split dev
    python -m tools.evalkit.run --suite full --debug-rank --no-cache
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from tools.evalkit import dataset as D
from tools.evalkit import graders as G
from tools.evalkit import report as R

OUT = Path("eval/reports")
CACHE = Path("eval/cache")


def _corpus_hash() -> str:
    idx = os.environ.get("CLAUSELEDGER_INDEX", "data/index")
    p = Path(idx) / "stats.json"
    try:
        return hashlib.sha256(idx.encode() + p.read_bytes()).hexdigest()[:12]
    except FileNotFoundError:
        return "nocorpus"


def _code_hash() -> str:
    """缓存键必须含代码指纹：否则改完检索/判据代码会命中旧缓存（假绿）。"""
    h = hashlib.sha256()
    roots = [Path("app/retrieval"), Path("app/answer"), Path("app/judgement"), Path("tools/evalkit")]
    for root in roots:
        for f in sorted(root.glob("*.py")):
            h.update(f.name.encode())
            h.update(f.read_bytes())
    return h.hexdigest()[:12]


def _model_ids() -> str:
    return (f"{os.environ.get('CLAUSELEDGER_MODEL', 'deepseek-chat')}"
            f"+{os.environ.get('CLAUSELEDGER_RERANK_MODEL', 'bge-reranker-v2-m3')}")


def _cfg() -> str:
    """缓存键 v5：代码 + 语料 + 开关 + 模型 + 口径版本，缺一不可。"""
    flags = (f"rr{os.environ.get('CLAUSELEDGER_RERANK', '1')}"
             f"-gr{os.environ.get('CLAUSELEDGER_GRADE', '1')}"
             f"-pl{os.environ.get('CLAUSELEDGER_PLAN', '1')}"
             f"-rc{os.environ.get('CLAUSELEDGER_RERANK_CTX', '0')}"
             f"-cx{os.environ.get('CLAUSELEDGER_CONTEXT', '0')}"
             f"-po{os.environ.get('CLAUSELEDGER_POOL', '0')}"
             f"-rt{os.environ.get('CLAUSELEDGER_RERANK_TOP', '0')}"
             f"-ts{os.environ.get('CLAUSELEDGER_TRACE_STAGES', '0')}")
    spec = Path("eval/METRICS.json")
    ver = "unknown"
    if spec.exists():
        try:
            ver = json.loads(spec.read_text("utf-8")).get("version", "unknown")
        except Exception:  # noqa: BLE001
            pass
    raw = f"{_code_hash()}|{_corpus_hash()}|{flags}|{_model_ids()}|{ver}"
    trial = os.environ.get("CLAUSELEDGER_EVAL_TRIAL")
    if trial:  # 稳定性实验：每次 trial 独立缓存，避免"三次读到同一份结果"
        raw += f"|trial={trial}"
    return f"v5-{hashlib.sha256(raw.encode()).hexdigest()[:16]}-{flags}"


def _load_cache(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _one(q: dict, answers: dict[str, str]) -> dict:
    ans = answers.get(q["id"], "")
    hits = G.S.ranked_clauses(q.get("q_ctx") or q["q"], k=G.RANK_K)
    rank, state = G.clause_rank(q, ans, hits=hits)
    aec = G.answer_evidence_coverage(q, ans, hits=hits)
    ev = G.assemble_from(hits)
    ev_docs = {e.doc_no for e in ev}
    ev_ids = {e.clause_id for e in ev}
    gclause, gratio = G.gold_clause(q, ans)
    doc_hit = bool(q.get("gold_doc") in ev_docs) if q.get("gold_doc") else None
    clause_hit = (gclause.id in ev_ids) if (gclause is not None and gratio >= 0.5) else None
    st = getattr(G.S, "LAST_STAGES", {}) or {}
    pool_ids, rr_ids = st.get("pool") or [], st.get("ranked") or []
    gid = gclause.id if (gclause is not None and gratio >= 0.5) else None
    rank_pool = (pool_ids.index(gid) + 1) if (gid and gid in pool_ids) else None
    rank_rerank = (rr_ids.index(gid) + 1) if (gid and gid in rr_ids) else None
    ref = G.refusal(q)
    tax = G.classify(aec["hit"], rank, state, ref)
    return {"id": q["id"], "split": q.get("split"), "rank": rank, "state": state,
            "aec": aec["hit"], "items": aec["items"], "chars": aec["chars"],
            "doc_hit": doc_hit, "clause_hit": clause_hit, "clause_ratio": round(gratio, 2),
            "rank_pool": rank_pool, "rank_rerank": rank_rerank,
            "pool_hit": (gid in pool_ids) if gid else None,
            "rerank_hit": (gid in rr_ids) if gid else None,
            "outcome": ref["outcome"], "refusal": ref, "taxonomy": tax}


def evaluate(rows: list[dict], answers: dict[str, str], workers: int, use_cache: bool) -> list[dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    cp = CACHE / f"{_cfg()}.json"
    cache = _load_cache(cp) if use_cache else {}
    todo = [q for q in rows if q["id"] not in cache]
    if todo:
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for r in ex.map(lambda q: _one(q, answers), todo):
                cache[r["id"]] = r
        print(f"  算了 {len(todo)} 题（{time.time()-t0:.0f}s，{workers} 线程）", file=sys.stderr)
        if use_cache:
            cp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    out = [cache[q["id"]] for q in rows]
    for r in out:  # 分类规则可能改过，用 row 里已有的字段重算，不必重跑检索
        ref = r.get("refusal") or {"outcome": r.get("outcome"), "kind": r.get("outcome")}
        r["taxonomy"] = G.classify(bool(r.get("aec")), r.get("rank"), r.get("state", ""), ref)
    return out


def negatives(split: str | None) -> dict:
    np_rows = D.in_domain_no_policy(split)
    oos = D.out_of_scope(split)
    np_ref = sum(1 for q in np_rows if G.refusal(q)["outcome"] != "answer")
    oos_ref = sum(1 for q in oos if G.refusal(q)["outcome"] != "answer")
    neg_ans = sum(1 for q in np_rows + oos if G.refusal(q)["outcome"] == "answer")
    return {"no_policy_n": len(np_rows), "no_policy_refused": np_ref,
            "oos_n": len(oos), "oos_refused": oos_ref, "neg_answered": neg_ans}


def main(argv: list[str] | None = None) -> int:
    from app.llm import ledger as _ledger

    _tok = _ledger.start()
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["smoke", "full"], default="smoke")
    ap.add_argument("--split", default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--debug-rank", action="store_true")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    answers = D.answers()
    splits = [args.split] if args.split else (["dev"] if args.suite == "smoke" else ["dev", "test", "holdout"])
    rows: list[dict] = []
    for sp in splits:
        limit = args.limit or (10 if args.suite == "smoke" else 0)
        partial = D.official(sp, limit=limit or None)
        print(f"[{sp}] {len(partial)} 题", file=sys.stderr)
        rows += evaluate(partial, answers, args.workers, not args.no_cache)

    neg = negatives(splits[0] if len(splits) == 1 else None)
    # clarify（要用户补信息）不是拒答：它没有给结论，但也没说"没有政策"。
    clarify = sum(1 for r in rows if r["outcome"] == "clarify")
    false_refused = sum(1 for r in rows if r["outcome"] not in ("answer", "clarify"))
    # 金标错位（stale_gold）的题，无法判断"该不该答"；按可核对子集另报一个数。
    live_rows = [r for r in rows if r.get("state") != "stale_gold"]
    false_refused_live = sum(1 for r in live_rows if r["outcome"] not in ("answer", "clarify"))
    _cost = _ledger.summarize(_ledger.stop(_tok))
    off = [x for x in rows if x.get("doc_hit") is not None]
    sub = [x for x in rows if x.get("clause_hit") is not None]
    res = {"suite": args.suite, "splits": splits, "rows": rows, "negatives": neg,
           "cost": _cost,
           "m1a": {"hit": sum(1 for x in off if x["doc_hit"]), "n": len(off)},
           "m1b": {"hit": sum(1 for x in sub if x["clause_hit"]), "n": len(sub)},
           "false_refused": false_refused,
           "false_refused_live": false_refused_live, "n_live": len(live_rows),
           "clarify": clarify, "rerank": os.environ.get("CLAUSELEDGER_RERANK", "1"),
           "corpus": R.corpus_version()}
    if args.debug_rank:
        n = len(rows)
        res["rank_debug"] = {"answered": f"{n - false_refused}/{n}",
                             "note": "doc 级 rank 已退役，只在这里打印条数"}

    md = R.render(f"评测报告 · {args.suite}", res)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    path = Path(args.out) if args.out else OUT / f"eval-{stamp}-{args.suite}.md"
    path.write_text(md, encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(md)
    print(f"\n写到 {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
