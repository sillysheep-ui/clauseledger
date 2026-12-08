# ClauseLedger · 条款账本

![ci](https://github.com/sillysheep-ui/clauseledger/actions/workflows/ci.yml/badge.svg)
![license](https://img.shields.io/badge/license-MIT-black)
![python](https://img.shields.io/badge/python-3.13-3776AB)

> 输入你的情况，输出**你能办哪条政策、凭什么、还差什么**。
> 每条结论都能点回官方原文的某一句；判不了就明说缺什么，而不是编一个答案。

*Verdict-first retrieval for policy documents: retrieval only finds the clause, a rule table decides, and the LLM only explains — every claim traces back to a page and a character offset.*

**一句话架构**：规则下结论，检索负责找条款，LLM 只负责解释。
**名字取自账本**：只追加不覆盖、可对账、可回放。

`Python 3.13` · `FastAPI` · 混合召回（BM25 + bge-small-zh）· 状态与事件落 SQLite（`data/runtime.db`，WAL）· 每步一个 OTel span（`data/runs/traces.jsonl`）

> **实际用了什么，写什么**：
> 已接：SQLite 状态/事件、OTel span（`app/runtime/tracing.py`，落到 `data/runs/traces.jsonl`）、进程内工具层（`app/tools/service.py`）。
> 没接：LangGraph、Postgres/pgvector、MCP、多租户 RLS、Agent 运行时（AgentScope 只在 `spikes/` 里验证过）。
> 设计稿在 `docs/ARCHITECTURE.md` / `docs/FOUNDATION.md`，接了再改这一行。

![工作台](docs/shots/demo-workbench.png)

```bash
make install          # uv sync，装依赖
make test             # 250+ 单测，不需要语料
make index            # 建条款索引（需要 data/processed，见下方说明）
make serve            # http://127.0.0.1:8010/
```

> 仓库**不附政策原文**（`data/raw` 不入库，只留 sha256 与元数据）。要从零跑通服务，
> 先按 [`docs/PIPELINE.md`](docs/PIPELINE.md) 的采集步骤抓取上海人社栏目（约 10 分钟），
> 再 `make index && make serve`。只想看代码与评测，`make test` 即可。

---

## 首屏五条（dev 实测，v0.3.24 语料，2026-12-03）

口径统一写在 `docs/EVAL-SPEC-v2.md`：官方 dev **n=114**，分母无条件（失败算失败），问法补全主语，
金标按文号/条款定位。默认配置：候选池 100 → 重排全部候选 → 装配 30 条（单题检索约 11.6s）。
下面只放**答案层**的数——名次指标已退役，见本节末尾。

| 指标 | 数值 | 口径 |
|---|---|---|
| 卡片证据含官方答案句（AEC） | **50%（57/114）** | 无条件分母；其中 **34 题**标为 `stale_gold`（语料里找不到覆盖答案句的条款，单列）。只看可核对 **80** 题时是 **71%**（57/80） |
| 文档级召回（M1a） | **87%（99/114）** | 金标**文件**进最终证据；分母 114 |
| 条款级召回（M1b） | **85%（35/41）** | 金标**条款**进最终证据；分母 41 条可逐字定位的 lookup 子集，非随机，绝对值偏高 |
| 解释句含官方事实 | **42.1%**（16/38，旧语料） | 38 个可核对事实，机械比对数字与要件；**v0.3.23 语料待复测** |
| 域内无政策：误答 | **1 / 12**（已知红线，未修） | 11/12 拒了，1 条被答 |
| 域外：误答 | **0 / 18** | 问北京/股票等，不在语料范围 |
| 判定正确率 | **30/30 = 100%**（95% CI 89%–100%） | 30 条带画像的四态用例，`critical_false_satisfied = 0`；已由用户对照原件 p21–p26 复核（2026-11-30），复核中发现并修正一处规则错误（校级荣誉 2→1） |
| 误拒（可答却拒） | **20/114**，可核对子集 **10/80 = 12.5%** | 按闸归因：检索没捞到 28、领域闸 3、证据够却拒 4、阈值判弱 3 |

**上下文召回在数什么**：官方答案切句 → 每句切 4 字片段 → 看卡片证据（也就是喂给模型的那段原文）
是否覆盖 ≥60%。它测的是"证据够不够"，**不是答案对不对**：不测解释句、不测判定、不测文采。
它是生成层的上界——上下文里没有，模型写出来就是编。

两个真实例子：`OFFI-001`（工伤预防申报材料）官方答案说"应提交实施方案、费用及测算依据"，
卡片证据第八条写"应编制项目实施方案，提供项目费用测算依据"→ 命中；
`OFFI-003`（正高级工程师评审依据）官方答案在文件**开头前言**里——v0.3.24 起前言被建成
合成条款（`path=['前言']`）进了索引，这类题已经救回；现在剩下的缺口主要是**语料里没有对应文件**。

<details><summary>诊断指标（不当作答案质量）</summary>

| 指标 | 数值 | 为什么是诊断 |
|---|---|---|
| 金标文件进前 10（R@10） | 77%（dev，v0.3.23） | 召回单位是条款，判的却是文件；仅用于定位回归，不作结论 |
| 金标文件排第 1（P@1\|R@10） | 79% | 条件概率，分母只含"已捞到金标"的 90 题；与最终答案无直接关系 |
| 作答率 / 作答精度 | 88% / 65%（dev，v0.3.23） | 引对文件不等于答对问题 |
| 引用可定位 / 能支撑 | 100% / 约 20% | 30 题人工标；"没编"和"有用"是两件事 |

</details>

> 来源：`tools/eval_context.py`（上下文召回）、`tools/eval_generate.py`（解释句）、
> `tools/eval_layers.py`（诊断）、`tools/eval_citation.py`（引用）。
> 上表全部跑在 dev 上——**dev 是调参用的，天然偏乐观**。
> 定稿时再跑 test/holdout（`python -m tools.eval_final`，见 `docs/EVAL-FINAL.md`）：
> R@10 掉到 **75% / 83%**，作答精度掉到 **56% / 65%**。这个落差就是过拟合的量，我不藏。

---

## 崩一次给你看

```bash
bash ops/demo_recovery.sh          # 约 40 秒，两个中断点
```

- A：停在"等人批准"时 `kill -9`，重启后原 run 继续，`applied=3 reused=0`，再批一次 409；
- B：办理清单**已经写进库**、`step_finished` 还没落盘时硬退出，恢复后 `applied=0 reused=3` ——
  重跑了一遍，一条没多。

语义写在 `docs/RECOVERY.md`：at-least-once 重入 × 按条幂等 = **可观察的恰好一次**；
物理恰好一次不承诺（外部系统要靠对方的幂等键）。原始输出在 `docs/RECOVERY-DEMO.md`。

---

## 看一眼

对话式回复 + 审批在对话里：

![对话与审批](docs/shots/demo-chat-gate.png)

```bash
python -m uvicorn app.api.server:app --port 8010   # http://127.0.0.1:8010/
```

单页做三件事：提问 → 看卡（判定/标准/拒答）→ 审批（含**将被写入的条目**）。
每一步都落 `events` 表，右侧时间线可回放。

卡片下方那段「模型解读」是生成层，**只解释证据、不改变判定**：每句必须带 `[E#]`，
句中的数字必须能在被引证据里找到，否则**逐句丢弃**（截图里 6 句全带引用）。
拒答卡不生成——没有证据时让模型说话，它一定会编。细节见 `docs/UI.md`。

---

## 判据长什么样

答不答只看一条规则：`0.40·lex + 0.25·margin + 0.35·cos ≥ 0.38`。
把三个量压到二维（语义余弦 × 分差项），画出来是这样：

![判据边界](docs/shots/gate-boundary.png)

- 三条斜线是**不同词面分**下的等值线（lex = 0.0 / 0.2 / 0.4），线以上答、线以下拒；
- **空心灰点**（无政策题，正确拒答）全部落在线的下方或低余弦区——判据没有放它们过去；
- **橙色点**（dev 答错）多在线以上：那是检索选错文件，不是判据的问题，这两件事分开才改得动。

消融与每个常数的出处见 [docs/THRESHOLDS.md](docs/THRESHOLDS.md)，复现：`python -m tools.plot_gate`。

## 五个试过但没用的方案

这些都在仓库里留了代码和数字，不是"没做"，是"做了、没赢、关掉了"：

| 方案 | 结果 | 为什么没用 |
|---|---|---|
| 稠密召回（bge-small-zh） | hit@1 55.4%→56.5%，p=1.000 | 与 BM25 的候选池几乎重合，救不回难题 |
| RRF 混合 | 60.9%，p=0.267 | 两路都只把候选从第 11 名挪到第 4 名，进不了前 3 |
| cross-encoder 重排 | 弱基线 +6~8pp；我们自己的融合池上 **51.0%→40.6%**（6 好 16 坏） | 重排修的是弱基线的排序噪声，融合已经吃掉一部分；再叠一层会把文号错的条款顶上来 |
| 结构前缀 / LLM 上下文（复刻 Anthropic Contextual Retrieval） | 63%→57~59%；2026-12-02 在 hybrid 上三臂复测无差异（M1a 86.0→87.7→86.8） | 条款太短，加 50–100 token 上下文占 40%，BM25 长度归一化扣分；向量侧的收益不足以抵消 |
| 文档级分数聚合（DHR 式） | 56%→46%（α 越大越差） | 长文件的多条平庸条款累加，挤掉真正对口的小文件 |

结论写在 `docs/RECALL-COMPARE.md`、`docs/RANK-PROBES.md`：**瓶颈不在"换哪种召回器"，在排序与决策**。

---

## 为什么不是又一个 RAG Demo

同样的需求，常规做法与本项目的分歧点只有五处。每处都是**用成本换性质**，不是白拿：

| 位置 | 常规做法 | 本项目 | 换到了什么 | 付出了什么 |
|---|---|---|---|---|
| **判定** | LLM 读检索结果直接下结论 | 规则 DSL 判定，LLM 只解释 | 结论可测、可复现、可归因 | 规则抽取会错，误差被推到解析层 |
| **状态** | 只存 checkpoint | checkpoint 是恢复源，`run_events` 是审计真源 | 崩溃可恢复 + 事后可举证 | 两份状态要一条对账查询兜底 |
| **审批** | 一个 `approved` 布尔 | 状态机：`param_hash + nonce + TTL + consumed_at` | "批了没执行"与"执行了没批"都查得出 | 门控 UI 半天，对账逻辑一天 |
| **观测** | 一套 trace 全量存 | 审计/调试两条管线，正文外置只留 ref | 审计不可变，平台可随时清空 | 两套配置 + 存储与访问控制 |
| **副作用** | 失败重试 | outbox + `Idempotency-Key` | 可观察的恰好一次 | 依赖被调方实现幂等 |

每一条的依据都不是"经验上如此"，而是外部规范或源码——`docs/FOUNDATION.md` 里逐条给了出处。

其中一条我特意保留在文档里没绕开：**外部调用已返回、结果未落库时崩溃，重跑会再调一次**。对 LLM 是成本，对写操作只能靠被调方幂等兜住。这是这套设计里唯一消不掉的窗口，写进崩溃表第 3 行了。

---

## 一个真实的起点（实测，非设想）

上海市教委 2026 年应届生落户通知：

- 正文 **17 KB / 38 行 / 0 张表格**，全文不出现「72」
- 真正的评分办法在**附件**里，附件在**另一个域名**
- 搜索"上海应届生 72 分"，前 8 条全是**中介计算器**

政策不是不存在，是**散落、改版、且规则主体藏在附件里**。用户读到的公告是壳。

所以这个项目不卖"算得准"（已商品化），卖三件事：**可核对、敢不知道、可复现**。

---

## 一次请求经过什么

```
采集 → 条款化 → 规则结构化 → 画像 ─┐
                                    ├→ 判定 → 冲突检测 ─┐
                                    │   (四态)          ├→ 组装 → 核验 ─┐
                                    │                   │  (挂不上就删)  ├→ 门控 → 动作
                                    └───────────────────┴────────────────┘   ⇢ interrupt
                                                                             审计 → 评测
```

三个中断点全部落库：`clarify`（缺字段）、`gate_judgement`（判定要人确认）、`gate_action`（要写办理清单）。杀进程重启后从最近的 checkpoint 继续——**被中断的那个节点会整体重跑**，所以节点内所有副作用都幂等。

四态判定：`satisfied` / `unsatisfied` / `unknown` / `not_applicable`。
"不符合"和"不适用"必须分开——把两者混成一个 `no`，是最容易在面试里被问穿的地方。

---

## 状态

| 阶段 | 内容 | 状态 |
|---|---|---|
| S1 采集 | 574 份正文 / 337 城登记、327 可达 / 6 孤儿 / 5 份 PDF 数字被丢已修 | **可用** |
| S2 解析 | 5 种载体（HTML / PDF 文本层 / 扫描 OCR / DOCX / DOC）+ 表格结构，`v0.3.24` | **可用** |
| S3 抽取 | 文号 100%、成文 78%、印发 99%、发文机关 100%、废止关系 143 条 | **可用** |
| S4 结构化 | 8,228 条条款 / 6,519 条叶条款入索引 / 编号七级 + `part`（正文 vs 附件）+ `path=['前言']` | **可用** |
| S5 检索 | 混合召回 + 三态弃权（answer / no_direct_clause / refusal） | **可用** |
| S6 判定 | 只有落户（37 项 / 248 分 / 四态 + 区间） | **单事项** |
| S7 评测 | 官方 192 题（dev 114 / test 48 / holdout 30）+ 负样本 12/18 + 判定 30 + 行为 6；7 个套件、门禁、趋势 | **可用** |
| S8 编排 | 11 步状态机 / 两处 `interrupt` / 按条幂等 / 单页工作台（两栏、缺项一键补参）| **可用** |

**现在打开仓库，代码已经能跑一条完整链路**：`python -m tools.run "硕士毕业落户能加多少分" --profile your.json`
——会停在 `gate_action` 等你批，批准后写 3 条办理清单，再跑一次 `applied=0, reused=3`。

还没有的：第二个判定器、合并单元格、跨页续表、多城正文、CI 在自托管 runner 实跑。

---

## 面试官导航（5 分钟）

![一页架构](docs/design/architecture.png)

- [`docs/DECISIONS.md`](docs/DECISIONS.md) — 六个关键决策：背景 / 选择 / 替代方案 / 代价 / 证据
- [`docs/FAILURES.md`](docs/FAILURES.md) — 失败台账：现象、根因、修没修
- [`docs/EVAL-SPEC-v2.md`](docs/EVAL-SPEC-v2.md) — 冻结的评测口径（`eval/METRICS.json` v3.2 是人读的机器版）
- [`docs/PITCH.md`](docs/PITCH.md) — 简历四条、三分钟讲法、追问 Q&A

1. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 系统长什么样，八个环节各自的契约与验收
2. [`docs/FOUNDATION.md`](docs/FOUNDATION.md) — 底座凭什么可信：执行 / 状态 / 副作用 / 门控 / 观测 / 版本，每节带出处
3. [`docs/EVAL.md`](docs/EVAL.md) — 怎么证明它行：用例格式、指标门槛、消融、反刷分
4. [`docs/FUNNEL.md`](docs/FUNNEL.md) — 端到端漏斗：每一步掉多少、掉在哪
5. [`docs/RECALL-COMPARE.md`](docs/RECALL-COMPARE.md) — 四种召回器的对照与"一个都没上线"
6. [`docs/ABSTENTION.md`](docs/ABSTENTION.md) — 什么时候闭嘴，以及为什么阈值是 5.3 / 1.25
7. [`docs/CONSTRAINTS.md`](docs/CONSTRAINTS.md) — 约束清单：哪些事"必须永远成立"、在哪一行代码里强制、有没有测
8. [`docs/research/`](docs/research/) — 立项时的实测：岗位面经、开源盘点、六场景 curl 结果

想直接看"这人怎么想问题"的，读 [`docs/AUDIT.md`](docs/AUDIT.md)：五轮自审，包括我自己推翻的三条结论。

---

## 不做什么

- 不做实时政策订阅推送
- 不做多轮自由对话（对话只用于澄清字段）
- 不做全国覆盖（超范围明确拒答，并给覆盖声明）
- 不做"回答质量打分"（只评事实与行为，不评文采）

---

## 目录

```
docs/            设计与研究
adr/             架构决策记录（一个决策一页）
data/fixtures/   小体量测试语料（入库）
data/raw/        抓取的原文副本（不入库，可再生）
tests/           单元与集成测试
```

## 边界与待办（写在这里，避免含糊）

- [x] 许可证：MIT（`LICENSE`）
- [x] 判定正确率：30 条带画像用例，30/30，`critical_false_satisfied = 0`
- [ ] 首批城市清单与能力级别（L1 仅检索 / L2 可判定 / L3 可动作）
- [ ] 合并单元格与跨页续表（`沪人社规〔2023〕4号` 目前是一张表存成 3 张）
- [ ] CI 在自托管 runner 实跑（托管 runner 无语料，会 skip）

## 仓库结构

```
app/            domain / retrieval / judgement / answer / runtime / api
tools/          ingest（采集解析）、evalkit（评测）、jobs（定时）、scan、harvest
rules/          规则表（YAML，人从 PDF 抄，每项带页码）
eval/           冻结用例、口径（METRICS.json）、基线、报告
citypacks/      城市站点契约（YAML）
ops/            launchd 定时采集、恢复演示脚本
docs/           设计、评测口径、决策与失败台账
data/           原件（不入库，可再生）、派生索引、运行时库
```
