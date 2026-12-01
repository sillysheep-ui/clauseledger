"""评测门禁：把 run bundle 里的数字变成退出码。

读 `eval/LATEST`（或指定 run 目录）下的 summary.json：
  硬规则（exit 2）：
    * 误答 = 0（域内无政策 / 域外被答）
    * 两类拒答必须 100%
    * 判定 critical_false_satisfied = 0
    * 行为断言全过
    * 冻结校验无硬违规
  软规则（exit 3，`--allow-regress` 可放行并记警告）：
    * M1 不低于基线 5pp（按 split+配置）
    * 判定准确率 ≥ 90%
    * C1（token/题）不高于基线 30%

基线在 eval/baseline.json（v2，按 split:cfg 分组）。`--update-baseline --reason "..."`
显式更新，并把 git sha 与时间写进去。
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

BASELINE = Path("eval/baseline.json")
LATEST = Path("eval/LATEST")
TOL_AEC = 0.05
TOL_COST = 0.30
MIN_JUDGE = 0.90


def load_json(p: Path) -> dict:
    return json.loads(p.read_text("utf-8"))


def load_baseline() -> dict:
    if not BASELINE.exists():
        return {"version": 2, "entries": {}}
    raw = load_json(BASELINE)
    if "entries" in raw:
        return raw
    # 旧格式 {aec,n,source} → v2
    old = {"m1": raw.get("aec"), "n": raw.get("n"), "git": "unknown", "at": "unknown"}
    return {"version": 2, "entries": {"dev:rr1-gr0-pl0": old}}


def pick_report(summary: dict) -> tuple[str, dict] | tuple[None, None]:
    m1 = summary.get("m1") or {}
    for tag in ("full", "smoke"):
        if tag in m1:
            return tag, m1[tag]
    return None, None


def main(argv: list[str] | None = None, test_summary: dict | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="?", default="", help="run 目录（默认 eval/LATEST）")
    ap.add_argument("--allow-regress", action="store_true")
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--reason", default="")
    args = ap.parse_args(argv)

    run_dir = Path(args.run) if args.run else Path(LATEST.read_text("utf-8").strip())
    summary = test_summary or load_json(run_dir / "summary.json")
    hard: list[str] = []
    soft: list[str] = []
    warnings: list[str] = []

    tag, m1 = pick_report(summary)
    if m1 is None:
        hard.append("找不到 full/smoke 报告（M1 缺失）")
    cfg = summary.get("cfg", "rr1-gr0-pl0")
    split = "dev"

    # ---- 硬规则
    for t, m2 in (summary.get("m2") or {}).items():
        answered = m2.get("neg_answered", 0)
        if answered:
            hard.append(f"[{t}] 误答 {answered} 条（必须 0）")
        if m2.get("no_policy_refused") != m2.get("no_policy_n"):
            hard.append(f"[{t}] 域内无政策拒答 {m2.get('no_policy_refused')}/{m2.get('no_policy_n')}，必须全拒")
        if m2.get("oos_refused") != m2.get("oos_n"):
            hard.append(f"[{t}] 域外拒答 {m2.get('oos_refused')}/{m2.get('oos_n')}，必须全拒")
    m3 = summary.get("m3") or {}
    if m3 and m3.get("critical"):
        hard.append(f"判定红线：critical_false_satisfied={m3['critical']}")
    m4 = summary.get("m4") or {}
    if m4 and m4.get("passed") != m4.get("n"):
        hard.append(f"行为断言 {m4.get('passed')}/{m4.get('n')}：{m4.get('failed')}")
    freeze = summary.get("freeze") or {}
    if "freeze" in summary and freeze.get("exit") not in (0, None):
        hard.append("冻结校验不合规（见 logs/freeze.log）")

    # ---- 软规则
    baseline = load_baseline()
    key = f"{split}:{cfg}"
    base = (baseline.get("entries") or {}).get(key)
    if m1 is not None:
        if m1["n"] < 50:
            warnings.append(f"M1 样本只有 {m1['n']} 题（smoke），不与基线比较")
        elif base and base.get("m1") is not None:
            if m1["aec"] < base["m1"] - TOL_AEC:
                soft.append(f"M1 {m1['aec']:.0%} 比基线 {base['m1']:.0%} 低超过 {TOL_AEC:.0%}")
        elif m1["n"] >= 50:
            warnings.append(f"基线里没有 {key}，跳过 M1 对比")
        if args.update_baseline:
            baseline.setdefault("entries", {})[key] = {
                "m1": round(m1["aec"], 4), "n": m1["n"],
                "m3": (summary.get("m3") or {}).get("accuracy"),
                "c1": round(((summary.get("cost") or {}).get("tokens_in", 0)
                             + (summary.get("cost") or {}).get("tokens_out", 0)) / max(m1["n"], 1), 1),
                "git": (summary.get("manifest") or {}).get("git_sha", "unknown")[:10],
                "at": datetime.now().strftime("%Y-%m-%d"),
                "reason": args.reason or "",
            }
            BASELINE.write_text(json.dumps(baseline, ensure_ascii=False, indent=1), "utf-8")
            print(f"基线已更新 {key}: M1 {m1['aec']:.0%}（n={m1['n']}）")
            return 0
    if m3 and m3.get("accuracy") is not None and m3["accuracy"] < MIN_JUDGE:
        soft.append(f"判定准确率 {m3['accuracy']:.0%} < {MIN_JUDGE:.0%}")
    cost = summary.get("cost") or {}
    if base and base.get("c1") and cost.get("calls"):
        c1 = (cost["tokens_in"] + cost["tokens_out"]) / max((m1 or {}).get("n", 1), 1)
        if c1 > base["c1"] * (1 + TOL_COST):
            soft.append(f"C1 {c1:.0f} tok/题 比基线 {base['c1']:.0f} 高超过 {TOL_COST:.0%}")

    for w in warnings:
        print(f"[warn] {w}")
    for h in hard:
        print(f"[FAIL] {h}")
    for s in soft:
        print(f"[{ 'WARN' if args.allow_regress else 'FAIL'}] {s}")
    ok = not hard and (not soft or args.allow_regress)
    print("\n" + ("PASS" if ok else "FAIL") + f"（run {run_dir}）")
    if hard:
        return 2
    if soft and not args.allow_regress:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
