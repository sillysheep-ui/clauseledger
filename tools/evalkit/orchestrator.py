"""评测编排器：一次跑完一套评测，产出一个可追溯的 run bundle。

用法：
    python -m tools.evalkit --set pr
    python -m tools.evalkit --set nightly --trials 3
    python -m tools.evalkit --only judge,behavior --dry-run

产物（eval/runs/<stamp>/）：
    manifest.json   代码/语料/开关/模型/口径版本
    summary.json    跨套件主表
    summary.md      给人看的一页
    suites/*.json   每个套件的原始结果
    logs/*.log      每个套件的完整输出
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from tools.evalkit import suites as SU

ROOT = Path.cwd()
RUNS = ROOT / "eval" / "runs"
LATEST = ROOT / "eval" / "LATEST"


# ---------------------------------------------------------------- manifest
def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except Exception:  # noqa: BLE001 - 缺 git 时不能让评测挂掉
        return ""


def _sha_bytes(p: Path, limit: int | None = None) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        h.update(f.read(limit) if limit else f.read())
    return h.hexdigest()


def corpus_hash() -> str:
    stats = ROOT / "data/index/stats.json"
    clauses = ROOT / "data/index/clauses.jsonl"
    if not stats.exists() or not clauses.exists():
        return "nocorpus"
    h = hashlib.sha256()
    h.update(stats.read_bytes())
    h.update(_sha_bytes(clauses, 1_000_000).encode())
    return h.hexdigest()[:12]


def manifest() -> dict:
    spec = ROOT / "eval/METRICS.json"
    spec_version = "unknown"
    if spec.exists():
        try:
            spec_version = json.loads(spec.read_text("utf-8")).get("version", "unknown")
        except Exception:  # noqa: BLE001
            pass
    return {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "git_sha": _git("rev-parse", "HEAD") or "nogit",
        "git_dirty": bool(_git("status", "--porcelain")),
        "corpus_hash": corpus_hash(),
        "spec_version": spec_version,
        "python": sys.version.split()[0],
        "flags": {k: v for k, v in sorted(os.environ.items()) if k.startswith("CLAUSELEDGER_")},
        "model_ids": {
            "answer": os.environ.get("CLAUSELEDGER_MODEL", "deepseek-chat"),
            "rerank": os.environ.get("CLAUSELEDGER_RERANK_MODEL", "bge-reranker-v2-m3"),
        },
        "cwd": str(ROOT),
    }


# ---------------------------------------------------------------- running
def _env(run_dir: Path, trial: int = 0) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    env["EVAL_RUN_DIR"] = str(run_dir)
    if trial:
        # 让每次 trial 绕开 LLM 缓存：否则三次重复读到同一份模型输出，pass^k 恒等于 1
        env["CLAUSELEDGER_EVAL_TRIAL"] = str(trial)
    env.setdefault("LOKY_MAX_CPU_COUNT", "1")
    env.setdefault("TOKENIZERS_PARALLELISM", "false")
    return env


def _freeze_target(run_dir: Path) -> Path | None:
    """冻结校验只认 full 报告（smoke 的 10 题会违反 M1 分母）。"""
    own = run_dir / "suites" / "full.json"
    if own.exists():
        return own
    cands = sorted(Path("eval/reports").glob("*full*.json"), key=lambda p: p.stat().st_mtime)
    return cands[-1] if cands else None


def _run_once(suite: SU.Suite, run_dir: Path, tag: str, timeout: int, trial: int = 0) -> dict:
    if suite.name == "freeze":
        target = _freeze_target(run_dir)
        if target is None:
            return {"suite": suite.name, "tag": tag, "cmd": [], "exit": 0, "seconds": 0.0,
                    "stdout": "", "stderr": "skip: no full report", "skipped": "no_full_report"}
        cmd = [sys.executable, "-m", suite.module, "--check", str(target)]
    elif suite.kind == "report":
        out = run_dir / "suites" / f"{tag}.md"
        cmd = [sys.executable, "-m", suite.module, *suite.args, "--out", str(out)]
        cmd += ["--no-cache"] if os.environ.get("EVAL_NO_CACHE") == "1" else []
    else:
        cmd = [sys.executable, "-m", suite.module, *suite.args]
    t0 = time.time()
    # 重排/embedding 模型反复加载时偶发 SIGSEGV（exit -11 / 139），单次重试即可恢复。
    attempts, max_attempts = 0, 2
    while True:
        attempts += 1
        try:
            p = subprocess.run(cmd, cwd=ROOT, env=_env(run_dir, trial), capture_output=True,
                               text=True, timeout=timeout)
            rc, out_s, err_s = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as e:
            rc, out_s, err_s = 124, (e.stdout or b"").decode(errors="replace"), f"timeout>{timeout}s"
        if rc in (-11, 139) and attempts < max_attempts:
            err_s += f"\n[retry] exit={rc}，重试一次（{attempts}/{max_attempts}）"
            continue
        break
    if attempts > 1:
        err_s += f"\n[retried] 共尝试 {attempts} 次"
    secs = round(time.time() - t0, 1)
    (run_dir / "logs").mkdir(parents=True, exist_ok=True)
    (run_dir / "logs" / f"{tag}.log").write_text(f"$ {' '.join(cmd)}\n\n{out_s}\n{err_s}", "utf-8")
    return {"suite": suite.name, "tag": tag, "cmd": cmd, "exit": rc, "seconds": secs,
            "stdout": out_s, "stderr": err_s}


def _collect(suite: SU.Suite, res: dict, run_dir: Path, tag: str) -> dict:
    """把套件输出落成 suites/<tag>.json，并返回可进 summary 的摘要。"""
    data = None
    if suite.kind == "report":
        p = run_dir / "suites" / f"{tag}.json"
        if p.exists():
            data = json.loads(p.read_text("utf-8"))
    elif suite.kind == "json_stdout":
        try:
            data = json.loads(res["stdout"])
        except json.JSONDecodeError:
            data = None
    if data is not None and suite.kind != "report":
        (run_dir / "suites" / f"{tag}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    return {"tag": tag, "kind": suite.kind, "exit": res["exit"],
            "seconds": res["seconds"], "data": data,
            "tail": (res["stdout"] or res["stderr"]).strip().splitlines()[-3:]}


def _stability(reports: list[dict]) -> dict | None:
    """k 次重复：每题 aec/outcome 是否一致；报 pass^k 与稳定率。"""
    if len(reports) < 2:
        return None
    maps = []
    for r in reports:
        maps.append({row["id"]: (bool(row.get("aec")), row.get("outcome")) for row in r.get("rows", [])})
    ids = sorted(set.intersection(*[set(m) for m in maps]))
    if not ids:
        return None
    stable = sum(1 for i in ids if len({m[i] for m in maps}) == 1)
    answered = [i for i in ids if all(m[i][1] in ("answer", "clarify") for m in maps)]
    return {"k": len(reports), "n": len(ids),
            "stable": round(stable / len(ids), 3),
            "pass_k": round(stable / len(ids), 3),
            "answered": len(answered)}


def _summary(results: list[dict], man: dict, trials: int) -> dict:
    f = man.get("flags") or {}
    cfg = (f"rr{f.get('CLAUSELEDGER_RERANK', '1')}-gr{f.get('CLAUSELEDGER_GRADE', '1')}"
           f"-pl{f.get('CLAUSELEDGER_PLAN', '1')}")
    out: dict = {"manifest": man, "trials": trials, "cfg": cfg, "suites": {}}
    reports: list[dict] = []
    for r in results:
        out["suites"][r["tag"]] = {"exit": r["exit"], "seconds": r["seconds"],
                                   "skipped": r.get("skipped"), "tail": r.get("tail")}
        if r.get("skipped") or r.get("data") is None:
            continue
        d = r["data"]
        if r["tag"].startswith("full") or r["tag"].startswith("smoke"):
            reports.append(d)
        if r["tag"].startswith("full") or r["tag"].startswith("smoke"):
            rows = d.get("rows", [])
            n = len(rows)
            if n:
                live = [x for x in rows if x.get("state") != "stale_gold"]
                out.setdefault("m1a", {})[r["tag"]] = r.get("m1a") or {"hit": 0, "n": 0}
                out.setdefault("m1b", {})[r["tag"]] = r.get("m1b") or {"hit": 0, "n": 0}
                out.setdefault("m1", {})[r["tag"]] = {
                    "splits": d.get("splits"), "aec": round(sum(1 for x in rows if x.get("aec")) / n, 3), "n": n,
                    "live_n": len(live),
                    "recall5": round(sum(1 for x in live if x.get("rank") and x["rank"] <= 5) / max(len(live), 1), 3),
                    "stale": n - len(live),
                }
                neg = d.get("negatives") or {}
                out.setdefault("m2", {})[r["tag"]] = neg
                out.setdefault("m4_report", {})[r["tag"]] = {
                    "false_refused": d.get("false_refused"),
                    "false_refused_live": d.get("false_refused_live"),
                    "clarify": d.get("clarify"),
                }
        elif r["tag"] == "judge":
            out["m3"] = {"accuracy": d.get("accuracy"), "critical": d.get("critical_false_satisfied"),
                         "n": d.get("n"), "ci": d.get("accuracy_ci")}
        elif r["tag"] == "behavior":
            ok = sum(1 for x in d if x.get("ok"))
            out["m4"] = {"passed": ok, "n": len(d), "failed": [x["check"] for x in d if not x.get("ok")]}
            out["m4_rows"] = d
        elif r["tag"] == "memory":
            out["memory"] = {"memory": d.get("verdict_accuracy_memory"),
                             "baseline": d.get("verdict_accuracy_baseline"),
                             "inherit": d.get("inherit_accuracy"), "leaks": len(d.get("leaks") or [])}
        elif r["tag"] == "freeze":
            out["freeze"] = {"exit": r["exit"]}
    if reports:
        out["stability"] = _stability(reports)
    return out


def _render(summary: dict) -> str:
    man = summary["manifest"]
    lines = [
        "# 评测 run 摘要", "",
        f"- 时间：{man['started_at']}",
        f"- 代码：`{man['git_sha'][:10]}`{'+dirty' if man['git_dirty'] else ''} · 语料 `{man['corpus_hash']}` · 口径 v{man['spec_version']}",
        f"- 开关：{man['flags'] or '（默认）'}",
        "",
        "## 主指标", "",
        "| 指标 | 值 | 来源 |", "|---|---|---|",
    ]
    for tag, m in (summary.get("m1") or {}).items():
        lines.append(f"| AEC 证据覆盖（{tag}） | {m['aec']:.0%}（n={m['n']}，可核对 {m['live_n']}，stale {m['stale']}） | {tag} |")
    for tag, m in (summary.get("m1a") or {}).items():
        if m.get("n"):
            lines.append(f"| M1a 文档级召回（{tag}） | {m['hit']}/{m['n']} = {m['hit']/m['n']:.0%} | {tag} |")
    for tag, m in (summary.get("m1b") or {}).items():
        if m.get("n"):
            lines.append(f"| M1b 条款级召回（{tag}） | {m['hit']}/{m['n']} = {m['hit']/m['n']:.0%} | {tag} |")
        lines.append(f"| EvidenceRecall@5（{tag}） | {m['recall5']:.0%} | {tag} |")
    for tag, m in (summary.get("m2") or {}).items():
        lines.append(
            f"| M2 拒答（{tag}） | 域内 {m.get('no_policy_refused')}/{m.get('no_policy_n')} · "
            f"域外 {m.get('oos_refused')}/{m.get('oos_n')} | {tag} |")
    if "m3" in summary:
        m3 = summary["m3"]
        lines.append(f"| M3 判定正确率 | {m3['accuracy']:.0%}（n={m3['n']}，critical={m3['critical']}） | eval_judge |")
    if "m4" in summary:
        m4 = summary["m4"]
        lines.append(f"| M4 行为断言 | {m4['passed']}/{m4['n']} | eval_behavior |")
    st = summary.get("stability")
    if st:
        lines.append(f"| 稳定性 | 一致 {st['stable']:.0%} · pass^{st['k']} {st['pass_k']:.0%} · n={st['n']} | trials={summary['trials']} |")
    lines += ["", "## 套件", "", "| 套件 | 退出码 | 耗时 | 尾行 |", "|---|---|---|---|"]
    for tag, s in summary["suites"].items():
        tail = " / ".join(s.get("tail") or [])[:80]
        lines.append(f"| {tag} | {s['exit']} | {s['seconds']}s | {tail} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="pr", choices=["pr", "nightly", "all"])
    ap.add_argument("--only", default=None)
    ap.add_argument("--skip", default=None)
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=7200)
    ap.add_argument("--out", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-cache", action="store_true")
    args = ap.parse_args(argv)

    picked = SU.resolve(args.only, args.skip, args.set)
    if args.no_cache:
        os.environ["EVAL_NO_CACHE"] = "1"
    if args.dry_run:
        for s in picked:
            print(f"{s.name:9} {s.module} {' '.join(s.args)}  needs_corpus={s.needs_corpus}")
        return 0

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.out) if args.out else RUNS / stamp
    (run_dir / "suites").mkdir(parents=True, exist_ok=True)
    (run_dir / "logs").mkdir(parents=True, exist_ok=True)
    man = manifest()
    (run_dir / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")

    corpus_ok = man["corpus_hash"] != "nocorpus"
    results = []
    for s in picked:
        if s.name == "freeze" and _freeze_target(run_dir) is None:
            print("[skip] freeze：还没有 full 报告（冒烟报告分母不合法）", file=sys.stderr)
            results.append({"tag": s.name, "exit": 0, "seconds": 0.0, "skipped": "no_full_report"})
            continue
        if s.needs_corpus and not corpus_ok:
            print(f"[skip] {s.name}：没有语料", file=sys.stderr)
            results.append({"tag": s.name, "exit": 0, "seconds": 0.0, "skipped": "no_corpus"})
            continue
        k = args.trials if s.name in SU.TRIAL_SUITES and args.trials > 1 else 1
        for i in range(k):
            tag = s.name if k == 1 else f"{s.name}-{i + 1}"
            print(f"[run ] {tag} ...", file=sys.stderr)
            res = _run_once(s, run_dir, tag, args.timeout, trial=i if k > 1 else 0)
            collected = _collect(s, res, run_dir, tag)
            results.append(collected | {"skipped": None})
            print(f"[done] {tag} exit={res['exit']} {res['seconds']}s", file=sys.stderr)

    summary = _summary(results, man, args.trials)
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), "utf-8")
    (run_dir / "summary.md").write_text(_render(summary), "utf-8")
    if RUNS in run_dir.parents:   # 测试用临时目录不要污染 eval/LATEST
        LATEST.write_text(str(run_dir), "utf-8")

    failed = [r["tag"] for r in results if r["exit"] not in (0, None)]
    print(_render(summary))
    print(f"\n写到 {run_dir}", file=sys.stderr)
    if failed:
        print(f"\n失败套件：{', '.join(failed)}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
