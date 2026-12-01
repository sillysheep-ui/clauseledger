import json
from pathlib import Path

from tools import eval_freeze as F

SPEC = json.loads(Path("eval/METRICS.json").read_text(encoding="utf-8"))


def _report(n=114, neg=None, corpus="docs=1 clauses=2", rerank="1"):
    return {
        "splits": ["dev"],
        "rows": [{"id": f"Q{i}", "aec": True} for i in range(n)],
        "negatives": neg if neg is not None else {
            "no_policy_n": 12, "no_policy_refused": 12,
            "oos_n": 18, "oos_refused": 18, "neg_answered": 0,
        },
        "false_refused": 8, "n_live": 80, "clarify": 0,
        "corpus": corpus, "rerank": rerank,
    }


def test_valid_report_passes():
    errs, _ = F.check(_report(), SPEC)
    assert errs == []


def test_denominator_must_be_frozen():
    errs, _ = F.check(_report(n=100), SPEC)
    assert any("分母" in e for e in errs)


def test_negative_red_line_blocks():
    neg = {"no_policy_n": 12, "no_policy_refused": 11,
           "oos_n": 18, "oos_refused": 18, "neg_answered": 1}
    errs, _ = F.check(_report(neg=neg), SPEC)
    assert any("红线" in e for e in errs)
    assert any("域内无政策" in e for e in errs)


def test_missing_tags_fail():
    errs, _ = F.check(_report(corpus="", rerank=None), SPEC)
    assert any("corpus" in e for e in errs)
    assert any("rerank" in e for e in errs)


def test_cost_missing_is_warning_only():
    errs, warns = F.check(_report(), SPEC)
    assert errs == []
    assert any("成本" in w for w in warns)
