# ClauseLedger · 条款账本

[![ci](https://github.com/sillysheep-ui/clauseledger/actions/workflows/ci.yml/badge.svg)](https://github.com/sillysheep-ui/clauseledger/actions/workflows/ci.yml)
[![license](https://img.shields.io/badge/license-MIT-black)](LICENSE)
[![python](https://img.shields.io/badge/python-3.13-3776AB)](pyproject.toml)

> 输入你的情况，输出**你能办哪条政策、凭什么、还差什么**。
> 每条结论都能点回官方原文的某一句；判不了就明说缺什么，而不是编一个答案。

*Verdict-first retrieval for policy documents: retrieval only finds the clause, a rule table decides, and the LLM only explains — every claim traces back to a page and a character offset.*

**一句话架构**：规则下结论，检索负责找条款，LLM 只负责解释。
**名字取自账本**：只追加不覆盖、可对账、可回放。

## 仓库地图

| 你想看 | 去哪里 |
|---|---|
| 产品怎么跑（提问 → 判定卡 → 办理清单） | [`app/api/`](app/api/)、[`app/runtime/`](app/runtime/) |
| 政策怎么变成可引用的条款 | [`tools/ingest/`](tools/ingest/)、[`docs/PIPELINE.md`](docs/PIPELINE.md) |
| 判定怎么做（规则表 + 四态） | [`rules/`](rules/)、[`app/judgement/`](app/judgement/)、[`docs/LUOHU.md`](docs/LUOHU.md) |
| 评测怎么做（套件 / 门禁 / 趋势） | [`tools/evalkit/`](tools/evalkit/)、[`eval/`](eval/)、[`docs/EVAL-AUTOMATION.md`](docs/EVAL-AUTOMATION.md) |
| 设计取舍与失败记录 | [`docs/DECISIONS.md`](docs/DECISIONS.md)、[`docs/FAILURES.md`](docs/FAILURES.md) |
| 复现步骤 | [`docs/REPRODUCE.md`](docs/REPRODUCE.md)、下方「快速开始」 |
| 全部文档 | [`docs/README.md`](docs/README.md)（按目的分类，不必全读） |

> 仓库**不附政策原文**（`data/raw` 只留哈希与元数据）。完整跑通服务要先采集（约 10 分钟）；只看代码与评测，`make test` 即可。

---

## 目录

- [项目结论](#项目结论)
- [评测现状](#评测现状2026-12-08)
- [系统怎么跑](#系统怎么跑)
- [为什么不是又一个 RAG Demo](#为什么不是又一个-rag-demo)
- [五个试过但没用的方案](#五个试过但没用的方案)
- [崩一次给你看](#崩一次给你看)
- [评测怎么跑](#评测怎么跑)
- [快速开始](#快速开始)
- [仓库结构](#仓库结构)
- [当前边界](#当前边界)
- [文档索引](#文档索引)

---

## 项目结论

**它是什么**：一个只覆盖上海人社 + 教委政策的判定系统。检索负责取证，规则表负责下结论，模型只负责把结论翻成人话；每条证据带 `doc_no + path + page + 字符区间`，判不了就输出 `unknown` 并进入人工确认。

- **判定可复现**：落户评分 37 项 / 248 分 / 每项带页码，判定路径**零模型调用**；30 条带画像用例 **30/30**，`critical_false_satisfied = 0`（红线）；
- **证据可回溯**：574 份文件 / 894,136 字 / 8,228 条条款 / 6,519 条叶条款；每条证据能指到原件页码与字符偏移，I0 断言保证 `text == 全文[start:end]`；
- **时间是一等维度**：有效期建模成区间 + 92 条延期边（81 份被延长），支持任意时点判定——同一问题在 2022 与 2026 会给出不同且可解释的答案；
- **状态可恢复**：11 步状态机 + 两道人工门控 + 按条幂等；`kill -9` 后 `applied=0 / reused=3`，重复批准返回 409；6 条终态断言进 CI。

**它不是什么**：不是通用政策助手，不是全国覆盖，不是多轮自由对话，不是"LLM 读完自己下结论"。

## 评测现状（2026-12-08）

口径冻结在 [`docs/EVAL-SPEC-v2.md`](docs/EVAL-SPEC-v2.md)，机器版 [`eval/METRICS.json`](eval/METRICS.json) v3.2。默认配置：候选池 100 → 重排全部候选 → 装配 30 条（单题检索约 11.6s）。

| 指标 | 数值 | 口径 |
|---|---|---|
| 证据覆盖 AEC | **50%（57/114）** | dev；无条件分母，34 题为标注缺口（`stale_gold`）；可核对 80 题上 **71%** |
| 文档级召回 M1a | **87%（99/114）** | 金标文件进最终证据 |
| 条款级召回 M1b | **85%（35/41）** | 金标条款进最终证据；lookup 子集，非随机 |
| 判定正确率 | **30/30 = 100%**（95% CI 89–100%） | 四态用例；用户已对照原件 p21–p26 复核，并修正一处规则错误（校级荣誉 2→1） |
| 行为断言 | **6/6** | 零动作、恰好 N 条、恢复不重复、非辖区不判定 |
| 拒答 | 域内 **11/12**、域外 **18/18** | 域内 1 条误答是**已知红线，未修** |
| 误拒 | **20/114**（可核对 **10/80 = 12.5%**） | 按闸归因：检索没捞到 28、领域闸 3、证据够却拒 4、阈值判弱 3 |

- dev 是调参用的，天然偏乐观；test/holdout 见 [`docs/EVAL-FINAL.md`](docs/EVAL-FINAL.md)。
- 名次类指标（R@10 / P@1）已**退役**，只作诊断，不作结论。
- 「解释句含官方事实 42.1%」测量于旧语料，**待复测**。

## 系统怎么跑

```mermaid
flowchart LR
    C["采集<br/>栏目快照 / 每日增量"] --> R["原件<br/>sha256 命名，不改字节"]
    R --> P["解析<br/>HTML/PDF/OCR/DOCX/DOC + 表格"]
    P --> CL["条款<br/>七级编号 + 页码 + 字符区间"]
    CL --> V["时效<br/>区间 + 延期链 + as-of"]
    V --> IX["索引<br/>BM25 + dense + cross-encoder"]

    Q["问题 + 画像"] --> CV{"覆盖闸<br/>地区"}
    CV -->|未接入| REF["拒答<br/>not_covered"]
    CV --> RT["检索<br/>池 100 → 重排 → 装配 30"]
    RT --> J["判定<br/>规则表 · 四态 + 区间"]
    J --> G1{"门控 ①<br/>unknown 才停"}
    G1 --> CO["装配回复<br/>模板 + 引用"]
    CO --> VE["核验<br/>引用 / 数字"]
    VE --> G2{"门控 ②<br/>写入前批准"}
    G2 --> AC["副作用<br/>按条幂等键"]
    AC --> F["审计<br/>events + OTel"]

    classDef model fill:#f8e7d2,stroke:#d79b5b,color:#3d2b1a;
    classDef code fill:#e4efe6,stroke:#7fa98a,color:#1f3a2c;
    classDef data fill:#e3edf8,stroke:#7d9fc4,color:#1c2f45;
    classDef out fill:#22453b,stroke:#22453b,color:#ffffff;

    class RT,CO model;
    class C,P,CL,V,IX,CV,J,G1,G2,VE,AC,F code;
    class R,Q,REF data;
```

> 橙色是模型参与的三处（检索判据/多跳、回复措辞、引用核验）；绿色是代码；蓝色是数据与输入输出。
> **判定不在橙色里**——`app/judgement/luohu.py` 只吃画像与规则 YAML。

**证据链**：回答句 → 判定 → 规则项 → 条款 → 页码 + 字符区间 → 原件 sha256。
每一步都能在 `run_events` 里找到对应事件；杀进程重启后从最近的 checkpoint 继续，被中断的节点整体重跑，所以节点内所有副作用都幂等。

**三张卡**：判定（分数/缺口/依据）、标准（找到了哪些条款，结论取决于你的情况）、拒答（为什么不能答、检索范围多大），外加一条对话式回复；证据默认折叠。

![工作台](docs/shots/demo-workbench.png)

## 为什么不是又一个 RAG Demo

同样的需求，常规做法与本项目只在五处分歧。每处都是**用成本换性质**：

| 位置 | 常规做法 | 本项目 | 换到了什么 | 付出了什么 |
|---|---|---|---|---|
| **判定** | LLM 读检索结果直接下结论 | 规则表判定，LLM 只解释 | 结论可测、可复现、可归因 | 规则要人从 PDF 抄，误差被推到解析层 |
| **状态** | 只存 checkpoint | checkpoint 是恢复源，`run_events` 是审计真源 | 崩溃可恢复 + 事后可举证 | 两份状态要一条对账兜底 |
| **审批** | 一个 `approved` 布尔 | 状态机：参数哈希 + nonce + TTL + 消费标记 | "批了没执行"与"执行了没批"都查得出 | 门控 UI 半天，对账一天 |
| **观测** | 一套 trace 全量存 | 审计/调试两条管线，正文外置只留 ref | 审计不可变，平台可随时清空 | 两套配置 + 访问控制 |
| **副作用** | 失败重试 | outbox + `Idempotency-Key` | 可观察的恰好一次 | 依赖被调方实现幂等 |

<details>
<summary><b>五个试过但没用的方案</b>（点了展开；代码和数字都留在仓库里）</summary>

| 方案 | 结果 | 为什么没用 |
|---|---|---|
| 稠密召回（bge-small-zh） | hit@1 55.4%→56.5%，p=1.000 | 与 BM25 的候选池几乎重合，救不回难题 |
| RRF 混合 | 60.9%，p=0.267 | 两路都只把候选从第 11 名挪到第 4 名，进不了前 3 |
| cross-encoder 重排 | 弱基线 +6~8pp；我们的融合池上 **51.0%→40.6%**（6 好 16 坏） | 重排修的是弱基线的排序噪声；融合已经吃掉一部分，再叠一层会把文号错的条款顶上来 |
| 结构前缀 / LLM 上下文（复刻 Anthropic Contextual Retrieval） | 63%→57~59%；2026-12-02 hybrid 三臂复测 M1a 86.0→87.7→86.8 | 条款太短（中位 75 token），加 50–100 token 占 40%，BM25 长度归一化扣分 |
| 文档级分数聚合（DHR 式） | 56%→46%（α 越大越差） | 长文件的多条平庸条款累加，挤掉真正对口的小文件 |

结论：**瓶颈不在"换哪种召回器"，在排序与决策**。详见 [`docs/RECALL-COMPARE.md`](docs/RECALL-COMPARE.md)、[`docs/RANK-PROBES.md`](docs/RANK-PROBES.md)。
</details>

<details>
<summary><b>崩一次给你看</b>（两个中断点，约 40 秒）</summary>

```bash
bash ops/demo_recovery.sh
```

- A：停在"等人批准"时 `kill -9`，重启后原 run 继续，`applied=3 / reused=0`，再批一次 409；
- B：办理清单**已经写进库**、`step_finished` 还没落盘时硬退出，恢复后 `applied=0 / reused=3`——重跑了一遍，一条没多。

语义：at-least-once 重入 × 按条幂等 = **可观察的恰好一次**；不承诺物理恰好一次（外部系统靠对方的幂等键）。见 [`docs/RECOVERY.md`](docs/RECOVERY.md)。
</details>

## 评测怎么跑

```bash
python -m tools.evalkit --set pr        # judge + behavior + smoke + freeze（约 5 分钟）
python -m tools.evalkit --only full     # dev/test/holdout 全量（约 40 分钟）
python -m tools.evalkit --only smoke --trials 3   # 稳定性 / pass^3
python -m tools.eval_gate               # 硬/软门禁；硬违规 exit 2
```

七个套件：`judge`（判定 30 条）、`behavior`（6 条终态断言）、`freeze`（口径校验）、`smoke` / `full`（检索与证据）、`memory`（跨会话继承）、`citation`（引用保真抽样）。

- 每次跑落一个 bundle：`eval/runs/<stamp>/`（manifest + summary + suites + logs），`eval/LATEST` 指最新；
- 每次跑记录 git sha、语料 hash、开关、模型 id、口径版本；缓存键 **v5** 同源，改代码/换语料/换开关都会失效；
- 门禁：误答 0、两类拒答 100%、判定红线 0、行为 6/6、冻结无违规 → 硬失败；AEC 低于基线 5pp → 软失败（`--allow-regress` 放行）。

## 快速开始

```bash
make install          # uv sync
make test             # 250+ 单测，不需要语料
make index            # 建条款索引（需要 data/processed）
make serve            # http://127.0.0.1:8010/
```

要跑通服务需要语料：按 [`docs/REPRODUCE.md`](docs/REPRODUCE.md) 采集（约 10 分钟）→ `make index && make serve`；
哪些能复现、哪些不能（OCR 引擎、API 随机性、语料漂移）都写在那份文档里。
只想看判定：`python -m tools.run "硕士毕业落户能加多少分" --profile your.json`。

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

## 当前边界

- 只有上海：1 个部门（人社）+ 1 份教委文件，574 份正文；公安/医保/住建/税务/民政等 0；区级 0；办事指南 0。
- 只有 1 个事项能判定（应届生落户）；其余事项是 `unknown`，不是"不满足"。
- 表格：合并单元格未建模、跨页续表未合并（`沪人社规〔2023〕4号` 一张 15 行表存成 3 张）。
- 扫描件（103 份）走 OCR，无结构识别；`.doc` 依赖 macOS `textutil`。
- CI 在托管 runner 上因无语料会 skip；夜间全量需要自托管 runner。
- 判定用例由实现者出题，已做一次外部复核，但不是盲标。
- 生成层（解释句）测量于旧语料，待复测；不做多轮自由对话。

## 文档索引

| 文档 | 内容 |
|---|---|
| [`docs/README.md`](docs/README.md) | 全部文档的分类索引（15 分钟 / 1 小时两条阅读路线） |
| [`docs/REPRODUCE.md`](docs/REPRODUCE.md) | 复现边界：能复现什么、不能复现什么、环境与时耗 |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | 六个关键决策：背景 / 选择 / 替代 / 代价 / 证据 |
| [`docs/FAILURES.md`](docs/FAILURES.md) | 失败台账：现象、根因、修没修 |
| [`docs/EVAL-SPEC-v2.md`](docs/EVAL-SPEC-v2.md) | 冻结的评测口径与指标-代码映射 |
| [`docs/PITCH.md`](docs/PITCH.md) | 简历四条、三分钟讲法、追问 Q&A |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 八个环节的契约与验收 |
| [`docs/FOUNDATION.md`](docs/FOUNDATION.md) | 底座凭什么可信：执行 / 状态 / 副作用 / 门控 / 观测 / 版本 |
| [`docs/AUDIT.md`](docs/AUDIT.md) | 五轮自审，包括我自己推翻的结论 |

## 不做什么

- 不做实时政策订阅推送
- 不做多轮自由对话（对话只用于澄清字段）
- 不做全国覆盖（超范围明确拒答，并给覆盖声明）
- 不做"回答质量打分"（只评事实与行为，不评文采）

---

MIT License · 名字取自账本：只追加不覆盖、可对账、可回放。
