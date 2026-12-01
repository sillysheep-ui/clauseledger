"""模型判定：官方答案能不能被这批判据支撑（用于"答案非原文"的那批题）。

和 M1（4-gram 字面覆盖）互补：
- M1 只认"原句出现"，官方答案若是改写就判负；
- 这里让模型逐条核对答案里的关键事实/条件/数字，并要求它只能用 E# 编号指证。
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

CACHE = Path(os.environ.get("CLAUSELEDGER_SUPPORT_CACHE", "data/cache/support.json"))
TIMEOUT = float(os.environ.get("CLAUSELEDGER_SUPPORT_TIMEOUT", "40"))
# 不设默认开关：由调用方显式导入；单测里 monkeypatch api_key 即可。
SYSTEM = """你在核对一份官方答复能否被给定条款支撑。

步骤：
1. 把官方答复拆成关键事实/条件/数字（最多 6 条）；
2. 对每条，判断有没有条款能支撑（只能引用 E 编号，不能编造）；
3. 给整体结论：
   - supported：关键事实都能被支撑（允许措辞不同）
   - partial：部分能支撑，或只支撑了次要部分
   - unsupported：关键事实没有条款支撑

只输出 JSON：
{"claims":[{"text":"关键事实","by":["E1"],"ok":true}],
 "label":"supported|partial|unsupported",
 "missing":["没有支撑的关键事实"],"reason":"不超过30字"}"""


def _key(question: str, answer: str, ev: list[dict]) -> str:
    h = hashlib.sha256()
    h.update(question.encode()); h.update(answer.encode())
    for e in ev:
        h.update((e.get("eid", "") + e.get("text", ""))[:800].encode())
    return h.hexdigest()[:20]


def _cache() -> dict:
    try:
        return json.loads(CACHE.read_text("utf-8"))
    except Exception:
        return {}


def _save(c: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(c, ensure_ascii=False), "utf-8")


def judge(question: str, answer: str, evidence: list[dict], *, cache: bool = True) -> dict:
    """返回 {"label","claims","missing","reason","cached"}；失败返回 label=unknown。"""
    key = _key(question, answer, evidence)
    memo = _cache()
    if cache and key in memo:
        return {**memo[key], "cached": True}

    ev_lines = "\n".join(
        f"[{e['eid']}] {e.get('citation', '')}\n{e.get('text', '')[:800]}" for e in evidence[:30]
    )
    user = f"问题：{question}\n\n官方答复：{answer}\n\n候选条款：\n{ev_lines}"
    t0 = time.time()
    try:
        r = httpx.post(
            API,
            headers={"Authorization": f"Bearer {api_key()}"},
            json={"model": MODEL, "temperature": 0,
                  "messages": [{"role": "system", "content": SYSTEM},
                               {"role": "user", "content": user}],
                  "response_format": {"type": "json_object"}},
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        usage = data.get("usage") or {}
        ledger.record("support", MODEL, usage, int((time.time() - t0) * 1000))
        obj = json.loads(data["choices"][0]["message"]["content"])
        out = {"label": obj.get("label", "unknown"),
               "claims": obj.get("claims") or [],
               "missing": obj.get("missing") or [],
               "reason": (obj.get("reason") or "")[:60]}
    except Exception as exc:  # 模型不可用就当没测，不伪造
        return {"label": "unknown", "claims": [], "missing": [], "reason": f"error: {exc}"[:60]}
    if cache:
        memo[key] = out
        _save(memo)
    return {**out, "cached": False}
