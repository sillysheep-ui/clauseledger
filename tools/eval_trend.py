"""趋势表：把 eval/runs/*/summary.json 收成一张 markdown。

用法：python -m tools.eval_trend [--out docs/EVAL-TREND.md] [--limit 20]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def rows(limit: int = 20) -> list[dict]:
    out = []
    for p in sorted(Path("eval/runs").glob("*/summary.json")):
        try:
            s = json.loads(p.read_text("utf-8"))
        except Exception:  # noqa: BLE001
            continue
        man = s.get("manifest") or {}
        tag, m1 = None, None
        for t in ("full", "smoke"):
            if t in (s.get("m1") or {}):
                tag, m1 = t, s["m1"][t]
                break
        cost = s.get("cost") or {}
        c1 = ((cost.get("tokens_in", 0) + cost.get("tokens_out", 0)) / m1["n"]) if (m1 and cost.get("calls")) else None
        out.append({
            "dir": p.parent.name, "at": man.get("started_at", "")[:16], "git": (man.get("git_sha") or "")[:8],
            "dirty": man.get("git_dirty"), "cfg": s.get("cfg", ""), "corpus": man.get("corpus_hash", ""),
            "suite": tag, "m1": (m1 or {}).get("aec"), "n": (m1 or {}).get("n"),
            "m3": (s.get("m3") or {}).get("accuracy"), "m4": f"{(s.get('m4') or {}).get('passed', '')}/{(s.get('m4') or {}).get('n', '')}",
            "c1": c1,
        })
    return out[-limit:]


def render(rs: list[dict]) -> str:
    lines = ["# 评测趋势", "", "| 时间 | 代码 | 配置 | 套件 | M1 | M3 | M4 | C1 tok/题 |", "|---|---|---|---|---|---|---|---|"]
    for r in rs:
        dirty = "+dirty" if r["dirty"] else ""
        m1 = f"{r['m1']:.0%}（n={r['n']}）" if r["m1"] is not None else "—"
        m3 = f"{r['m3']:.0%}" if r["m3"] is not None else "—"
        c1 = f"{r['c1']:.0f}" if r["c1"] is not None else "—"
        lines.append(f"| {r['at']} | `{r['git']}`{dirty} | {r['cfg']} | {r['suite']} | {m1} | {m3} | {r['m4']} | {c1} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/EVAL-TREND.md")
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args(argv)
    rs = rows(a.limit)
    md = render(rs)
    Path(a.out).write_text(md, "utf-8")
    print(md)
    print(f"写到 {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
