"""缓存键必须覆盖"会改变结果的一切"：改开关、改代码、改语料都要换键。"""
from __future__ import annotations

from tools.evalkit import run as R


def test_same_inputs_same_key(monkeypatch):
    monkeypatch.setattr(R, "_corpus_hash", lambda: "abc123")
    monkeypatch.setattr(R, "_code_hash", lambda: "code001")
    monkeypatch.setenv("CLAUSELEDGER_RERANK", "1")
    assert R._cfg() == R._cfg()


def test_flags_change_key(monkeypatch):
    monkeypatch.setattr(R, "_corpus_hash", lambda: "abc123")
    monkeypatch.setattr(R, "_code_hash", lambda: "code001")
    monkeypatch.setenv("CLAUSELEDGER_RERANK", "1")
    a = R._cfg()
    monkeypatch.setenv("CLAUSELEDGER_RERANK", "0")
    assert R._cfg() != a


def test_rerank_ctx_changes_key(monkeypatch):
    monkeypatch.setattr(R, "_corpus_hash", lambda: "abc123")
    monkeypatch.setattr(R, "_code_hash", lambda: "code001")
    monkeypatch.delenv("CLAUSELEDGER_RERANK_CTX", raising=False)
    a = R._cfg()
    monkeypatch.setenv("CLAUSELEDGER_RERANK_CTX", "1")
    assert R._cfg() != a


def test_code_or_corpus_change_key(monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_RERANK", "1")
    monkeypatch.setattr(R, "_corpus_hash", lambda: "abc123")
    monkeypatch.setattr(R, "_code_hash", lambda: "code001")
    a = R._cfg()
    monkeypatch.setattr(R, "_code_hash", lambda: "code002")
    assert R._cfg() != a
    monkeypatch.setattr(R, "_code_hash", lambda: "code002")
    monkeypatch.setattr(R, "_corpus_hash", lambda: "abc124")
    assert R._cfg() != a


def test_model_id_changes_key(monkeypatch):
    monkeypatch.setattr(R, "_corpus_hash", lambda: "abc123")
    monkeypatch.setattr(R, "_code_hash", lambda: "code001")
    monkeypatch.setenv("CLAUSELEDGER_MODEL", "m1")
    a = R._cfg()
    monkeypatch.setenv("CLAUSELEDGER_MODEL", "m2")
    assert R._cfg() != a


def test_trial_gets_fresh_key(monkeypatch):
    monkeypatch.delenv("CLAUSELEDGER_EVAL_TRIAL", raising=False)
    k0 = R._cfg()
    monkeypatch.setenv("CLAUSELEDGER_EVAL_TRIAL", "2")
    assert R._cfg() != k0
