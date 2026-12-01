"""人工复核回流：导出待标注表、导入标注、算一致性。

用法：
    python -m tools.eval_review export --kind citation
    python -m tools.eval_review import --kind citation eval/review/citation.csv
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

SRC = {"citation": Path("eval/citation_sample.csv")}
LABELS = Path("eval/labels")


def _cohen_kappa(pairs: list[tuple[int, int]]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    po = sum(1 for a, b in pairs if a == b) / n
    pa = sum(1 for a, _ in pairs if a) / n
    pb = sum(1 for _, b in pairs if b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def export(kind: str) -> int:
    src = SRC[kind]
    if not src.exists():
        raise SystemExit(f"没有 {src}；先跑 python -m tools.eval_citation --sample 50")
    out = Path("eval/review") / f"{kind}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(src.open(encoding="utf-8")))
    fields = list(rows[0].keys()) if rows else ["qid", "sentence", "citation", "quote", "rater_a", "rater_b"]
    for f in ("rater_a", "rater_b"):
        if f not in fields:
            fields.append(f)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            r.setdefault("rater_a", "")
            r.setdefault("rater_b", "")
            w.writerow(r)
    print(f"导出 {len(rows)} 行 → {out}（rater_a/b 填 1=支撑 / 0=不支撑）")
    return 0


def _to_int(x: str) -> int | None:
    x = (x or "").strip().lower()
    if x in ("1", "y", "yes", "support", "true"):
        return 1
    if x in ("0", "n", "no", "unsupported", "false"):
        return 0
    return None


def do_import(kind: str, path: str) -> int:
    rows = list(csv.DictReader(Path(path).open(encoding="utf-8")))
    pairs, kept = [], []
    for r in rows:
        a, b = _to_int(r.get("rater_a", "")), _to_int(r.get("rater_b", ""))
        if a is None or b is None:
            continue
        pairs.append((a, b))
        kept.append({"qid": r.get("qid"), "sentence": r.get("sentence"), "rater_a": a, "rater_b": b})
    LABELS.mkdir(parents=True, exist_ok=True)
    out = LABELS / f"{kind}.jsonl"
    out.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in kept) + "\n", "utf-8")
    if len(pairs) < 2:
        print(f"有效标注 {len(pairs)} 条（至少 2 条才算 κ）→ {out}")
        return 0
    both = sum(1 for a, b in pairs if a and b)
    print(f"有效标注 {len(pairs)} 条 · 双标一致 {both}/{len(pairs)} · Cohen's κ = {_cohen_kappa(pairs)} → {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["export", "import"])
    ap.add_argument("path", nargs="?", default="")
    ap.add_argument("--kind", default="citation", choices=sorted(SRC))
    a = ap.parse_args(argv)
    if a.action == "export":
        return export(a.kind)
    if not a.path:
        ap.error("import 需要 CSV 路径")
    return do_import(a.kind, a.path)


if __name__ == "__main__":
    raise SystemExit(main())
