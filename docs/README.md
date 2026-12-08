# 文档索引

仓库里有 70+ 篇文档，大部分是过程记录。**不需要全读**，按目的挑：

## 15 分钟（面试/评审）

| 顺序 | 文档 | 看什么 |
|---|---|---|
| 1 | [`PITCH.md`](PITCH.md) | 四条简历表述、三分钟讲法、追问 Q&A |
| 2 | [`OVERVIEW.md`](OVERVIEW.md) | 一句话定位、离线/在线两段架构、十层做了什么 |
| 3 | [`DECISIONS.md`](DECISIONS.md) | 六个关键决策：背景/选择/替代/代价/证据 |
| 4 | [`FAILURES.md`](FAILURES.md) | 失败台账：现象、根因、修没修 |
| 5 | [`EVAL-SPEC-v2.md`](EVAL-SPEC-v2.md) | 冻结的评测口径（指标 ↔ 代码映射） |

## 1 小时（想判断"是不是真的"）

按顺序：`ARCHITECTURE.md` → `FOUNDATION.md` → `PIPELINE.md` → `EVAL-AUTOMATION.md` → `RECOVERY.md` → `CONSTRAINTS.md` → `AUDIT.md`（五轮自审，含自己推翻的结论）。

---

## 架构与运行时

| 文档 | 内容 |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | 八个环节的契约、关键设计、失败模式、验收 |
| [`FOUNDATION.md`](FOUNDATION.md) | 底座凭什么可信：执行/状态/副作用/门控/观测/版本，每节带出处 |
| [`RUNTIME.md`](RUNTIME.md) | 11 步状态机、事件表、幂等键 |
| [`RECOVERY.md`](RECOVERY.md) | 两个中断点、恢复语义、哪些承诺不了 |
| [`RECOVERY-DEMO.md`](RECOVERY-DEMO.md) | `kill -9` 演示的原始输出 |
| [`CARDS.md`](CARDS.md) | 三张卡（判定/标准/拒答）的字段契约 |
| [`UI.md`](UI.md) | 单页工作台：提问、审批、审计时间线 |
| [`AGENT.md`](AGENT.md) | AgentScope 形态验证（只在 `spikes/`，未接生产） |
| [`CONSTRAINTS.md`](CONSTRAINTS.md) | 25 条硬约束：强制点在哪一行、有没有测 |
| [`MEMORY.md`](MEMORY.md) | 会话事实、事实行与 supersedes 链、dreaming 候选 |
| [`THRESHOLDS.md`](THRESHOLDS.md) | 判据常数的消融与出处 |

## 数据、解析与时效

| 文档 | 内容 |
|---|---|
| [`PIPELINE.md`](PIPELINE.md) | 采集→解析→条款化→索引；表格、前言、去重与重建 |
| [`INGEST.md`](INGEST.md) | 采集阶梯（接口/HTML/附件/渲染/人工）、校验与更新 |
| [`SOURCES.md`](SOURCES.md) | 渠道分级：法源/主管部门/解读/办事指南/中介 |
| [`DATA-CONTRACT.md`](DATA-CONTRACT.md) | 11 个必填字段及缺失后果；CityPack 契约 |
| [`COVERAGE.md`](COVERAGE.md) | 覆盖声明：`no_policy` 与 `not_covered` 不是一回事 |
| [`SEGMENTATION.md`](SEGMENTATION.md) / [`SEGMENTATION-AUDIT.md`](SEGMENTATION-AUDIT.md) | 七级编号切分与 I0–I7 不变量 |
| [`CARRIERS.md`](CARRIERS.md) | 同一文件多载体时如何选主副本 |
| [`STORAGE.md`](STORAGE.md) | 三层存储：原件 / 描述 / 内容 |
| [`scan/VALIDITY.md`](scan/VALIDITY.md) | 有效期区间、延期链、文号归一、日期来源 |
| [`scan/CORPUS-COVERAGE.md`](scan/CORPUS-COVERAGE.md) | 用文号连续性度量语料缺口（下界） |
| [`scan/全国门户扫描.md`](scan/全国门户扫描.md) | 337 城可达性与反爬实测 |

## 检索与判定

