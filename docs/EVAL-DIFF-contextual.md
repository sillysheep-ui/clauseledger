# 上下文注入三臂对照（2026-12-02，dev n=114）

问题：Anthropic Contextual Retrieval 那套"给每条条款补一句上下文"在我们这里有没有用？

做法：用 `tools/experiments/contextual.py` 给 **6,518 条叶条款**各生成一句 30–60 字定位说明
（按文件批量、574 次调用、288 秒），建两个新索引，同一批 dev 题、同一配置
（rerank 开、语义判据/多跳关）跑三臂。

| 臂 | BM25 用 | 向量用 | 重排输入 | AEC | M1a 文档级 | M1b 条款级 |
|---|---|---|---|---|---|---|
| A 原状 | 原文 | 原文 | 标题｜原文 | 58/114 = 50.9% | 98/114 = 86.0% | 35/41 = 85.4% |
| B 只给向量 | 原文 | 原文+上下文 | 标题｜原文 | 56/114 = 49.1% | 100/114 = 87.7% | 34/41 = 82.9% |
| C 两边都加 | 原文+上下文 | 原文+上下文 | 标题｜原文 | 58/114 = 50.9% | 99/114 = 86.8% | 34/41 = 82.9% |
| **D1 只改重排** | 原文 | 原文 | 标题｜上下文｜原文 | 58/114 = 50.9% | 98/114 = 86.0% | 35/41 = 85.4% |
| **D2 完整形态** | 原文 | 原文+上下文 | 标题｜上下文｜原文 | 57/114 = 50.0% | 100/114 = 87.7% | 34/41 = 82.9% |

> D1/D2 是对"Anthropic 的完整复刻"的补充：它的 Contextual Retrieval 把上下文放进
> **索引和重排**，B/C 只改索引，所以不是完整形态。

## 结论

**没有可用的提升，维持默认关闭。**

- **D1（只改重排）逐题零变化**：AEC / M1a / M1b 与 A 完全一致，只有 1–2 题的
  taxonomy 在 `retrieval_miss`/`threshold_weak` 之间挪了格——上下文没有改变任何
  决定性判定；
- **D2（索引+重排都带上下文）复刻了 B/C 的结果**：文档级 +2（`OFFI-040`/`088`），
  但 `OFFI-091` 再一次从"rank 1、AEC 过"变成"文件在、条款不在"，AEC 反而 −1。
  这说明**索引侧的长度惩罚是主导项**，重排带上下文救不回来。

- B 的 M1a +1.7pp（98→100）但 M1b −2.5pp、AEC −1.8pp：只是把个别题的名次挪了位置，没有系统性收益；
- C 基本不变（M1a +1、M1b −1、AEC 持平），印证早先 BM25 上的结论——长度归一化会把上下文带来的"主题词"优势吃掉；
- n=114 下 1–2 题的差异在噪声范围内，三臂都不足以支撑"开启"。

代价：建模索引多花 ~6 分钟、每条条款多 20–40 token 的索引文本、每次检索的向量计算不变。

## 已知局限

- 只跑 dev，未跑 test/holdout；但三臂差异都在 ±2 题内，结论不太可能反转；
- 上下文是"按文件批量生成"的（一份文件一次调用），没有逐条重写；质量参差可能压低了收益；
- 语义判据/多跳关掉做的对照，只隔离检索层影响。

## 复现

```bash
python -m tools.experiments.contextual                     # 生成 data/cache/ctx.json
CLAUSELEDGER_INDEX=data/index-ctx-d CLAUSELEDGER_CONTEXT=1 CLAUSELEDGER_CTX_BM25=0 \
  python -m app.retrieval.index                            # 只给向量加
CLAUSELEDGER_INDEX=data/index-ctx-b CLAUSELEDGER_CONTEXT=1 CLAUSELEDGER_CTX_BM25=1 \
  python -m app.retrieval.index                            # 两边都加
CLAUSELEDGER_GRADE=0 CLAUSELEDGER_PLAN=0 CLAUSELEDGER_INDEX=<臂目录> \
  python -m tools.evalkit.run --suite full --split dev --workers 1
```
