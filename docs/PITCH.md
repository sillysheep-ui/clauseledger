# 简历与讲法（2026-11-26 口径）

## 一、简历四条

1. **Verdict-First Retrieval（判定先行检索）**：把 RAG 从"检索→生成"改成"检索取证→规则判定→受约束解释"三段，
   判定与措辞解耦；判定路径零模型调用，同一输入可复算，结论可回溯到条款的页码与字符区间。
2. **政策知识层**：多源采集 + 七级编号结构化（574 份文件 / 89 万字 / 7,713 条条款 / 6,035 条叶子），
   并建立效力时间轴（区间 + 延期链 92 条边、33 份被延长），支持 as-of 判定同一问题在不同年份的不同答案。
3. **可审计运行时**：11 步可恢复状态机 + 两道人工门控 + 副作用幂等键；进程被 kill -9 后恢复
   `applied=0 / reused=3`，重复批准返回 409；6 条终态断言（零动作、恰好 N 条、恢复不重复）全部通过。
4. **评测体系**：冻结 dev/test/holdout（114/48/30）+ 负样本 30；主指标为证据覆盖 AEC、拒答 2×2、
   Groundedness、判定混淆矩阵与行为断言；分母无条件、失败归类到七类、配门禁与夜间回归。

## 二、三分钟讲法

**问题**：政策问答的失败不是"答不出"，是"答错还像对的"——条文有版本、有地域、有主体条件，
模型给一段通顺的话，没人能核。

**定位**：不做通用问答，做"可签字的判定"。一句话：检索只取证，判定独立一步且带时间，生成只解释判定。

**三个设计取舍**：
- 判定不交给模型（规则 37 项 / 248 分，带页码；unknown 按上限计入，不给假确定）；
- 时间是一等维度（有效期区间 + 延期链 + as-of，而不是一个"是否有效"字段）；
- 证据到字符区间（doc_no + path + page + offset + sha256；引用可点回原文）。

**数字**：574 份 / 89 万字 / 7,713 条款；AEC 47%（114 题全量口径，其中 44 题是标注缺口；可核对 70 题上 56%）；
拒答 12/12 与 18/18、误答 0；行为断言 6/6；dev/test/holdout 114/48/30。

**边界**：判定准确率尚未评测（缺 30 条标注）；误拒 18% 是已知问题；只有上海 1 城有正文。

## 三、追问与回答

| 追问 | 回答 |
|---|---|
| 为什么不用 agent 全自动？ | 判定链路必须可复现、可归责；agent 只放在取证段（路由 demo 9/10、0.84s/题），探路用 agent、定案用 workflow。 |
| 为什么判定不交给 LLM？ | 37 项规则可复算、零模型调用、每项带页码；模型负责解释与候选抽取，结论由代码算。 |
| AEC 为什么只有 47%？ | 44/114 是标注缺口——官方答案句不在标题对应文件的叶子里；可核对子集 56%，下一步按"答案句所在条款"重标。 |
| 误拒 18% 怎么回事？ | 生产默认判据的真实代价；正在把 21 条拆成覆盖闸/领域闸/充分性闸三类。 |
| 和 RAGFlow 有什么区别？ | 它是 chunk 中心、检索黑盒；我们条款中心（页码+字符区间）、判定与审计自有。 |
| 和 OpenFisca 有什么区别？ | 它算钱（参数化规则），我们算"适用性 + 引用 + 审计"；规则层可借它的日期参数化。 |
| 评测可信吗？ | 冻结三划分 + 无条件分母 + Wilson 区间 + 失败归类 + 门禁；判定准确率未测，不编。 |
| 规模多大？ | 574 份 / 89 万字 / 7,713 条款 / 6,035 叶条款；单机 SQLite；MIT 开源。 |

## 四、不要写

- 文件级 `R@10`、`pass@k`、"准确率 90%+"；
- "支持多 Agent 协作"（只有路由 demo，未接生产）；
- "企业级"堆词（没有多租户、RBAC、HA）；
- 把判定准确率写成"高"——它还没测。

## 五、简历体（对齐样例句式，2026-11-26）

