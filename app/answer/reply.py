"""把卡片翻译成"对话式的回复"。

产品表面应该是问答：用户问一句，系统答一句；需要确认的，在对话里问回去；
判定依据不主动铺开——用户点"查看依据"或追问时再给。

硬约束（和 cards.py 同源）：

* 回复里的**数字只来自判定结果**（已知/标准/差距/上限），不做二次计算；
* 需要确认的项来自判定卡的 `missing`（或标准卡的 `depends_on`），
  不在对话里新增"你以为是这样"；
* 证据正文不放进来——只给条数，正文在「依据」里，避免把回复变成文章。
"""
from __future__ import annotations

import re


def _clean(items, limit: int = 3) -> list[str]:
    out = []
    for s in items or []:
        s = re.sub(r"[，,；;、]?\s*(另加|另计|加分)?\s*$", "", str(s).strip())
        if s and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def build(state, card: dict | None = None) -> dict:
    answer = getattr(state, "answer", None) or {}
    card = card or answer.get("card") or {}
    if not isinstance(card, dict):
        card = {}
    kind = card.get("kind")
    n_ev = len(card.get("evidence") or [])

    if kind == "clarify":
        missing = _clean(card.get("missing"), 3)
        text = ("这个我还答不准——" + ("、".join(missing) if missing else "你的具体情况")
                + "。补一句就行，我再按条款算一遍。")
        return {"text": text, "ask": missing, "n_evidence": n_ev}

    if kind == "verdict":
        score = card.get("score") or {}
        known, std = score.get("known"), score.get("standard")
        gap, upper = score.get("gap"), score.get("upper")
        verdict = card.get("verdict")
        missing = _clean(card.get("missing"), 3)

        if verdict == "direct":
            text = (f"按你给的信息，符合直落条件：{card.get('direct') or ''}。"
                    f"这条来自 {(card.get('evidence') or [{}])[0].get('citation', '相关条款')}，"
                    f"我把原文放在下面「依据」里。")
            ask = []
        elif verdict == "unsatisfied":
            text = (f"按你给的信息，{std} 分才够，你现在 {known} 分，差 {gap} 分。"
                    f"这是按规则表算的，不是估计。")
            ask = missing
        elif verdict == "satisfied":
            text = f"按你给的信息，你已经达到 {std} 分（{known} 分），这一项没问题。"
            ask = missing
        else:  # unknown
            text = (f"现在还不能下结论：已知 {known} 分、标准 {std} 分、"
                    f"上限 {upper} 分，至少还差 {gap} 分。"
                    f"还有 {len(card.get('missing') or [])} 项我没法从你的资料判断。")
            ask = missing
        if ask:
            text += f"要更准的话，先告诉我这 {len(ask)} 项："
        return {"text": text, "ask": ask, "n_evidence": n_ev}

    if kind == "standard":
        deps = _clean(card.get("depends_on"), 3)
        text = (f"我找到了 {n_ev} 条相关规定，但结论取决于：{'、'.join(deps)}。"
                f"你补充一下，我可以再判一次；原文在下面「依据」里。")
        return {"text": text, "ask": [], "n_evidence": n_ev, "depends_on": deps}

    # refusal
    searched = (answer.get("searched") or {}) if isinstance(answer, dict) else {}
    n_docs = searched.get("n_docs")
    scope = f"我检索了 {n_docs} 份文件" if n_docs else "我没有检索（这块不在接入范围）"
    text = f"{card.get('headline') or '这个我不会答'}。{scope}。"
    nxt = (card.get("next") or "").strip()
    if nxt:
        text += f" 你可以试试：{nxt}"
    return {"text": text, "ask": [], "n_evidence": n_ev}
