"""趋势与人工回流：纯函数部分。"""
from __future__ import annotations

import json

from tools import eval_review as RV
from tools import eval_trend as T


def test_trend_render():
    rs = [{"dir": "d", "at": "2026-12-01T00:00", "git": "abc12345", "dirty": True,
           "cfg": "rr1-gr0-pl0", "corpus": "c", "suite": "full", "m1": 0.5, "n": 114,
           "m3": 1.0, "m4": "6/6", "c1": 120.0}]
    md = T.render(rs)
    assert "abc12345" in md and "+dirty" in md and "50%" in md and "120" in md


def test_kappa_perfect_and_chance():
    assert RV._cohen_kappa([(1, 1), (1, 1), (0, 0)]) == 1.0
    assert RV._cohen_kappa([(1, 1), (0, 0)]) == 1.0
    assert RV._cohen_kappa([]) is None


def test_import_labels(tmp_path, monkeypatch):
    src = tmp_path / "in.csv"
    src.write_text("qid,sentence,rater_a,rater_b\nq1,a,1,1\nq2,b,1,0\nq3,c,,\n", "utf-8")
    monkeypatch.setattr(RV, "LABELS", tmp_path / "labels")
    assert RV.do_import("citation", str(src)) == 0
    out = (tmp_path / "labels" / "citation.jsonl").read_text("utf-8").strip().splitlines()
    assert len(out) == 2
    assert json.loads(out[0])["qid"] == "q1"
