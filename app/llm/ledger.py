"""模型调用的成本/延迟账本（评测用）。

原则：
  * 只在评测进程里开启（`ledger.start()`），生产路径零开销；
  * 只记元数据（caller / model / token / 毫秒 / 是否命中应用层缓存），不记 prompt 内容；
  * 用 contextvar，线程池里的调用也能归到同一次 run。
"""
from __future__ import annotations

import statistics
from contextvars import ContextVar
from dataclasses import dataclass

_STATE: ContextVar[list | None] = ContextVar("llm_ledger", default=None)


def start() -> object:
    """开始记账，返回 token（用于 stop）。"""
    return _STATE.set([])


def stop(token: object) -> list[dict]:
    rows = _STATE.get() or []
    try:
        _STATE.reset(token)  # type: ignore[arg-type]
    except ValueError:  # 跨线程 reset 会报错，忽略即可
        pass
    return rows


def record(caller: str, model: str, usage: dict | None, ms: float, cached: bool = False) -> None:
    rows = _STATE.get()
    if rows is None:
        return
    u = usage or {}
    rows.append({
        "caller": caller, "model": model,
        "tin": int(u.get("prompt_tokens") or 0),
        "tout": int(u.get("completion_tokens") or 0),
        "ms": round(float(ms), 1), "cached": bool(cached),
    })


@dataclass
class Summary:
    calls: int
    tokens_in: int
    tokens_out: int
    ms_total: float
    ms_p50: float
    ms_p95: float
    cached: int
    by_caller: dict

    def to_dict(self) -> dict:
        return {"calls": self.calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
                "ms_total": round(self.ms_total, 1), "ms_p50": round(self.ms_p50, 1),
                "ms_p95": round(self.ms_p95, 1), "cached": self.cached, "by_caller": self.by_caller}


def summarize(rows: list[dict]) -> dict:
    if not rows:
        return Summary(0, 0, 0, 0.0, 0.0, 0.0, 0, {}).to_dict()
    lat = sorted(r["ms"] for r in rows)

    def q(p: float) -> float:
        i = min(len(lat) - 1, max(0, int(round(p * (len(lat) - 1)))))
        return lat[i]

    by: dict[str, dict] = {}
    for r in rows:
        b = by.setdefault(r["caller"], {"calls": 0, "tin": 0, "tout": 0, "ms": 0.0})
        b["calls"] += 1
        b["tin"] += r["tin"]
        b["tout"] += r["tout"]
        b["ms"] = round(b["ms"] + r["ms"], 1)
    return Summary(len(rows), sum(r["tin"] for r in rows), sum(r["tout"] for r in rows),
                   sum(r["ms"] for r in rows), statistics.median(lat), q(0.95),
                   sum(1 for r in rows if r["cached"]), by).to_dict()
