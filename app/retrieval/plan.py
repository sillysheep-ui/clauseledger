"""多跳检索：模型说"还缺什么"，系统补检索并合并证据。

和 `grade.py` 的分工：grade 判"这轮够不够"，plan 判"不够的话再查什么"。
两条纪律：

1. 模型只产出**检索用的查询串**，不产出结论、不自造文号；
2. 补检索的结果必须走同一条 `search_result` 管线（同过滤、同排序、同 as_of），
   否则第二轮的证据和第一轮不是同一个世界。

触发条件刻意保守：只在这轮判决是 ask/refuse 时补查，最多一轮、最多 3 条子查询；
补查后重新判一次，如果还是不够，就按第一轮的判决回（不无限追）。
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import httpx

from app.answer.generate import API, MODEL, api_key
from app.llm import ledger

CACHE = Path(os.environ.get("CLAUSELEDGER_PLAN_CACHE", "data/cache/plan.json"))
TIMEOUT = float(os.environ.get("CLAUSELEDGER_PLAN_TIMEOUT", "30"))
MAX_Q = int(os.environ.get("CLAUSELEDGER_PLAN_MAX", "3"))

SYSTEM = """你是政策检索的规划器：第一轮检索不足以回答这个问题，请给出最多 3 条补充查询。

规则：
- 每条是一个**可以直接拿去检索政策**的短语，用政策语言（如"缴费年限 计算"、"申领材料"、"办理渠道"）；
- 不要复述原问题，不要整句，不要包含用户个人信息；
- 每条补一个缺口：缺材料、缺条件、缺计算口径、缺办理部门；
- 只输出 JSON：{"queries":[{"q":"...","why":"补什么缺口"}]}"""


def enabled() -> bool:
    return os.environ.get("CLAUSELEDGER_PLAN", "1") not in ("", "0", "false", "no") and bool(api_key())


def _key(query: str, hits: list, decision: str) -> str:
    h = hashlib.sha256(f"{decision}|{query}".encode())
    for x in hits[:3]:
        c = getattr(x, "clause", None)
        h.update((c.text[:120] if c else "").encode())
    return h.hexdigest()[:24]


def _cache_get(k: str) -> list | None:
    if os.environ.get("CLAUSELEDGER_EVAL_TRIAL"):
        return None
    if not CACHE.exists():
        return None
    try:
        return json.loads(CACHE.read_text("utf-8")).get(k)
    except Exception:  # noqa: BLE001
        return None


def _cache_put(k: str, v: list) -> None:
    if os.environ.get("CLAUSELEDGER_EVAL_TRIAL"):
        return
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    if CACHE.exists():
        try:
            data = json.loads(CACHE.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
    data[k] = v
    CACHE.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def parse(text: str) -> list[dict]:
    t = (text or "").strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return []
    try:
        data = json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        return []
    out = []
    for q in data.get("queries") or []:
        if isinstance(q, dict) and str(q.get("q") or "").strip():
            out.append({"q": str(q["q"]).strip()[:60], "why": str(q.get("why") or "")[:40]})
    return out[:MAX_Q]


def plan(query: str, hits: list, judgement) -> list[dict]:
    """返回最多 3 条补充查询；模型不可用/无缺口时返回 []。"""
    if not enabled():
        return []
    missing = list(getattr(judgement, "missing", []) or [])
    reason = getattr(judgement, "reason", "") or ""
    key = _key(query, hits, getattr(judgement, "decision", ""))
    cached = _cache_get(key)
    if cached is not None:
        return cached
    lines = []
    for n, h in enumerate(hits[:4], 1):
        c = getattr(h, "clause", None)
        if c is None:
            continue
        lines.append(f"[E{n}] 《{c.doc_no}》{' / '.join(c.path)}：{c.text[:120]}")
    user = (f"【问题】{query}\n【这轮缺口】{'、'.join(missing) or reason or '证据不足以回答'}"
            f"\n【已有候选】\n" + "\n".join(lines))
    t0 = time.perf_counter()
    try:
        r = httpx.post(
            API,
            headers={"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json"},
            json={"model": MODEL, "temperature": 0,
                  "messages": [{"role": "system", "content": SYSTEM},
                               {"role": "user", "content": user}],
                  "response_format": {"type": "json_object"}},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        _j = r.json()
        ledger.record("plan", MODEL, _j.get("usage"), (time.perf_counter() - t0) * 1000)
        qs = parse(_j["choices"][0]["message"]["content"])
    except Exception:  # noqa: BLE001
        return []
    qs = [q for q in qs if q["q"] and q["q"] != query][:MAX_Q]
    _cache_put(key, qs)
    return qs


def merge(base: list, extra: list, limit: int = 10) -> list:
    """按条款 id 去重合并，保持先后顺序（第一轮在前）。"""
    seen, out = set(), []
    for h in list(base) + list(extra):
        c = getattr(h, "clause", None)
        cid = getattr(c, "id", None) if c is not None else None
        if cid is not None and cid in seen:
            continue
        if cid is not None:
            seen.add(cid)
        out.append(h)
        if len(out) >= limit:
            break
    return out
