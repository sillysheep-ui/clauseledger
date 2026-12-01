"""语义判定：让模型判"这条证据相不相关、够不够回答"。

和 `decide()` 的关系：这里的输出**替代**分数阈值当判据（分数只做召回），
但模型不产生任何数字结论——它只打标签、说理由、说缺什么。

三条纪律：
1. 给模型的候选固定编号（E1..En），它只能说编号，不能自己编；
2. 输出是 JSON，解析失败就当模型没参与，退回原来的阈值判据；
3. 判决结果写进 `Answer.grades`，审计里能看到"为什么这题敢答/不敢答"。
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from app.answer.generate import API, MODEL, api_key
from app.llm import ledger

CACHE = Path(os.environ.get("CLAUSELEDGER_GRADE_CACHE", "data/cache/grade.json"))
TIMEOUT = float(os.environ.get("CLAUSELEDGER_GRADE_TIMEOUT", "30"))
# 不设窗口上限：判据要看到装配后上下文里可能出现的全部候选。
K = int(os.environ.get("CLAUSELEDGER_GRADE_K", "0"))
ITEM_CAP = int(os.environ.get("CLAUSELEDGER_GRADE_ITEM_CAP", "1200"))

SYSTEM = """你是政策检索的评审。给定一个问题与若干候选条款，判断它们能不能支撑回答。

对每个候选给一个标签：
- relevant：直接回答或支撑问题的某一部分（能引用它下结论）
- partial：相关，但只覆盖问题的一部分或只给背景
- irrelevant：同主题，但不能用来回答这个问题

然后给整体决定：
- answer：至少一条 relevant，且足以回答
- ask：需要提问者的具体信息（学历/年限/身份等）才能定
- refuse：没有一条能支撑回答

只输出 JSON：
{"items":[{"id":"E1","label":"relevant","reason":"不超过15字"}],
 "decision":"answer|ask|refuse","missing":["还需要什么信息"],"reason":"不超过30字"}"""


@dataclass
class Judgement:
    labels: dict[str, str] = field(default_factory=dict)   # E1 -> relevant/partial/irrelevant
    decision: str = "answer"                               # answer | ask | refuse
    missing: list[str] = field(default_factory=list)
    reason: str = ""
    cached: bool = False

    def to_dict(self) -> dict:
        return {"labels": self.labels, "decision": self.decision,
                "missing": self.missing, "reason": self.reason}


def enabled() -> bool:
    return os.environ.get("CLAUSELEDGER_GRADE", "1") not in ("", "0", "false", "no") and bool(api_key())


def _key(query: str, texts: list[str]) -> str:
    h = hashlib.sha256(query.encode())
    for t in texts:
        h.update(t[:160].encode())
    return h.hexdigest()[:24]


def _cache_get(k: str) -> dict | None:
    if os.environ.get("CLAUSELEDGER_EVAL_TRIAL"):
        return None
    if not CACHE.exists():
        return None
    try:
        return json.loads(CACHE.read_text("utf-8")).get(k)
    except Exception:  # noqa: BLE001
        return None


def _cache_put(k: str, v: dict) -> None:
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


def _call(messages: list[dict]) -> str:
    t0 = time.perf_counter()
    r = httpx.post(
        API,
        headers={"Authorization": f"Bearer {api_key()}", "Content-Type": "application/json"},
        json={"model": MODEL, "messages": messages, "temperature": 0,
              "response_format": {"type": "json_object"}},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    j = r.json()
    ledger.record("grade", MODEL, j.get("usage"), (time.perf_counter() - t0) * 1000)
    return j["choices"][0]["message"]["content"]


def parse(text: str) -> dict | None:
    t = text.strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        return json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        return None


def judge(query: str, hits: list) -> Judgement | None:
    """hits: 带 .clause 的候选（已按分数排序）。模型不可用/解析失败返回 None。"""
    pool = hits[:K] if K else hits
    cand = [h for h in pool if getattr(h, "clause", None) is not None]
    if not cand:
        return None
    lines = []
    for n, h in enumerate(cand, 1):
        c = h.clause
        body = c.text
        if len(body) > ITEM_CAP:
            body = body[:ITEM_CAP] + "…（以下截断）"
        lines.append(f"[E{n}] 《{c.doc_no}》{' / '.join(c.path)}（第 {c.page} 页）\n{body}")
    key = _key(query, [h.clause.text for h in cand])
    cached = _cache_get(key)
    if cached is not None:
        jd = Judgement(labels=cached.get("labels", {}),
                       decision=cached.get("decision", "answer"),
                       missing=cached.get("missing", []), reason=cached.get("reason", ""),
                       cached=True)
        return jd
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"【问题】{query}\n\n【候选条款】\n" + "\n\n".join(lines)}]
    try:
        data = parse(_call(messages))
    except Exception:  # noqa: BLE001 - 模型失败就当没参与，退回阈值判据
        return None
    if not data:
        return None
    labels = {str(i.get("id", "")).upper(): str(i.get("label", "")).lower()
              for i in data.get("items", []) if isinstance(i, dict)}
    decision = str(data.get("decision", "answer")).lower()
    if decision not in ("answer", "ask", "refuse"):
        decision = "answer"
    jd = Judgement(labels=labels, decision=decision,
                   missing=[str(m) for m in (data.get("missing") or [])][:5],
                   reason=str(data.get("reason", ""))[:120])
    _cache_put(key, jd.to_dict())
    return jd


def reorder(hits: list, labels: dict[str, str]) -> list:
    """relevant 前移，其余保持原序——模型只调"先看哪条"，不改过滤。"""
    if not labels:
        return hits
    order = {"relevant": 0, "partial": 1, "irrelevant": 2}
    tagged = []
    for n, h in enumerate(hits, 1):
        tagged.append((order.get(labels.get(f"E{n}", "partial"), 1), n, h))
    return [h for _, _, h in sorted(tagged, key=lambda x: (x[0], x[1]))]
