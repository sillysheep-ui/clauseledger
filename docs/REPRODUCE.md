# 复现边界

这份文档回答一件事：**别人 clone 下来，能复现什么、不能复现什么、要花多久。**

## 一、三层复现

| 层级 | 需要什么 | 命令 | 耗时 | 结果 |
|---|---|---|---|---|
| L0 单元测试 | 只要 Python + 依赖 | `make install && make test` | 1–2 分钟 | 250+ 条通过；不需要语料、不需要 API key |
| L1 评测（确定性） | 语料 + 索引 | `CLAUSELEDGER_GRADE=0 CLAUSELEDGER_PLAN=0 python -m tools.evalkit --only full` | 约 35–40 分钟（单线程） | AEC/M1a/M1b/拒答矩阵；可复现 |
| L2 全链路 | 语料 + 索引 + 服务 | `make serve` | 秒级起服务 | 单页工作台；判定/门控/恢复可用 |
| L3 模型参与 | API key（DeepSeek） | 默认配置跑 `full` | 40 分钟 | 语义判据、多跳、解释句启用；**不可逐字复现** |

`CLAUSELEDGER_GRADE=0` 关语义判据，`CLAUSELEDGER_PLAN=0` 关多跳，`CLAUSELEDGER_RERANK=0` 关重排，
`CLAUSELEDGER_GENERATE=0` 关解释句。L1 建议三个都关，只测确定性部分。

## 二、仓库里有什么、没有什么

**入库**：代码、规则表（`rules/`）、评测用例（`eval/questions_v3.json` 等）、口径（`eval/METRICS.json`）、
基线（`eval/baseline.json`）、历史报告（`eval/reports/`）、文档。

**不入库**（`.gitignore`）：
- `data/raw/` — 政策原文副本（可重新抓取，约 280MB）；
- `data/processed/`、`data/index/`、`data/derived/` — 派生数据，可由 raw 重建；
- `data/runtime.db`、`data/runs/` — 运行时状态与 trace；
- `eval/runs/`、`eval/cache/` — 评测 bundle 与缓存；
- `data/models/` — 重排模型权重（约 2.27GB）。

原则：**原始字节是证据，其余都能重算**。所以 clone 之后要先抓语料，不能直接起服务。

## 三、环境要求

**开发机（作者的）**：macOS 14 arm64、Python 3.13.9、uv 0.11.14、24GB 内存。

| 依赖 | 用途 | Linux 上要换什么 |
|---|---|---|
| Python 3.13 | 运行时 | 同 |
| `uv` | 依赖与虚拟环境 | 同 |
| Apple Vision（`ocrmac`/pyobjc） | 扫描件 OCR | 换 PaddleOCR 或 Tesseract；**换 OCR 要整体重建语料**，否则页码/字符偏移全变 |
| `textutil`（macOS 自带） | `.doc` 转文本 | 换 LibreOffice `soffice --convert-to txt` |
| launchd | 每日采集 | 换 systemd timer（`ops/` 里只有 launchd 模板） |
| SQLite（WAL） | 状态/事件/审批 | 同 |
| DeepSeek API | 语义判据、多跳、解释句 | 可关；关了走阈值判据 |
| `bge-small-zh`（约 100MB） | 稠密召回 | 首次运行自动下载，或放 `data/cache/hf/` |
| `bge-reranker-v2-m3`（2.27GB） | 重排 | 放 `data/models/bge-reranker-v2-m3/`；HF 被墙时用 ModelScope 下载 |

## 四、从零跑通（L2）

```bash
# 1. 装依赖（约 1 分钟）
make install

# 2. 抓语料（约 10 分钟；只抓上海人社 6 个栏目 + 规范文件）
python -m tools.jobs.collect

# 3. 离线重建（按 PARSER_VERSION，约 15 分钟；574 份、0 失败）
python -m tools.ingest.rebuild --force

# 4. 重算有效期 + 索引（约 1 分钟）
python -m tools.ingest.validity --apply
make index

# 5. 起服务
make serve        # http://127.0.0.1:8010/
```

期望的中间结果（作者机器，2026-12-03）：

| 步骤 | 输出 |
|---|---|
| collect | `data/watch/` 快照约 565 条；`data/processed/` 574 份 |
| rebuild | 574 份 / 0 失败 / 66 张表 / 约 875 秒 |
| validity | `periods 493 / edges 92 / gaps 2`，未解析 3 份 |
| index | 6,519 条叶条款 / 723,832 字 |

## 五、评测怎么复现

```bash
# 冒烟（10 题，约 4 分钟）
python -m tools.evalkit --only smoke

# 全量（192 题，单线程，约 40 分钟）
python -m tools.evalkit --only full

# 稳定性（3 次重复，pass^3）
python -m tools.evalkit --only smoke --trials 3

# 门禁
python -m tools.eval_gate
```

每次跑生成 `eval/runs/<stamp>/`：`manifest.json`（git sha、语料 hash、开关、模型 id、口径版本）、
`summary.json`、`suites/*.json`、`logs/*.log`。报告数字**必须带 commit 与语料版本**，否则不可比。

## 六、不可复现的部分（重要）

1. **语料会变**：源站在更新，隔天抓到的文件集不同。同一份 `eval/questions_v3.json` 在不同语料快照上的数字不可直接比。
2. **OCR 引擎不同**：macOS Vision 与 PaddleOCR 输出不同，字符偏移与页码引用会变；换引擎必须整体重建。
3. **模型不稳定**：语义判据、多跳、解释句都调 API，同一输入两次可能不同；L1 用 `GRADE=0 PLAN=0` 绕开。
4. **重排模型版本**：`bge-reranker-v2-m3` 权重固定，但 device（mps/cpu）与分桶 batch 可能影响长条款的分数。
5. **时延**：作者机器是 M5/24GB，单题检索约 11.6s；换机器只影响时耗，不影响指标。
6. **判定用例由实现者出题**：30/30 是"实现者自查 + 一次外部复核"，不是盲标。

## 七、常见失败与处理

| 现象 | 原因 | 处理 |
|---|---|---|
| `make index` 报缺 `data/processed` | 没抓语料 | 先跑 `tools.jobs.collect` |
| 服务起来但一问就 500 | 索引不存在 | `make index` |
| 判据总是拒答 | 没配 API key 且 `GRADE` 默认开但可用性检查失败 | 设 `CLAUSELEDGER_GRADE=0` |
| 评测全 skip | 缺 `data/index/clauses.jsonl` | 同上，先建索引 |
| 重排加载即 `SIGSEGV` | macOS 上多线程首次加载模型 | 评测强制 `--workers 1`，`LOKY_MAX_CPU_COUNT=1` |
| 扫描件全是 0 字 | 没装 Vision/OCR 依赖 | 装 `ocrmac`，或跳过扫描件 |

## 八、数据与许可

- 代码：MIT（`LICENSE`）。
- 政策文本：来自政府公开网站，仓库**不再分发原文**；抓取限速 1 req/s，只取公开页面。
- 复现时请遵守来源站点的 robots 与服务条款；本项目只做本地索引与引用，不提供转载服务。
