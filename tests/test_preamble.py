from tools.ingest.clause import split_clauses
from tools.ingest.parse import Block


def _blocks(*texts: str) -> list[Block]:
    return [Block(index=i, kind="para", text=t, page=1) for i, t in enumerate(texts)]


def test_preamble_becomes_clause():
    blocks = _blocks(
        "上海市人力资源和社会保障局",
        "沪人社规〔2018〕21号",
        "各区人力资源和社会保障局：",
        "为规范本市职称评审工作，根据《职称评审管理暂行规定》，现将有关事项通知如下：",
        "一、评审范围",
        "本市企事业单位专业技术人才。",
    )
    cs = split_clauses(blocks, "沪人社规〔2018〕21号")
    assert cs[0].path == "前言" and cs[0].level == 0
    assert "为规范本市职称评审工作" in cs[0].text
    assert "上海市人力资源和社会保障局" not in cs[0].text  # 标题行不算前言
    full = "\n".join(l for b in blocks for l in b.text.split("\n") if l.strip())
    assert cs[0].text == full[cs[0].start:cs[0].end]


def test_short_or_absent_preamble_is_skipped():
    short = _blocks("各区人社局：", "一、范围", "正文。")
    assert all(c.path != "前言" for c in split_clauses(short, "沪人社规〔2019〕1号"))
    none = _blocks("一、范围", "正文。" * 30)
    assert all(c.path != "前言" for c in split_clauses(none, "沪人社规〔2019〕1号"))
