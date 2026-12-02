"""评测报告合规校验：报告必须符合 `eval/METRICS.json` 的冻结口径。

用法：
    python -m tools.eval_freeze --check eval/reports/dev-0324.json
    python -m tools.eval_freeze --spec eval/METRICS.json --check report.json

退出码：0 合规；2 有硬违规（分母不对、红线被破、缺配置标签）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SPEC = Path("eval/METRICS.json")


def load(p: str | Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def check(report: dict, spec: dict) -> tuple[list[str], list[str]]:
    """返回 (errors, warnings)。"""
    errors: list[str] = []
    warns: list[str] = []

    splits = report.get("splits") or []
    if len(splits) != 1:
        warns.append(f"报告覆盖多个 split（{splits}），本校验只按单 split 判分母")
    split = splits[0] if splits else "dev"

    rows = report.get("rows") or []
    expected = (spec.get("protocol", {}).get("splits") or {}).get(split)
    if expected is None:
        errors.append(f"未知 split：{split}（冻结口径里没有这个 split 的题数）")
    elif len(rows) != expected:
        errors.append(f"M1 分母不对：rows={len(rows)}，冻结值={expected}（分母不许条件化）")

    if not report.get("corpus"):
        errors.append("缺语料标签 corpus（无法追溯到哪版语料）")
    if report.get("rerank") is None:
        errors.append("缺配置标签 rerank（0/1）")

    neg = report.get("negatives") or {}
    if neg:
        answered = neg.get("neg_answered")
        if answered not in (0, None):
            errors.append(f"红线被破：域内无政策/域外被答 {answered} 条")
        if neg.get("no_policy_refused") != neg.get("no_policy_n"):
            errors.append(
                f"域内无政策未全拒：{neg.get('no_policy_refused')}/{neg.get('no_policy_n')}"
            )
        if neg.get("oos_refused") != neg.get("oos_n"):
            errors.append(f"域外未全拒：{neg.get('oos_refused')}/{neg.get('oos_n')}")
    else:
        warns.append("报告没有 negatives 段：无法校验 M2 红线")

    m = (report.get("metrics") or report.get("summary") or {})
    for key in ("m1a", "m1b"):
        if key not in m and key not in report:
            warns.append(f"缺 {key}（冻结口径 v3.1 要求文档级与条款级同时报）")

    if "false_refused" not in report or "n_live" not in report:
        warns.append("缺误拒/可核对分母（M2 第一格无法核对）")

    if "latency" not in report and "cost" not in report:
        warns.append("缺 C1/C2 成本数据（冻结口径要求报 P50/P95 与 tokens/题）")

    clar = report.get("clarify")
    if clar is None:
        warns.append("缺 clarify 计数（追问与误拒必须分开报）")

    return errors, warns


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", default="", help="evalkit 报告 JSON")
    ap.add_argument("--check-latest", action="store_true", help="校验 eval/reports 下最新一份报告")
    ap.add_argument("--spec", default=str(SPEC))
    args = ap.parse_args(argv)
    if args.check_latest:
        files = sorted(Path("eval/reports").glob("*.json"), key=lambda x: x.stat().st_mtime)
        if not files:
            print("没有报告可校验（先跑 evalkit.run）")
            return 0
        args.check = str(files[-1])
    if not args.check:
        ap.error("需要 --check 或 --check-latest")

    spec = load(args.spec)
    report = load(args.check)
    errors, warns = check(report, spec)

    print(f"spec {spec.get('version')} · {args.check}")
    for w in warns:
        print(f"  [warn] {w}")
    for e in errors:
        print(f"  [FAIL] {e}")
    if errors:
        print(f"不合规：{len(errors)} 项硬违规")
        return 2
    print(f"合规（{len(warns)} 条提醒）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
