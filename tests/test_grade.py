"""语义判据：模型说"能不能答"，代码说"答哪条、按什么顺序"。"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.retrieval import grade as G
from app.retrieval import search as S
from app.retrieval.records import Clause


def _hit(doc_no: str, text: str, score: float = 5.0) -> S.Hit:
    return S.Hit(clause=Clause(id=doc_no, doc_no=doc_no, title="标题", path=["一、"],
                               text=text, page=3), score=score, coverage=0.8)


def test_parse_and_reorder():
    assert G.parse('```json\n{"decision":"answer"}\n```')["decision"] == "answer"
    hits = [_hit("A", "甲"), _hit("B", "乙")]
    assert [h.clause.doc_no for h in G.reorder(hits, {"E1": "irrelevant", "E2": "relevant"})] == ["B", "A"]
    assert G.reorder(hits, {}) == hits


def test_judge_reads_labels_and_caches(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "CACHE", tmp_path / "grade.json")
    calls = []

    def fake_call(messages):
        calls.append(messages)
        return json.dumps({"items": [{"id": "E1", "label": "relevant", "reason": "直接回答"},
                                     {"id": "E2", "label": "partial", "reason": "只给背景"}],
                           "decision": "answer", "missing": [], "reason": "能答"})

    monkeypatch.setattr(G, "_call", fake_call)
    jd = G.judge("失业金能领多久", [_hit("A", "失业金按月发放"), _hit("B", "总则")])
    assert jd and jd.decision == "answer" and jd.labels["E1"] == "relevant"
    assert not jd.cached and len(calls) == 1

    again = G.judge("失业金能领多久", [_hit("A", "失业金按月发放"), _hit("B", "总则")])
    assert again and again.cached and len(calls) == 1     # 同题不再调模型


def test_enabled_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_GRADE", "0")
    assert G.enabled() is False


def _pool(query: str = "失业金能领多久") -> SimpleNamespace:
    return SimpleNamespace(query=query, qt=["失业", "金能", "能领", "领多", "多久"],
                           qset={"失业", "金能", "能领", "领多", "多久"},
                           cands=[], clauses=[], mode="none", paths={}, agree=None)


@pytest.fixture()
def stub_search(monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_GRADE", "1")      # conftest 默认关，这里显式打开
    monkeypatch.setattr(G, "api_key", lambda: "test-key")
    monkeypatch.setattr(S, "_attach_related", lambda q, hits, clauses: hits)
    monkeypatch.setattr(S, "_collapse", lambda out: out)
    monkeypatch.setattr(S, "_prefer_effective", lambda hits, as_of: hits)
    monkeypatch.setattr(S, "_gap", lambda qt: None)
    monkeypatch.setattr(S, "_searched", lambda n_docs, n_q: {"n_docs": n_docs, "n_queries": n_q})
    monkeypatch.setattr(S._conf, "cosine", lambda q, t: None)
    monkeypatch.setattr(G, "judge", lambda q, hits: G.Judgement(
        labels={"E1": "irrelevant", "E2": "relevant"}, decision="answer", reason="第二条能答"))


def test_decide_refuses_when_model_says_refuse(stub_search, monkeypatch):
    monkeypatch.setattr(G, "judge", lambda q, hits: G.Judgement(decision="refuse", reason="没有能支撑的条款"))
    out = [_hit("A", "甲")]
    a = S.decide(_pool(), out, k=5, as_of="2026-11-30")
    assert a.kind == "no_direct_clause" and a.grades and a.grades["decision"] == "refuse"
    assert a.hits == []


def test_decide_reorders_by_model_labels(stub_search):
    out = [_hit("A", "甲", 6.0), _hit("B", "乙", 5.0)]
    a = S.decide(_pool(), out, k=5, as_of="2026-11-30")
    assert a.kind == "ok"
    assert [h.clause.doc_no for h in a.hits] == ["B", "A"]   # 模型说 E2 才 relevant
    assert a.grades["labels"]["E2"] == "relevant"
