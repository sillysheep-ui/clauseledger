# 评测：数据、流程、指标

一句话：**只量化四件能机械判定的事——证据够不够、该不该答、判定准不准、行为守不守**；其余（文采、名次、模型自我评价）不进主表。

## 1. 数据

| 文件 | 内容 | 规模 | 作用 |
|---|---|---|---|
| `eval/questions_v3.json` | 官方题 192（dev 114 / test 48 / holdout 30）+ 域外 30 + 版本题 5 | **227** | 检索 / 装配 / 弃权的主集 |
| `eval/questions_missing.json` | 域内「查了但没有」的题 | **12** | 弃权矩阵左半边 |
| `eval/official_answers.json` | 每题的官方答案原文 | 227 条 | 判「证据覆盖」的唯一依据 |
| `eval/judgement_cases.json` | 四态判定用例（直落/达标/不达标/未知 + 边界） | **30** | 判定层正确率与红线 |
| `eval/memory_cases.json` | 2 个会话、6 轮（改口 / 跨轮累积 / 无关键词追问） | **6 轮** | 记忆继承与泄漏 |
| `eval/FROZEN.json` | 题目与切分的 sha256、冻结时间 | — | 防止改题 |
| `eval/METRICS.json` | 指标契约 v2.1（见 §3） | — | 防止改口径 |
| `eval/gold_rebind.json` | 金标重绑记录（保留旧值） | 10 条 | 审计标注变更 |
| `eval/baseline.json` | 门禁基线（按 `split:配置`） | dev 一条 | 判断「变差了吗」 |

金标是 **文号 + 答案句**，不是「像不像」。金标错位分三类，全部单列、不混进通过率：

- `stale_gold`：金标文件还在语料，但叶子里覆盖不到答案句（当前 **58**，dev 36）；
- `retrieval_miss`：金标条款在库，但没进前 k；
- `corpus_gap`：答案所在条款根本不在语料（如老文号、非收录部门）。

语料基线：574 份 / 894,136 字 / **8,228 条条款** / **6,519 条叶条款**（解析器 v0.3.24）。

## 2. 流程

```
数据（冻结） ──► 套件（7 个） ──► run bundle ──► 门禁 ──► 趋势 / 回流
                                   │
                        manifest + summary + suites/ + logs/
```

| 套件 | 断言什么 | 要语料 | 冷 / 热 |
|---|---|---|---|
| `judge` | 判定 30 条四态 + 红线 `critical_false_satisfied=0` | 否 | <1s |
| `behavior` | 6 条终态（拒答零动作、批准恰 3 条、恢复不重复…） | 是 | ~2min |
| `smoke` | dev 前 10 题 + 负样本，验证整条管线 | 是 | ~6min / 10s |
| `full` | dev / test / holdout 全量 | 是 | ~60–90min / 秒级 |
| `memory` | 继承 / 改口 / 泄漏 | 是 | ~1min |
| `citation` | 引用抽样 50 条，产出待人工标注 CSV | 是 | ~5min |
| `freeze` | 报告是否符合 `METRICS.json` v2.1 | 否 | <1s |

一条命令：

```bash
python -m tools.evalkit --set pr                 # judge + behavior + smoke + freeze
python -m tools.evalkit --set nightly --trials 3 # 全量 + 三次重复（稳定性）
python -m tools.evalkit --only judge,behavior --dry-run
```

- **缓存键 v5** = `sha256(代码指纹 | 语料 hash | 开关 | 模型 id | 口径版本)`，改代码/换语料/换开关/升口径都会重算；
- `--trials 3` 会**绕开 LLM 缓存**，否则三次读到同一份模型输出，pass^k 恒为 1；
- 产物在 `eval/runs/<stamp>/`，`eval/LATEST` 指向最新；
- 门禁：`python -m tools.eval_gate` —— 硬规则 exit 2，软规则 exit 3；
- 趋势：`python -m tools.eval_trend` → `docs/EVAL-TREND.md`；
- 回流：`tools/eval_review.py export/import` → `eval/labels/*.jsonl` + Cohen's κ。