**背景与目标**：政策问答的失败高度集中而非发散——条文有版本与地域、模型给出的通顺答案无法回溯、
"不确定"被说成"确定"；目标：分别从判定可复算、证据可定位、状态可恢复三个方向补齐，
使系统在覆盖不足时明确拒答而非猜测。

- **判定先行检索**：把 RAG 从"检索→生成"重构为"检索取证→规则判定→受约束解释"三段，判定与措辞解耦——
  规则层 37 项 / 248 分逐项带页码、零模型调用、同输入可复算，unknown 按区间上限计入而不折叠为 0 分；
  双口径验收：证据覆盖 AEC 47%（114 题无条件分母，其中 44 题为标注缺口，可核对子集 56%），
  拒答 12/12 与 18/18、误答 0。
- **政策知识层与时效**：采集—解析—条款化走七级编号（574 份 / 89 万字 / 7,713 条款 / 6,035 叶条款），
  扫描件与表格用 Vision 坐标重建（66 张表、1,101 行）；把"是否有效"从单值字段升级为有效期区间 + 延期链
  （92 条边、33 份被延长），支持 as-of 判定——同一问题在 2022 与 2026 给出不同且可解释的结论。
- **可审计运行时**：11 步可恢复状态机承载判定、门控与副作用——状态与事件落 SQLite（WAL），
  写操作按条幂等键落库，两道人工门控在停住前先出卡；三道防线收敛运行时风险：恢复防线
  （kill -9 后 `applied=0 / reused=3`、重复批准 409）、权限防线（非辖区不进入判定器，`judge.source=none`）、
  观测防线（每步一个 OTel span、事件可回放）；6 条终态断言全绿。
- **评测体系**：把"12 道冒烟题 + 名次指标"换成冻结集与失败归类——dev/test/holdout 114/48/30 + 负样本 30，
  主指标为证据覆盖 AEC、拒答 2×2、Groundedness、判定混淆矩阵与行为断言，分母无条件；114 题一次归因
  即拆出 stale_gold 44（标注缺口）、retrieval_miss 31、ok 39，把"要不要调检索"变成"先补标注"；
  门禁进 CI（误答=0、两类拒答 100%、AEC 不掉 5pp；PR 冒烟 + 夜间全量），行为套件 6/6
  （零动作、恰好 N 条、恢复不重复、非辖区不判定）。

## 六、术语密集版（可审计运行时）

- **可审计运行时（durable execution + HITL）**：以 checkpointed state machine 承载 11 个 stage，state 外置、
  append-only event log 落地（SQLite WAL、single-writer），支持 crash 后 resume-from-checkpoint 与
  事件级 replay；副作用侧采用 per-item idempotency key，把 at-least-once 投递收敛为**可观察的 effectively-once**
  （崩溃恢复后 `applied=0 / reused=3`，重复审批返回 409 conflict）；HITL 双闸（judgement gate / action gate）
  在 suspend 前完成 card materialization，杜绝 blind approval；authorization 采用 fail-closed：非辖区与未覆盖域
  在 applicability 层 short-circuit（`judge.source=none`），不进入裁决器；observability 为 span-per-stage 的
  OTel trace 树（8,916 spans）支撑 run 级回放；6 条 terminal-state assertion（零副作用、恰好 N 条、
  幂等键唯一、恢复不重复）作为 behavioral contract 纳入 CI。

术语对照（面试被追问时用）：

| 术语 | 在我们的实现里 |
|---|---|
| durable execution / resume-from-checkpoint | `runs.step` 推进前落盘，重启从该 step 重入 |
| event-sourced / append-only log | `run_events` 只追加、带 run 内 `seq`，可回放 |
| single-writer + WAL | SQLite WAL，`BEGIN IMMEDIATE`，单进程写 |
| effectively-once | at-least-once + per-item idempotency key（`INSERT OR IGNORE`） |
| 409 conflict | 已完成的 run / 已消费的 gate 再提交时返回冲突 |
| HITL suspend / blind approval | `PendingGate` 前先 `cards.build()` 写进 state，审批页非空 |
| fail-closed authorization | coverage 不允许检索时直接判 unknown/blocked，不进判定器 |
| span-per-stage | 每 step 一个 OTel span，一个 run 一棵 trace 树 |
| terminal-state assertion | 只看 DB 终态（行数/键唯一/事件存在），不看自然语言 |
