"""编排器：套件集合可解析、dry-run 不执行、未知套件报错。"""
from __future__ import annotations

import pytest

from tools.evalkit import orchestrator as O
from tools.evalkit import suites as S


def test_sets_cover_all_suites():
    assert set(S.SUITE_SETS["pr"]) <= set(S.SUITES)
    assert set(S.SUITE_SETS["nightly"]) <= set(S.SUITES)


def test_resolve_skip_and_only():
    assert [s.name for s in S.resolve(only="judge, behavior")] == ["judge", "behavior"]
    names = [s.name for s in S.resolve(set_name="pr", skip="smoke")]
    assert "smoke" not in names and "judge" in names


def test_unknown_suite_raises():
    with pytest.raises(SystemExit):
        S.resolve(only="nope")


def test_dry_run(capsys):
    assert O.main(["--dry-run", "--set", "pr"]) == 0
    out = capsys.readouterr().out
    assert "judge" in out and "smoke" in out


def test_no_corpus_skips_heavy(monkeypatch, tmp_path):
    import json
    from pathlib import Path

    man = {"corpus_hash": "nocorpus", "flags": {}, "git_sha": "x", "git_dirty": False,
           "spec_version": "2.1.0", "started_at": "now", "python": "3.13", "model_ids": {}}
    monkeypatch.setattr(O, "manifest", lambda: man)
    assert O.main(["--out", str(tmp_path), "--only", "behavior"]) == 0
    summary = json.loads(Path(tmp_path / "summary.json").read_text("utf-8"))
    assert summary["suites"]["behavior"]["skipped"] == "no_corpus"