CI：PR 跑 `--set pr`；夜间跑 `--set nightly --trials 3`。托管 runner 没有语料，`needs_corpus` 的套件会标 `skipped`（**这是当前最大的闭环缺口**）。

## 3. 指标（冻结 v2.1，只减不增）

### 主指标

| ID | 指标 | 定义 | 分母 | 门槛 |
|---|---|---|---|---|
| M1 | 证据覆盖 AEC | 官方答案句是否被**装配后的证据**覆盖（4-gram ≥0.6） | 全部可核对题，**无条件** | 不低于基线 5pp |
| M2 | 弃权矩阵 | 域内「查了没有」12 题 + 域外 30 题 | 各自全集 | 误答 **=0**；两类拒答 **100%** |
| M3 | 判定正确率 | 30 条四态 accuracy + `critical_false_satisfied` | 30 | 准确率 ≥90%；红线 **=0** |
| M4 | 行为断言 | 6 条终态断言 | 6 | **6/6** |
| C1 | 延迟 | P50 / P95 | — | 不高于基线 30% |
| C2 | 模型成本 | tokens/题、调用数 | — | 不高于基线 30% |

### 诊断（只解释，不做结论）

D1 EvidenceRecall@k（1/5/50）· D2 全句覆盖 · D3 同族错版数 · D4 失败 taxonomy（10 类）· D5 `stale_gold` · D6 生成层事实覆盖 · D7 判定 macro-F1。

### 已退役

R1 `R@10 / P@1|R@10 / MRR`（判的单位错、分母条件化）· R2 AURC · R3 作答率当主指标 · R4 LLM 绝对打分。

### 统计协议

- 切分用途：dev 可调参；test 只在里程碑报数；holdout 只在定稿报一次；
- 区间：Wilson 95%；n<20 不报区间；
- 配对：精确 McNemar；不一致对数 <6 不宣布差异；
- 功效：n=114 时 5pp 基本测不出，宣称 ≥10pp 才现实；
- 随机性：含模型的改动跑 3 次，报 pass^1 与 pass^3；
- 采纳规则：目标指标改善 **且** McNemar p<0.05 **且** 红线不回退 **且** 成本增幅 ≤20%，并写进 `docs/DECISIONS.md`。

## 4. 当前能报的数字（v0.3.24，2026-12-01）

| 场景 | 指标 | 值 | 口径 |
|---|---|---|---|
| dev（重排开 / 判据关 / 多跳关） | AEC | **50%**（57/114） | 无条件分母；可核对 80 题 |
| dev（生产默认：判据+多跳开） | AEC / 误拒 | **47%** / **21%**（15/70） | 有 8 条 clarify 另计 |
| smoke（生产默认） | AEC | **70%**（n=10） | 只验证管线，不作结论 |
| 判定 | accuracy / critical | **30/30**（95% CI 89–100） / **0** | 出题人即实现者，已人工核对原件 |
| 行为 | 终态断言 | **6/6** | 临时库、不调模型 |
| 弃权 | 域内 / 域外 | **11/12** / **18/18** | 域内那 1 条待定位 |
| 标注 | `stale_gold` | **58**（dev 36） | 分母外单列 |

## 5. 哪些数字不能拿去讲

- `R@10`、`P@1|R@10`、作答率：已退役，仅作诊断；
- 76.8%（n=69 旧口径）、42.1%（生成层旧语料）：已被 v0.3.24 口径取代；
- 30/30 的 95% 区间很宽（89–100），不要说成「稳定 100%」；
- pass^k 还没跑过真实夜间（18:05 / 18:40 两个定时任务在做）。

## 6. 闭环还差三件

1. **CI 真跑**：配自托管 runner，否则 PR 的评测永远是 `skipped`；
2. **一次 full bundle + 3 trials**：把 test/holdout 与稳定性写进基线；
3. **失败→用例回流**：taxonomy 有了，但「把某条失败加入冻结集」仍是手动。
