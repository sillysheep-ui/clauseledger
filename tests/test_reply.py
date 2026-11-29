from types import SimpleNamespace as NS

from app.answer import reply


def _card(kind, **kw):
    base = {"kind": kind, "headline": "h", "evidence": [{"citation": "《x》一、"}]}
    return {**base, **kw}


def test_verdict_unknown_asks_for_missing():
    state = NS(answer={}, judgement={})
    card = _card("verdict", verdict="unknown", score={"known": 62, "standard": 72, "gap": 10, "upper": 114},
                 missing=["学校层级 另加", "成绩排名"])
    r = reply.build(state, card)
    assert "已知 62 分" in r["text"] and "这 2 项" in r["text"]
    assert r["ask"] == ["学校层级", "成绩排名"]
    assert "原文" not in r["text"]          # 证据正文不写进回复


def test_direct_quotes_citation_not_body():
    state = NS(answer={}, judgement={})
    card = _card("verdict", verdict="direct", direct="博士研究生：符合条件即可落户",
                 score={"known": 0, "standard": 72, "gap": 0}, missing=[])
    r = reply.build(state, card)
    assert "直落" in r["text"] and "《x》" in r["text"]
    assert r["ask"] == []


def test_refusal_says_no_judgement_and_scope():
    state = NS(answer={"searched": {"n_docs": 0}}, judgement={})
    card = _card("refusal", headline="这块政策没有接入，所以不出判定")
    r = reply.build(state, card)
    assert "不出判定" in r["text"]
    assert "没有检索" in r["text"]
