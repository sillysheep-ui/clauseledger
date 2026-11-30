"""会话记忆的评测：继承对不对、改口后判定对不对、会话之间有没有串。

为什么不用"回答像不像"来评：记忆的效果最终落在**判定**上，而判定是代码算的、
有 gold verdict，可以直接二值判定。这里报四个数：

1. verdict_accuracy_memory —— 同一会话连续问，判定正确的比例
2. verdict_accuracy_baseline —— 每轮都当新会话（只给当轮画像），同一批题
3. inherit_accuracy —— 每轮结束后，事实集合与期望一致的比例
4. leak —— 换会话后是否带出了别人的事实（必须为 0）

用法：python -m tools.eval_memory [--cases eval/memory_cases.json] [--json]
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile

CASES = "eval/memory_cases.json"


def _turn(engine, q: str, profile: dict, sid: str):
    st = engine.start(q, profile, session_id=sid)
    st = engine.advance(st)
    for _ in range(6):
        if st.status != "waiting":
            break
        kind = (st.gate or {}).get("kind", "")
        act = "confirm_unknown" if kind == "judgement" else "approve"
        st = engine.resume(st.run_id, {"action": act})
    return st


def _verdict(st) -> str:
    j = st.judgement or {}
    return str(j.get("verdict") or (st.answer or {}).get("kind") or "")


def run(cases_path: str = CASES) -> dict:
    os.environ.setdefault("CLAUSELEDGER_RERANK", "0")
    os.environ.setdefault("CLAUSELEDGER_GENERATE", "0")
    from app.runtime.engine import Engine
    from app.runtime.store import Store

    cases = json.load(open(cases_path, encoding="utf-8"))
    mem_ok = mem_n = base_ok = base_n = inherit_ok = inherit_n = 0
    leaks: list[str] = []
    rows: list[dict] = []

    for case in cases:
        mem_db = tempfile.mktemp(suffix=".db")
        os.environ["CLAUSELEDGER_DB"] = mem_db
        e = Engine(Store())
        sid = case["session"]
        for t in case["turns"]:
            os.environ["CLAUSELEDGER_DB"] = mem_db      # 每轮先切回本会话的库
            st = _turn(e, t["question"], dict(t.get("profile") or {}), sid)
            got = _verdict(st)
            mem_n += 1
            mem_ok += int(got == t["expect_verdict"])
            facts = e.store.get_profile(sid)
            inherit_n += 1
            inherit_ok += int(facts == t["expect_facts"])
            rows.append({"session": sid, "q": t["question"][:24], "verdict": got,
                         "expect": t["expect_verdict"], "facts": facts})
            # baseline：每轮独立会话，只给当轮画像
            os.environ["CLAUSELEDGER_DB"] = tempfile.mktemp(suffix=".db")
            e2 = Engine(Store())
            st2 = _turn(e2, t["question"], dict(t.get("profile") or {}), f"{sid}-iso")
            base_n += 1
            base_ok += int(_verdict(st2) == t["expect_verdict"])

        # 串会话检查：换一个 session 再问，不应带出 mem 的事实
        os.environ["CLAUSELEDGER_DB"] = mem_db
        e3 = Engine(Store())
        other = e3.store.get_profile(f"{sid}-other")
        if other:
            leaks.append(f"{sid}: {other}")

    out = {
        "n": mem_n,
        "verdict_accuracy_memory": round(mem_ok / max(mem_n, 1), 3),
        "verdict_accuracy_baseline": round(base_ok / max(base_n, 1), 3),
        "inherit_accuracy": round(inherit_ok / max(inherit_n, 1), 3),
        "leaks": leaks,
        "rows": rows,
    }
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=CASES)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    out = run(a.cases)
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    print(f"轮数 {out['n']}")
    print(f"判定正确（有记忆）   {out['verdict_accuracy_memory']:.0%}")
    print(f"判定正确（无记忆）   {out['verdict_accuracy_baseline']:.0%}")
    print(f"事实继承准确         {out['inherit_accuracy']:.0%}")
    print(f"跨会话泄漏           {len(out['leaks'])} 条")
    for r in out["rows"]:
        mark = "✓" if r["verdict"] == r["expect"] else "✗"
        print(f"  {mark} {r['session']:6} {r['q']:24} 得到 {r['verdict']:8} 期望 {r['expect']}")


if __name__ == "__main__":
    main()