| 文档 | 内容 |
|---|---|
| [`HYBRID.md`](HYBRID.md) | BM25 + dense + RRF 的实现与权重 |
| [`RECALL-COMPARE.md`](RECALL-COMPARE.md) | 四种召回器对照，以及"一个都没上线"的原因 |
| [`RANK-PROBES.md`](RANK-PROBES.md) | 排序诊断：标题加权、同族版本、文档聚合 |
| [`ASSEMBLY.md`](ASSEMBLY.md) | 证据装配：条数、每份上限、预算 |
| [`RERANK-DECISION.md`](RERANK-DECISION.md) | 重排的收益、亏损与开关依据 |
| [`LUOHU.md`](LUOHU.md) | 落户判定：37 项/248 分、71 分发现、四态 |
| [`REVIEW-JUDGEMENT.md`](REVIEW-JUDGEMENT.md) | 30 条判定用例的复核表（含发现的一处规则错误） |
| [`RELATIONS.md`](RELATIONS.md) | 废止/修改/延期关系 |

## 评测

| 文档 | 内容 |
|---|---|
| [`EVAL-SPEC-v2.md`](EVAL-SPEC-v2.md) | **冻结口径**：M1a/M1b、弃权矩阵、判定、行为、成本 |
| [`EVAL-AUTOMATION.md`](EVAL-AUTOMATION.md) | 7 个套件、bundle 布局、缓存 v5、门禁与触发矩阵 |
| [`EVAL-OVERVIEW.md`](EVAL-OVERVIEW.md) | 评测体系总览 |
| [`FUNNEL.md`](FUNNEL.md) | 端到端漏斗：每一步掉多少、掉在哪 |
| [`EVAL-CONTEXT-RECALL.md`](EVAL-CONTEXT-RECALL.md) | M1a/M1b 的定义与实测 |
| [`ATTRIBUTION.md`](ATTRIBUTION.md) | 拒答归因：10 类 taxonomy 与判定规则 |
| [`ABSTENTION.md`](ABSTENTION.md) | 什么时候闭嘴；risk@coverage 与引用三层 |
| [`EVAL-FINAL.md`](EVAL-FINAL.md) | dev/test/holdout 定稿数字与 Wilson 区间 |
| [`EVAL-TREND.md`](EVAL-TREND.md) | 每次 bundle 的趋势表（自动生成） |
| [`EVAL-DIFF-rerank.md`](EVAL-DIFF-rerank.md) / [`EVAL-DIFF-contextual.md`](EVAL-DIFF-contextual.md) / [`EVAL-DIFF-preamble.md`](EVAL-DIFF-preamble.md) | 三次配对对比（重排 / 上下文 / 前言） |
| [`CTX-EVAL.md`](CTX-EVAL.md) / [`ANSWER-EVAL.md`](ANSWER-EVAL.md) | 上下文覆盖、解释句事实覆盖 |

## 运维与复现

| 文档 | 内容 |
|---|---|
| [`LIMITS.md`](LIMITS.md) | 当前边界：覆盖、事项、表格、标注、CI |
| [`REPRODUCE.md`](REPRODUCE.md) | 能复现什么、不能复现什么、环境要求、命令与时耗 |
| [`DEPLOY.md`](DEPLOY.md) | 本机/服务器资源预算、迁移必换的三处、风险 |
| [`CONVENTIONS.md`](CONVENTIONS.md) | 分支/提交/ADR 模板/评测节奏 |
| [`../ops/README.md`](../ops/README.md) | 定时采集：launchd 安装、告警规则、仍靠人的三件事 |

## 研究存档（立项阶段，含被推翻的结论）

[`research/`](research/) 下有：岗位与面经调研、开源项目盘点、六场景可行性、评测方法论、三方案对比、选题决策。
[`REVIEW.md`](REVIEW.md) / [`AUDIT.md`](AUDIT.md) 是五轮自审，其中三条结论被我后来推翻——保留是为了看"怎么犯错"。

> `EVAL-SPEC.md`、`EVAL.md`、`DESIGN.md`、`FRAMEWORK.md`、`STAGES.md` 是过程记录，
> 口径以 [`EVAL-SPEC-v2.md`](EVAL-SPEC-v2.md) 为准，架构以 [`ARCHITECTURE.md`](ARCHITECTURE.md) 为准。
