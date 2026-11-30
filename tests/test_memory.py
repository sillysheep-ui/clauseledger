def test_profile_inherits_within_session(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("CLAUSELEDGER_RERANK", "0")
    from app.runtime.engine import Engine
    from app.runtime.store import Store
    e = Engine(Store())
    s1 = e.start("博士毕业落户能加多少分", {"degree": "phd"}, session_id="sess-a")
    assert s1.profile["degree"] == "phd"
    s2 = e.start("还是刚才那个", {}, session_id="sess-a")
    assert s2.profile["degree"] == "phd"        # 继承了

    s3 = e.start("换个城市", {}, session_id="sess-b")
    assert s3.profile == {}                     # 另一个会话不串


def test_fact_override_keeps_history(tmp_path, monkeypatch):
    """改口 = 新事实行 + 旧行 superseded，不覆盖。"""
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    from app.runtime.engine import Engine
    from app.runtime.store import Store
    e = Engine(Store())
    e.start("博士毕业落户", {"degree": "phd"}, session_id="sess-c")
    e.start("其实我是硕士", {"degree": "master"}, session_id="sess-c")
    assert e.store.get_profile("sess-c")["degree"] == "master"
    rows = e.store.fact_rows("sess-c")
    assert [r["status"] for r in rows] == ["superseded", "active"]
    assert rows[1]["supersedes_id"] == rows[0]["id"]
    assert all(r["source"] == "user" for r in rows)


def test_fact_source_defaults_to_user(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    from app.runtime.store import Store
    st = Store()
    st.put_profile("sess-d", {"degree": "phd", "gpa_rank": "a"}, "user")
    assert {r["key"] for r in st.fact_rows("sess-d")} == {"degree", "gpa_rank"}
    assert all(r["source"] == "user" for r in st.fact_rows("sess-d"))


def test_same_value_does_not_add_row(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    from app.runtime.store import Store
    st = Store()
    st.put_profile("sess-e", {"degree": "phd"}, "user")
    st.put_profile("sess-e", {"degree": "phd"}, "user")
    assert len(st.fact_rows("sess-e")) == 1


def test_dream_emits_candidates_without_touching_facts(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    from app.runtime.store import Store
    from tools.jobs import memory_dream

    st = Store()
    st.put_profile("sess-f", {"degree": "phd"}, "user")
    st.put_profile("sess-f", {"degree": "master"}, "user")
    before = st.get_profile("sess-f")
    out = memory_dream.run(dry_run=False)
    assert out["added"] >= 1
    cands = st.candidates("sess-f")
    assert any(c["kind"] == "override" and c["key"] == "degree" for c in cands)
    assert st.get_profile("sess-f") == before          # 事实没被 dreaming 改掉
    # 重复跑不重复插
    memory_dream.run(dry_run=False)
    assert len(st.candidates("sess-f")) == len(cands)


def test_stale_facts_marks_only_old_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    from app.runtime.store import Store
    st = Store()
    st.put_profile("sess-g", {"degree": "phd"}, "user")
    assert st.stale_facts("sess-g", days=180) == []
    assert st.stale_facts("sess-g", days=0) == ["degree"]


def test_followup_without_keyword_still_uses_luohu_judge(tmp_path, monkeypatch):
    """「还是刚才那个」这类追问没有"落户"字样，但画像在，仍应走落户判定器。"""
    monkeypatch.setenv("CLAUSELEDGER_DB", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("CLAUSELEDGER_RERANK", "0")
    monkeypatch.setenv("CLAUSELEDGER_GENERATE", "0")
    from app.runtime.engine import Engine
    from app.runtime.store import Store
    e = Engine(Store())
    st = e.start("博士毕业落户能加多少分", {"degree": "phd"}, session_id="sess-h")
    st = e.advance(st)
    st2 = e.start("还是刚才那个情况", {}, session_id="sess-h")
    st2 = e.advance(st2)
    assert (st2.judgement or {}).get("verdict") == "direct"
