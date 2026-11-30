"""run 的持久化。默认 SQLite（单文件、事务、WAL），`CLAUSELEDGER_STORE=files` 回退到目录。

契约只有六个方法：`save/load/exists/event/events/list_runs`，外加只在这里用的
`commit`（状态 + 事件一个事务）。换成 Postgres 时替换本文件即可。
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import db, events
from .state import RunState, now

ROOT = Path(os.environ.get("CLAUSELEDGER_RUNS", "data/runs"))


def backend() -> str:
    return os.environ.get("CLAUSELEDGER_STORE", "sqlite").lower()


class Store:
    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root) if root else ROOT

    @staticmethod
    def new_id() -> str:
        return "run_" + uuid.uuid4().hex[:12]

    # ---- 文件布局（仅 files 后端）----
    def dir(self, run_id: str) -> Path:
        return self.root / run_id

    def state_path_of(self, run_id: str) -> Path:
        return self.dir(run_id) / "state.json"

    def events_path_of(self, run_id: str) -> Path:
        return self.dir(run_id) / "events.jsonl"

    # ---- 写 ----
    def save(self, state: RunState) -> None:
        if backend() == "files":
            d = self.dir(state.run_id)
            d.mkdir(parents=True, exist_ok=True)
            tmp = self.state_path_of(state.run_id).with_suffix(".tmp")
            tmp.write_text(state.to_json(), "utf-8")
            os.replace(tmp, self.state_path_of(state.run_id))
            return
        with db.tx() as conn:
            db.upsert_run(conn, json.loads(state.to_json()))

    def commit(self, state: RunState, step: str, kind: str, payload: dict | None = None) -> dict:
        """状态与事件同一事务：要么都在，要么都不在。"""
        if backend() == "files":
            self.save(state)
            return self.event(state, step, kind, payload)
        with db.tx() as conn:
            db.upsert_run(conn, json.loads(state.to_json()))
            return db.append_event(conn, state.run_id, now(), step, kind, payload)

    def event(self, state: RunState, step: str, kind: str, payload: dict | None = None) -> dict:
        if backend() == "files":
            return events.append(self.events_path_of(state.run_id), state.run_id, step, kind, payload)
        with db.tx() as conn:
            db.upsert_run(conn, json.loads(state.to_json()))   # 事件里带的最新 step 也落库
            return db.append_event(conn, state.run_id, now(), step, kind, payload)

    # ---- 读 ----
    def load(self, run_id: str) -> RunState:
        if backend() == "files":
            return RunState.from_json(self.state_path_of(run_id).read_text("utf-8"))
        row = db.connect().execute("SELECT state FROM runs WHERE run_id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return RunState.from_json(row["state"])

    def exists(self, run_id: str) -> bool:
        if backend() == "files":
            return self.state_path_of(run_id).exists()
        row = db.connect().execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone()
        return row is not None

    def events(self, run_id: str) -> list[dict]:
        if backend() == "files":
            return events.read(self.events_path_of(run_id))
        rows = db.connect().execute(
            "SELECT seq,run_id,at,step,kind,payload FROM events WHERE run_id=? ORDER BY seq",
            (run_id,)).fetchall()
        return [dict(seq=r["seq"], run_id=r["run_id"], at=r["at"], step=r["step"],
                     kind=r["kind"], payload=json.loads(r["payload"])) for r in rows]


    # ---- 会话记忆：只存"用户说过的事实"，不存结论 ---
    # 存储形态是"事实行"而不是一个 JSON blob：改口会新增一行并把旧行标 superseded，
    # 这样"我上周说的是硕士、这周改成博士"在审计里是两条记录，不会被覆盖掉。
    def get_profile(self, session_id: str | None) -> dict:
        """当前生效的事实（每个 key 取最新一条 active）。"""
        if not session_id or backend() == "files":
            return {}
        rows = db.connect().execute(
            "SELECT key,value FROM profile_facts WHERE session_id=? AND status='active' "
            "ORDER BY id", (session_id,)).fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows}

    def fact_rows(self, session_id: str | None) -> list[dict]:
        """全部事实行（含被取代的），给审计/调试用。"""
        if not session_id or backend() == "files":
            return []
        rows = db.connect().execute(
            "SELECT id,key,value,source,status,supersedes_id,created_at FROM profile_facts "
            "WHERE session_id=? ORDER BY id", (session_id,)).fetchall()
        return [dict(id=r["id"], key=r["key"], value=json.loads(r["value"]),
                     source=r["source"], status=r["status"],
                     supersedes_id=r["supersedes_id"], created_at=r["created_at"]) for r in rows]

    def put_profile(self, session_id: str | None, profile: dict,
                    source: str = "user") -> list[str]:
        """写入事实；只有值真的变了才新增行。返回变化的 key（给事件用）。"""
        if not session_id or not profile or backend() == "files":
            return []
        changed: list[str] = []
        with db.tx() as conn:
            for key, val in profile.items():
                if key.startswith("_"):
                    continue
                cur = conn.execute(
                    "SELECT id,value FROM profile_facts WHERE session_id=? AND key=? "
                    "AND status='active' ORDER BY id DESC LIMIT 1", (session_id, key)).fetchone()
                payload = json.dumps(val, ensure_ascii=False)
                if cur and cur["value"] == payload:
                    continue
                conn.execute(
                    "UPDATE profile_facts SET status='superseded' "
                    "WHERE session_id=? AND key=? AND status='active'", (session_id, key))
                conn.execute(
                    "INSERT INTO profile_facts(session_id,key,value,source,status,supersedes_id,"
                    "created_at) VALUES(?,?,?,?,'active',?,?)",
                    (session_id, key, payload, source, cur["id"] if cur else None, now()))
                changed.append(key)
        return changed

    # ---- dreaming 的候选（只写不生效） ---
    def add_candidate(self, session_id: str, kind: str, key: str,
                      value: object, reason: str) -> bool:
        """写一条候选；重复（同 session/kind/key/value）直接忽略。返回是否新增。"""
        if backend() == "files":
            return False
        payload = json.dumps(value, ensure_ascii=False)
        with db.tx() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO memory_candidates(session_id,kind,key,value,reason,"
                "created_at) VALUES(?,?,?,?,?,?)",
                (session_id, kind, key, payload, reason, now()))
            return cur.rowcount > 0

    def candidates(self, session_id: str | None = None) -> list[dict]:
        if backend() == "files":
            return []
        sql = ("SELECT id,session_id,kind,key,value,reason,status,created_at "
               "FROM memory_candidates")
        args: tuple = ()
        if session_id:
            sql += " WHERE session_id=?"
            args = (session_id,)
        rows = db.connect().execute(sql + " ORDER BY id", args).fetchall()
        return [dict(r, value=json.loads(r["value"])) for r in rows]

    def stale_facts(self, session_id: str | None, days: int = 180) -> list[str]:
        """超过 N 天没被重新确认过的 active 事实（只报 key，不改状态）。"""
        if not session_id or backend() == "files":
            return []
        rows = db.connect().execute(
            "SELECT key, created_at FROM profile_facts WHERE session_id=? AND status='active'",
            (session_id,)).fetchall()
        out = []
        cutoff = datetime.now(UTC) - timedelta(days=days)
        for r in rows:
            try:
                if datetime.fromisoformat(r["created_at"]) < cutoff:
                    out.append(r["key"])
            except ValueError:
                continue
        return out

    def list_runs(self) -> list[dict]:
        if backend() == "files":
            if not self.root.exists():
                return []
            out = []
            for d in sorted(self.root.iterdir(), reverse=True):
                sp = d / "state.json"
                if sp.exists():
                    s = json.loads(sp.read_text("utf-8"))
                    out.append({"run_id": s["run_id"], "status": s["status"], "step": s["step"],
                                "question": s["question"], "updated_at": s["updated_at"]})
            return out
        rows = db.connect().execute(
            "SELECT run_id,status,step,question,updated_at FROM runs ORDER BY updated_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]
