"""账本：未开启时零副作用；开启后能算 token 与分位延迟。"""
from __future__ import annotations

from app.llm import ledger


def test_none_active_is_noop():
    ledger.record("x", "m", {"prompt_tokens": 1}, 10)  # 不应抛
    assert ledger.summarize([])["calls"] == 0


def test_collect_and_summarize():
    tok = ledger.start()
    ledger.record("grade", "deepseek", {"prompt_tokens": 100, "completion_tokens": 10}, 1000)
    ledger.record("grade", "deepseek", {"prompt_tokens": 200, "completion_tokens": 20}, 3000)
    ledger.record("plan", "deepseek", {"prompt_tokens": 50, "completion_tokens": 5}, 500)
    rows = ledger.stop(tok)
    s = ledger.summarize(rows)
    assert s["calls"] == 3
    assert s["tokens_in"] == 350 and s["tokens_out"] == 35
    assert s["by_caller"]["grade"]["calls"] == 2
    assert s["ms_total"] == 4500.0
    assert 500 <= s["ms_p50"] <= 3000


def test_cached_flag():
    tok = ledger.start()
    ledger.record("generate", "m", None, 0.2, cached=True)
    s = ledger.summarize(ledger.stop(tok))
    assert s["cached"] == 1 and s["tokens_in"] == 0
