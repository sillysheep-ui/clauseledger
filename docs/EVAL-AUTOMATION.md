# 自动化评测怎么搭

一句话：**评测拆成「数据 / 打分器 / 套件 / run bundle / 门禁」五件；一次命令跑完，产物可追溯，红线自动拦。**

## 1. 五个部件

| 部件 | 位置 | 职责 | 不做什么 |
|---|---|---|---|
| 数据 | `eval/questions_v3.json`、`eval/official_answers.json`、`eval/judgement_cases.json` | 冻结的题、官方答案、判定用例 | 不做过滤（过滤在 `tools/evalkit/dataset.py`） |
| 打分器 | `tools/evalkit/graders.py` | 条款级证据召回、AEC、拒答结局、10 类归因 | 不调 LLM 判分 |
| 套件 | `tools/evalkit/suites.py` | 注册表：有哪些套件、要不要语料、怎么调 | 不决定阈值 |
| 编排器 | `tools/evalkit/orchestrator.py` | 逐套件子进程执行、写 run bundle、汇总 | 不做门禁判断 |
| 门禁 | `tools/eval_gate.py` | 把 bundle 里的数字变成退出码 | 不改报告 |

## 2. 套件

| 套件 | 内容 | 要不要语料 | 耗时（首次 / 缓存热） |
|---|---|---|---|
| `judge` | 判定 30 条用例 + 红线 | 否 | <1 s |
| `behavior` | 6 条终态断言（C17–C22） | 是 | ~2 min |
| `smoke` | dev 前 10 题 + 负样本（12+18） | 是 | ~6 min / ~10 s |
| `full` | dev / test / holdout 全量 | 是 | ~60–90 min / 秒级 |
| `memory` | 记忆继承 / 改口 / 泄漏（6 轮） | 是 | ~1 min |
| `citation` | 引用抽样 50 条（产出待人工标注 CSV） | 是 | ~5 min |
| `freeze` | 报告是否符合 `eval/METRICS.json` v2.1 | 否（要 full 报告） | <1 s |

集合：`pr = judge, behavior, smoke, freeze`；`nightly = judge, behavior, full, memory, citation, freeze`。

```bash
python -m tools.evalkit --set pr              # 5–8 分钟
python -m tools.evalkit --set nightly --trials 3
python -m tools.evalkit --only judge,behavior --dry-run
```

## 3. Run bundle（可追溯）

`eval/runs/<YYYYMMDD-HHMMSS>/`：

```
manifest.json    git sha / dirty / 语料 hash / 开关 / 模型 id / 口径版本 / python
summary.json     跨套件主表（M1–M4 + C1/C2 + 稳定性）
summary.md       给人看的一页
suites/*.json    每个套件的原始结果
logs/*.log       每个套件的完整输出
```

`eval/LATEST` 指向最新一次；`eval_gate` 与 `eval_trend` 默认读它。

## 4. 缓存失效（v5）

缓存键 = `sha256(代码指纹 | 语料 hash | 开关 | 模型 id | 口径版本)`
其中代码指纹覆盖 `app/retrieval`、`app/answer`、`app/judgement`、`tools/evalkit`。

所以：改检索代码、换语料、换重排/判据/多跳开关、换模型、升口径版本——任一变化都会重算。
缓存文件在 `eval/cache/v5-*.json`，**不入库**；`--no-cache` 可强制全跑。

## 5. 门禁

**硬规则（exit 2）**：误答 = 0；域内无政策 12/12、域外 18/18；判定 `critical_false_satisfied = 0`；行为断言 6/6；冻结校验无硬违规。

**软规则（exit 3，`--allow-regress` 放行并记警告）**：M1 不低于基线 5pp（按 `split:配置`）；判定准确率 ≥ 90%；C1（token/题）不高于基线 30%。

```bash
python -m tools.eval_gate                          # 读 eval/LATEST
python -m tools.eval_gate eval/runs/20261201-163749
python -m tools.eval_gate --update-baseline --reason "改了什么"
```

基线在 `eval/baseline.json`（v2，按 `dev:rr1-gr0-pl0` 分组；旧格式读入时自动迁移）。

## 6. 触发矩阵

| 时机 | 跑什么 | 在哪 |
|---|---|---|
| 改完一个检索/装配参数 | `smoke`（缓存热几秒） | 本地 |
| 提交 PR | `--set pr` | `eval-pr.yml` |
| 每夜 02:00 | `--set nightly --trials 3` | `eval-nightly.yml` |
| 发布 / 写 README 数字 | `--set all` + 人工更新基线 | 本地 |

托管 runner 没有语料：`needs_corpus` 的套件标 `skipped`，`judge`/`freeze` 照跑。

## 7. 趋势与人工回流

```bash
python -m tools.eval_trend                    # → docs/EVAL-TREND.md
python -m tools.eval_review export --kind citation   # → eval/review/citation.csv
python -m tools.eval_review import eval/review/citation.csv   # → eval/labels/ + κ
```

报告与趋势只报"能追溯到 manifest 的数字"；`degraded`（缺 API key）时会显式标注。

## 8. 不做什么

- 不引入 Web 看板、在线采样、评估器注册表（当前只有 7 个套件）；
- 不新增主指标（冻结在 `eval/METRICS.json` v2.1，只允许加诊断）；
- 不让 LLM 当主判分器（CSR 用人工 50 条 + κ）。
