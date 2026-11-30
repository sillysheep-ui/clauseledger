import os, tempfile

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
