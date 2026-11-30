"""dreaming 的最小实现：只产候选，不改事实。

两类候选：
1. override   —— 用户在会话里改过口（profile_facts 里 supersedes_id 非空）；
2. missing_slot —— 反复出现"资料里没有、需要用户确认"的槽位（判定卡的 missing）。

刻意不做的事：不自动合并、不自动改 active 事实、不生成 wiki。
事实改错会直接改判定结论，所以候选必须由人确认。
用法：
  python -m tools.jobs.memory_dream            # 写候选
  python -m tools.jobs.memory_dream --dry-run  # 只看会写什么
"""
from __future__ import annotations

import argparse
import json

from app.runtime import db
from app.runtime.store import Store


def collect_overrides(store: Store) -> list[dict]:
    rows = db.connect().execute(
        "SELECT session_id,key,value,supersedes_id FROM profile_facts "
        "WHERE supersedes_id IS NOT NULL ORDER BY id").fetchall()
    out = []
    for r in rows:
        old = db.connect().execute(
            "SELECT value FROM profile_facts WHERE id=?", (r["supersedes_id"],)).fetchone()
        new = json.loads(r["value"])
        prev = json.loads(old["value"]) if old else None
        out.append({"session_id": r["session_id"], "kind": "override", "key": r["key"],
                    "value": new, "reason": f"改口：{prev!r} → {new!r}"})
    return out


def collect_missing(store: Store, limit: int = 200) -> list[dict]:
    counts: dict[tuple[str, str], int] = {}
    for run in store.list_runs()[:limit]:
        try:
            st = store.load(run["run_id"])
            evs = store.events(run["run_id"])
        except Exception:  # noqa: BLE001 - 坏状态不阻塞 dreaming
            continue
        sid = next((e["payload"].get("session_id") for e in evs
                    if e["kind"] == "run_created"), None)
        if not sid:
            continue
        card = (st.answer or {}).get("card") or {}
        for slot in card.get("missing") or []:
            key = str(slot).split("（")[0].strip()[:40]
            counts[(sid, key)] = counts.get((sid, key), 0) + 1
    return [{"session_id": sid, "kind": "missing_slot", "key": key, "value": {},
             "reason": f"最近 {n} 次判定都缺这一项"}
            for (sid, key), n in counts.items() if n >= 2]


def run(dry_run: bool = False) -> dict:
    store = Store()
    cands = collect_overrides(store) + collect_missing(store)
    added = 0
    for c in cands:
        if dry_run:
            print("would add:", c["kind"], c["session_id"][:8], c["key"], c["reason"])
            continue
        added += int(store.add_candidate(c["session_id"], c["kind"], c["key"],
                                         c["value"], c["reason"]))
    print(json.dumps({"candidates": len(cands), "added": added, "dry_run": dry_run},
                     ensure_ascii=False))
    return {"candidates": len(cands), "added": added}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    run(ap.parse_args().dry_run)


if __name__ == "__main__":
    main()
