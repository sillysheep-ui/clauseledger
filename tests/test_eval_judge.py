"""判定评测的指标算法：用假判定器验证，不依赖真实规则表。"""
from __future__ import annotations

from types import SimpleNamespace

from tools import eval_judge as E


def fake(results, known=None):
    known = known or {}
    def ev(profile):
        key = profile["id"]
        v = results[key]
        return SimpleNamespace(verdict=v, total_known=known.get(key, 0),
                               total_upper=known.get(key, 0), gap=0, direct=None)
    return ev


def test_accuracy_confusion_and_per_class(monkeypatch):
    cases = [{"id": "a", "note": "", "profile": {"id": "a"}, "expect": "satisfied"},
             {"id": "b", "note": "", "profile": {"id": "b"}, "expect": "unsatisfied"},
             {"id": "c", "note": "", "profile": {"id": "c"}, "expect": "unknown"}]
    monkeypatch.setattr(E, "evaluate", fake({"a": "satisfied", "b": "unknown", "c": "unknown"}))
    res = E.run(cases)
    assert res["n"] == 3
    assert res["accuracy"] == 0.667
    assert res["confusion"]["satisfied"]["satisfied"] == 1
    assert res["confusion"]["unsatisfied"]["unknown"] == 1
    assert res["per_class"]["unknown"]["recall"] == 1.0


def test_critical_false_satisfied_is_flagged(monkeypatch):
    cases = [{"id": "x", "note": "", "profile": {"id": "x"}, "expect": "unknown"}]
    monkeypatch.setattr(E, "evaluate", fake({"x": "satisfied"}))
    res = E.run(cases)
    assert res["critical_false_satisfied"] == 1
    assert res["critical_ids"] == ["x"]


def test_known_mismatch_reported(monkeypatch):
    cases = [{"id": "y", "note": "", "profile": {"id": "y"}, "expect": "satisfied",
              "expect_known": 72}]
    monkeypatch.setattr(E, "evaluate", fake({"y": "satisfied"}, {"y": 70}))
    res = E.run(cases)
    assert res["known_mismatch"] == [{"id": "y", "expect": 72, "got": 70}]
