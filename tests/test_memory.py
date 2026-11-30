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
