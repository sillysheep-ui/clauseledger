"""模型说"还缺信息"时，系统应当追问而不是硬答。"""
from __future__ import annotations

from types import SimpleNamespace

from app.answer import cards, reply


def _state(kind="clarify", reason="所在区；缴费年限"):
    return SimpleNamespace(
        answer={"kind": kind, "reason": reason, "confidence": "medium", "as_of": "2026-11-30"},
        judgement={"verdict": "unknown", "source": "none", "clarify": True},
        hits=[],
    )


def test_clarify_card_lists_missing_and_does_not_claim():
    card = cards.build(_state())
    assert card["kind"] == "clarify"
    assert card["missing"] == ["所在区", "缴费年限"]
    assert "没有在信息不足时给出结论" in card["not_claimed"]


def test_reply_asks_one_short_question():
    st = _state()
    r = reply.build(st, cards.build(st))
    assert "还答不准" in r["text"] and "所在区" in r["text"]
    assert r["ask"] == ["所在区", "缴费年限"]
