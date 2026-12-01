"""门禁：硬规则 exit 2、软规则 exit 3、基线 v2 迁移与更新。"""
from __future__ import annotations

import json

from tools import eval_gate as G


def summary(**kw) -> dict:
    base = {
        "cfg": "rr1-gr0-pl0",
        "manifest": {"git_sha": "abc123"},
        "m1": {"full": {"splits": ["dev"], "aec": 0.5, "n": 114}},
        "m2": {"full": {"no_policy_n": 12, "no_policy_refused": 12,
                        "oos_n": 18, "oos_refused": 18, "neg_answered": 0}},
        "m3": {"accuracy": 1.0, "critical": 0, "n": 30},
        "m4": {"passed": 6, "n": 6, "failed": []},
        "cost": {"calls": 10, "tokens_in": 1000, "tokens_out": 100, "ms_p50": 1, "ms_p95": 2},
    }
    base.update(kw)
    return base


def test_pass(monkeypatch, tmp_path):
    monkeypatch.setattr(G, "BASELINE", tmp_path / "b.json")
    assert G.main([], test_summary=summary()) == 0


def test_hard_neg_answered(monkeypatch, tmp_path):
    monkeypatch.setattr(G, "BASELINE", tmp_path / "b.json")
    s = summary()
    s["m2"]["full"]["neg_answered"] = 1
    assert G.main([], test_summary=s) == 2


def test_hard_judge_critical(monkeypatch, tmp_path):
    monkeypatch.setattr(G, "BASELINE", tmp_path / "b.json")
    s = summary()
    s["m3"]["critical"] = 2
    assert G.main([], test_summary=s) == 2


def test_hard_behavior(monkeypatch, tmp_path):
    monkeypatch.setattr(G, "BASELINE", tmp_path / "b.json")
    s = summary()
    s["m4"] = {"passed": 5, "n": 6, "failed": ["C19"]}
    assert G.main([], test_summary=s) == 2


def test_soft_judge_accuracy(monkeypatch, tmp_path):
    monkeypatch.setattr(G, "BASELINE", tmp_path / "b.json")
    s = summary()
    s["m3"]["accuracy"] = 0.5
    assert G.main([], test_summary=s) == 3
    assert G.main(["--allow-regress"], test_summary=s) == 0


def test_baseline_v2_update_and_migrate(monkeypatch, tmp_path):
    bp = tmp_path / "b.json"
    monkeypatch.setattr(G, "BASELINE", bp)
    bp.write_text(json.dumps({"aec": 0.4, "n": 114, "source": "old"}), "utf-8")
    b = G.load_baseline()
    assert b["version"] == 2 and "dev:rr1-gr0-pl0" in b["entries"]

    assert G.main(["--update-baseline", "--reason", "preamble"], test_summary=summary()) == 0
    saved = json.loads(bp.read_text("utf-8"))
    entry = saved["entries"]["dev:rr1-gr0-pl0"]
    assert entry["m1"] == 0.5 and entry["reason"] == "preamble" and entry["git"] == "abc123"


def test_soft_aec_regress(monkeypatch, tmp_path):
    bp = tmp_path / "b.json"
    monkeypatch.setattr(G, "BASELINE", bp)
    bp.write_text(json.dumps({"version": 2, "entries": {"dev:rr1-gr0-pl0": {"m1": 0.7}}}), "utf-8")
    assert G.main([], test_summary=summary()) == 3
