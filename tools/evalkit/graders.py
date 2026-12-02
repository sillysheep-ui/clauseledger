"""三个确定性打分器：条款召回 / 证据覆盖 / 拒答。

约定（见 docs/EVAL-SPEC.md §1）：
* 分母是"该 split 的全部题"，失败算失败，不做条件化剔除；
* 金标是**条款**，先离线定位"哪一条在讲答案"，再看它排第几；
* 只有"金标文件里没有任何一条覆盖官方答案句"才记 stale_gold，单列不算失败。
"""
from __future__ import annotations

from collections import defaultdict

from app.answer import context as C
from app.retrieval import search as S
from tools.eval_answer import covered_sentences

RANK_K = 50
_BY_DOC: dict[str, list] | None = None
_GOLD: dict[str, tuple[str | None, str]] = {}


def _by_doc() -> dict[str, list]:
    global _BY_DOC
    if _BY_DOC is None:
        _ret, clauses, _kids = S._load()
        idx: dict[str, list] = defaultdict(list)
        for c in clauses:
            idx[c.doc_no].append(c)
        _BY_DOC = idx
    return _BY_DOC


def gold_clause(q: dict, answer: str) -> tuple[object | None, float]:
    """在 gold_doc 的条款里找"最能覆盖官方答案句"的那一条，返回 (条款, 覆盖率)。"""
    if not answer:
        return None, 0.0
    best, best_ratio = None, 0.0
    for c in _by_doc().get(q.get("gold_doc"), []):
        cov, tot = covered_sentences(answer, c.text)
        ratio = cov / tot if tot else 0.0
        if ratio > best_ratio or (ratio == best_ratio and best and len(c.text) < len(best.text)):
            best, best_ratio = c, ratio
    return best, best_ratio


def gold_clause_id(q: dict, answer: str) -> tuple[str | None, str]:
    """兼容旧调用：返回 (clause_id, state)，state 见 gold_present。"""
    key = q["id"]
    if key in _GOLD:
        return _GOLD[key]
    c, _ratio = gold_clause(q, answer)
    _GOLD[key] = (c.id if c else None, "ok" if c else "stale_gold")
    return _GOLD[key]


def _covers(answer: str, hits: list) -> bool:
    blob = "".join(h.clause.text for h in hits)
    return covered_sentences(answer, blob)[0] > 0 if answer else False


def gold_present(q: dict, answer: str) -> bool:
    """金标文件里到底有没有一条叶子覆盖官方答案句——没有就是语料缺口。"""
    blob = "".join(c.text for c in _by_doc().get(q.get("gold_doc"), []))
    return covered_sentences(answer, blob)[0] > 0 if answer else False


def clause_rank(q: dict, answer: str, hits: list | None = None) -> tuple[int | None, str]:
    """返回 (最小 k, state)：第几条起"取前 k 条并起来"能覆盖官方答案句。

    索引是叶子条款，一条答案句常常跨 2–3 条，所以按"并集覆盖"算，而不是要求
    某一条必须整句包含答案——后者会把父条款（不进索引）误判成失败。
    """
    if not answer:
        return None, "no_answer"
    if not gold_present(q, answer):
        return None, "stale_gold"
    hs = hits if hits is not None else S.ranked_clauses(q.get("q_ctx") or q["q"], k=RANK_K)
    if not _covers(answer, hs):
        return None, "miss"
    lo, hi = 1, len(hs)
    while lo < hi:                      # 二分最小的 k
        mid = (lo + hi) // 2
        if _covers(answer, hs[:mid]):
            hi = mid
        else:
            lo = mid + 1
    return lo, "ok"


def assemble_from(hits: list, k: int = 30) -> list:
    return C.assemble_flat(hits[:k])


def answer_evidence_coverage(q: dict, answer: str, hits: list | None = None) -> dict:
    hs = hits if hits is not None else S.ranked_clauses(q.get("q_ctx") or q["q"], k=RANK_K)
    ev = assemble_from(hs)
    blob = "".join(e.text for e in ev)
    covered, total = covered_sentences(answer, blob) if answer else (0, 0)
    return {"covered": covered, "sentences": total, "hit": bool(covered),
            "items": len(ev), "chars": len(blob)}


def refusal(q: dict) -> dict:
    """不只记"拒了没有"，还记"被哪一道闸拦的"——评测要能直接归因。"""
    a = S.search_result(q.get("q_ctx") or q["q"], k=10)
    top1 = a.hits[0].coverage if a.hits else 0.0
    return {"outcome": a.outcome, "reason": a.reason, "kind": a.kind,
            "judged": bool(getattr(a, "grades", None)),
            "candidates": a.n_candidates,
            "top1_cov": round(float(top1), 2)}


GATES = ("coverage_gate", "domain_gate", "no_candidates", "threshold_weak",
         "model_refused", "model_asked")


def classify(aec: bool, rank: int | None, state: str, ref: dict) -> str:
    """把一条 case 归到七类。规则集中在这里，改分类只改这一个函数。"""
    if state == "stale_gold":
        return "stale_gold"
    if ref.get("outcome") == "answer":
        if aec and rank:
            return "ok"
        return "retrieval_miss" if rank is None else "sentence_missed"
    if aec and rank:
        # 证据明明够，系统却拒了——这一类最值得看，不能被"哪个闸拦的"盖掉。
        return "evidence_but_refused"
    kind = ref.get("kind")
    if kind == "not_covered":
        return "coverage_gate"
    if kind == "out_of_domain":
        return "domain_gate"
    if kind == "insufficient":
        return "no_candidates" if not ref.get("candidates") else "threshold_weak"
    if kind == "clarify":
        return "model_asked"
    if kind == "no_direct_clause":
        return "model_refused" if ref.get("judged") else "threshold_weak"
    return "other"
