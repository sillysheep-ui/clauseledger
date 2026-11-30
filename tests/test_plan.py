"""多跳规划：模型只给"再查什么"，合并与二次判决在代码里。"""
from __future__ import annotations

from types import SimpleNamespace

from app.retrieval import plan as P
from app.retrieval import search as S


def test_parse_reads_queries_and_caps_at_three():
    raw = ('{"queries":[{"q":"缴费年限 计算","why":"缺口径"},'
           '{"q":"申领材料","why":"缺材料"},{"q":"办理渠道","why":"缺部门"},'
           '{"q":"多余的一条","why":"应被截断"}]}')
    qs = P.parse(raw)
    assert [q["q"] for q in qs] == ["缴费年限 计算", "申领材料", "办理渠道"]


def test_parse_rejects_garbage():
    assert P.parse("没有 JSON") == []
    assert P.parse('{"queries":[{"why":"没有 q"}]}') == []


def test_merge_dedupes_by_clause_id_and_keeps_order():
    def h(cid):
        return SimpleNamespace(clause=SimpleNamespace(id=cid, text=cid))

    merged = P.merge([h("a"), h("b")], [h("b"), h("c")], limit=10)
    assert [x.clause.id for x in merged] == ["a", "b", "c"]


def test_plan_disabled_returns_empty(monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_PLAN", "0")
    assert P.plan("问题", [], SimpleNamespace(missing=["地区"], decision="ask")) == []


def test_multihop_returns_ok_when_second_round_answers(monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_PLAN", "1")
    monkeypatch.setattr(P, "plan", lambda q, hits, jd: [{"q": "补查", "why": "缺材料"}])

    def fake_hit(cid, doc="沪人社规〔2026〕1号"):
        return SimpleNamespace(clause=SimpleNamespace(id=cid, doc_no=doc, text=cid),
                               coverage=1.0, score=5.0)

    base = [fake_hit("a")]
    extra_answer = S.Answer([fake_hit("b")], "", "ok")
    monkeypatch.setattr(S, "search_result", lambda *a, **k: extra_answer)

    class G:
        enabled = staticmethod(lambda: True)
        judge = staticmethod(lambda q, hits: SimpleNamespace(
            decision="answer", labels={}, missing=[], to_dict=lambda: {"decision": "answer"}))
        reorder = staticmethod(lambda hits, labels: hits)

    import app.retrieval.grade as grade_mod
    monkeypatch.setattr(grade_mod, "enabled", G.enabled)
    monkeypatch.setattr(grade_mod, "judge", G.judge)

    pool = SimpleNamespace(query="原问题", qt=["原问题"])
    got, info = S._multihop(pool, base, SimpleNamespace(decision="ask", missing=["材料"]),
                            k=2, as_of="2026-12-31", n_out=1, ff=0.5)
    assert got is not None and got.kind == "ok"
    assert got.plan and got.plan["queries"] == ["补查"]
    assert info and info["added"] == 1
    assert [h.clause.id for h in got.hits][:2] == ["a", "b"]
