"""评测归因：一条 case 该归到哪一类，规则集中、可单测。"""
from tools.evalkit.graders import classify

ANS = {"outcome": "answer", "kind": "ok"}
REF = {"outcome": "no_direct_clause", "kind": "no_direct_clause", "judged": True, "candidates": 30}


def test_answer_ok_and_gaps():
    assert classify(True, 1, "", ANS) == "ok"
    assert classify(False, 1, "", ANS) == "sentence_missed"
    assert classify(False, None, "", ANS) == "retrieval_miss"


def test_stale_gold_wins_over_everything():
    assert classify(True, 1, "stale_gold", ANS) == "stale_gold"
    assert classify(False, None, "stale_gold", REF) == "stale_gold"


def test_gates_are_named():
    assert classify(False, None, "", {"outcome": "not_covered", "kind": "not_covered"}) == "coverage_gate"
    assert classify(False, None, "", {"outcome": "out_of_domain", "kind": "out_of_domain"}) == "domain_gate"
    assert classify(False, None, "", {"outcome": "insufficient", "kind": "insufficient", "candidates": 0}) == "no_candidates"
    assert classify(False, 3, "", {"outcome": "insufficient", "kind": "insufficient", "candidates": 12}) == "threshold_weak"


def test_model_vs_threshold_refusal():
    assert classify(False, 2, "", REF) == "model_refused"
    assert classify(False, 2, "", {**REF, "judged": False}) == "threshold_weak"
    assert classify(False, 2, "", {"outcome": "clarify", "kind": "clarify"}) == "model_asked"
