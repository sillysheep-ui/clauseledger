"""画一张一页架构图：离线面 / 在线面 / 证据链 / 评测面。输出 SVG，PNG 用 Playwright 截。"""
from __future__ import annotations

from pathlib import Path

W, H = 1160, 700
INK, MUT, LINE = "#111827", "#6b7280", "#d1d5db"
GREEN, AMBER, BLUE = "#0f766e", "#b45309", "#1d4ed8"


def box(x, y, w, h, title, sub="", *, fill="#fff", stroke=LINE, color=INK):
    parts = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}"/>',
             f'<text x="{x + 12}" y="{y + 22}" font-size="13" font-weight="600" fill="{color}">{title}</text>']
    if sub:
        for i, line in enumerate(sub.split("\n")):
            parts.append(f'<text x="{x + 12}" y="{y + 40 + i * 14}" font-size="11" fill="{MUT}">{line}</text>')
    return "".join(parts)


def arrow(x1, y1, x2, y2, *, color=LINE, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.4"{d}/>'
            f'<path d="M{x2 - 6},{y2 - 4} L{x2},{y2} L{x2 - 6},{y2 + 4}" fill="none" stroke="{color}" stroke-width="1.4"/>')


def label(x, y, text, *, size=12, color=INK, weight="600", anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{text}</text>'


def build() -> str:
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#fcfcfb"/>']

    # 标题
    p.append(label(36, 40, "ClauseLedger · 一页架构", size=18))
    p.append(label(36, 62, "离线面把政策变成可引用的条款；在线面把问题变成可审计的判定。判定与措辞分离。", size=12, color=MUT, weight="400"))

    # 离线面
    p.append(label(36, 100, "离线面（可重算）", size=12, color=GREEN))
    offline = [("采集 watch", "栏目快照 / 每日增量"), ("原件 raw", "sha256 命名\n不改字节"),
               ("解析", "HTML/PDF\n扫描件/表格"), ("条款", "七级编号\n页 + 字符区间"),
               ("时效", "区间 + 延期链\nas-of"), ("索引", "BM25 + dense\n+ cross-encoder")]
    x, y, bw, bh, gap = 36, 116, 168, 74, 16
    for i, (t, s) in enumerate(offline):
        p.append(box(x + i * (bw + gap), y, bw, bh, t, s))
        if i:
            p.append(arrow(x + i * (bw + gap) - gap + 2, y + bh / 2, x + i * (bw + gap) - 4, y + bh / 2))
    p.append(label(36, 214, "每一层都可重算：raw → processed → index，证据永远在原始字节里。", size=11, color=MUT, weight="400"))

    # 在线面
    p.append(label(36, 262, "在线面（11 步，可恢复）", size=12, color=BLUE))
    online = [("问题", ""), ("coverage", "地区闸"), ("retrieve", "混合召回"), ("judge", "规则表\n四态+区间"),
              ("gate ①", "不确定才停"), ("compose", "装配证据"), ("verify", "引用+数字"), ("gate ②", "写前批准"),
              ("act", "幂等键")]
    x2, y2, bw2, bh2, gap2 = 36, 278, 112, 78, 8
    for i, (t, s) in enumerate(online):
        fill = "#fff7ed" if t.startswith("gate") else "#fff"
        p.append(box(x2 + i * (bw2 + gap2), y2, bw2, bh2, t, s, fill=fill))
        if i:
            p.append(arrow(x2 + i * (bw2 + gap2) - gap2 + 2, y2 + bh2 / 2, x2 + i * (bw2 + gap2) - 4, y2 + bh2 / 2))
    p.append(label(36, 386, "停下的位置就是状态：run/step 落 SQLite，kill -9 后从这一步重入；写操作按条幂等。",
                   size=11, color=MUT, weight="400"))

    # 证据链
    p.append(label(36, 434, "证据链（每一跳都能点回原文）", size=12, color=AMBER))
    chain = ["回答句", "判定", "规则项", "条款", "页码 + 字符区间", "原件 sha256"]
    for i, t in enumerate(chain):
        bx = 36 + i * 152
        p.append(box(bx, 450, 140, 40, t, "", fill="#fffbeb", stroke="#fcd34d"))
        if i:
            p.append(arrow(bx - 12 + 2, 470, bx - 2, 470))
    p.append(label(36, 512, "claim → judgement → rule → clause → bytes：面试时可以顺着这条链往下点。",
                   size=11, color=MUT, weight="400"))

    # 评测面
    p.append(label(36, 560, "评测面（冻结、可门禁）", size=12, color="#7c3aed"))
    p.append(box(36, 576, 300, 86, "四层口径", "AEC 证据覆盖 · 拒答 2×2\n判定混淆矩阵 · 行为断言 6 条",
                 fill="#faf5ff", stroke="#e9d5ff"))
    p.append(box(360, 576, 300, 86, "冻结集", "dev 114 · test 48 · holdout 30\n负样本 12 + 18",
                 fill="#faf5ff", stroke="#e9d5ff"))
    p.append(box(684, 576, 300, 86, "门禁", "误答 = 0 · 拒答 100%\nAEC 不低于基线 5pp",
                 fill="#faf5ff", stroke="#e9d5ff"))
    p.append(label(1008, 618, "每一条都能\n单独跑、单独关", size=11, color=MUT, weight="400"))

    p.append("</svg>")
    return "".join(p)


def main() -> None:
    out = Path("docs/design/architecture.svg")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
