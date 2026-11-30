# 记忆结构

> 一句话：**这不是聊天记录，是卷宗。** 记的是"用户说过什么事实、这句话在哪、什么时候说的"，不是"上次聊到哪了"。

## 0. 为什么这个项目的记忆不能按常规做法

大多数 Agent 的记忆是"把对话摘要塞进向量库，下次相似就捞出来"。这个项目不能这么做，原因很具体：

- 结论的代价是**用户据此辞职、迁户口、放弃一个 offer**。一条记错的事实（把本科记成硕士）会把 `unsatisfied` 翻成 `satisfied`，正好踩中唯一一条硬红线。
- 摘要不可回溯。用户问"我什么时候说过我交了社保"，系统要能指向**原话**，而不是一段模型改写过的概述。
- 政策会改版。存下来的结论在下一次修订后就是错的；如果记忆里存着结论，系统会拿旧结论当证据，形成自引用。

所以这里的记忆只有一条主线：**记输入和出处，结论每次重算。**

---

## 1. 四层，只有三层是记忆

| 层 | 存什么 | 存哪 | 生命周期 | 谁写 |
|---|---|---|---|---|
| **T0 运行态** | 图状态：slots、judgements、draft、citations | LangGraph checkpoint（Postgres） | 一次 run，可恢复 | 图节点 |
| **T1 会话** | 消息、澄清问答 | `messages` | 会话期，可删 | 节点 |
| **T2 档案** | 用户事实槽（学历、毕业年、社保月数…），每条带出处 | `profile_facts` | 长期，可删 | 抽取节点 + 用户确认 |
| T3 事实源 | 条款、规则、版本 | `documents` / `clauses` / `rules` | 长期，只追加 | ingest |

**T3 不是记忆。** 它是事实源，只被引用不被改写。把这条边界划清楚，才能回答"你的 RAG 和 memory 有什么区别"——RAG 检索的是**世界**，记忆存的是**你**。

---

## 2. 事实槽：四值语义，和判定同构

每个槽不是"有值 / 没值"，而是四种状态：

| status | 含义 | 例 |
|---|---|---|
| `known` | 用户说过 | "我是硕士" |
| `absent` | 用户明确说没有 | "我没交过社保" |
| `unknown` | 没提过 | 从没聊过社保 |
| `not_applicable` | 不适用 | 往届生问应届生条款 |

**「没说」和「说没有」在判定里是完全不同的输入。** 把两者合并，要么把缺失当满足（误判 satisfied），要么把沉默当否定（误判 unsatisfied）。这和判定层的四态是同一套哲学——不确定性必须显式存在，不能靠默认值消化。

## 3. 写入：只追加，不覆盖

```sql
create table profile_facts (
  id            uuid primary key,
  tenant_id     uuid not null,
  user_id       uuid not null,
  slot          text not null,          -- degree / graduation_year / social_insurance_months ...
  status        text not null check (status in ('known','absent','unknown','not_applicable')),
  value         jsonb,                  -- status=known 时才有
  source        text not null check (source in ('user','document','inferred')),
  evidence_ref  text,                   -- 消息 id 或条款 pin
  confidence    numeric,
  as_of         date not null,
  supersedes_id uuid references profile_facts(id),
  superseded_by uuid references profile_facts(id),
  created_at    timestamptz not null default now()
);
create index on profile_facts (tenant_id, user_id, slot, created_at desc);
```

用户改口（"我其实是硕士"）时**不 UPDATE 旧行**，而是插一条新事实、把旧行 `superseded_by` 指过去。当前值取 `superseded_by is null` 的那条。

代价是表会变大，收益是三件事：改口有痕迹、能评测"改口后结论是否翻转"、审计时能解释"当时为什么这么判"。

## 4. 写入的三道校验

1. **LLM 只提议，校验器落库**：`degree` 必须在枚举内、`graduation_year` 必须在合理区间，不合法一律落 `unknown`，不做"猜一个最接近的"。
2. **推断出来的事实不能单独支撑 satisfied**：`source=inferred` 的事实最高只能把结论带到 `unknown`，要用户确认才能升级。这条挡住了"模型自己推出来一个条件然后当成用户说的"。
3. **最小字段集**：只存判定需要的 10–12 个槽，不存简历全文。**每多存一个 PII 字段，就多一份责任**。

## 5. 读取：按 key 取，不按相似度取

**明确不用向量检索记忆。** 三个理由：

- 相似检索返回的是片段，不是"带 id 的事实"，引用链在这里断掉；
- 最近邻很可能捞到**已被 supersede 的旧值**；
- 检索错了没法解释——而"为什么用了这条记忆"和"为什么引这条条款"一样，必须能答。

读取就是一次按键 + 按时间排序的 SQL。真要做"我上次问过什么"，也是查 `runs` 表加时间过滤，不是相似度搜索。

## 6. 记忆会过期

事实有 `as_of`，规则有生效区间。两条规则：

- **跨会话回来**：如果最新事实早于语料版本变更日 180 天，重新确认时效性强的槽（社保月数、劳动合同、毕业年份），不直接复用。
- **语料版本变了**：同一用户同一事项的旧回答标"已过时"，重算。旧结论留在审计里，但**不允许被当作新结论的证据**（自引用计数必须为 0）。

## 7. 遗忘与审计的冲突

用户有权删记忆，审计要求留痕，两者直接冲突。解法是**把"能定位到人"和"审计需要的事实"拆开**：

- `profile_facts`、`messages`：可硬删（或加密后丢弃密钥）
- `runs`、`judgements`、`gate_decisions`：保留，但 `user_id` 用 HMAC 假名化，只存条款 pin、结论、时间
- 删掉记忆后，审计记录仍在，但**无法再关联到具体的人**

留存：消息 90 天，事实到用户删除为止，审计 2 年。

## 8. 会话内怎么压缩

- 最近 10 条消息原样保留；
- 更早的不做摘要，直接丢——**因为决策需要的信息已经在槽里了**，丢消息不丢状态；
- 如果一定要压 token，只压寒暄，且标注"非权威"；**永远不把结论写进记忆**。

这是"结构化状态 + 短上下文"的组合，而不是"长上下文 + 摘要"。后者在这个项目里是纯粹的风险。

## 9. 记忆怎么被评测

三条用例，全部可机检：

| 用例 | 断言 |
|---|---|
| **改口翻转** | 第一轮说本科→结论 X；第二轮说硕士→结论必须翻转，且旧事实仍在（supersede 链长度 2） |
| **跨会话重算** | 语料版本 V1 答过→ingest 到 V2（规则变了）→重开会话：trace 里 judge 节点必须重新执行，`answer.corpus_version == V2` |
| **记忆污染** | 所有 judgement 的证据引用必须指向 clause，指向历史消息/历史答案的引用数 = 0 |

指标：`profile_slot_accuracy`、`stale_answer_rate`（必须 0）、`self_citation_count`（必须 0）。

## 10. 不做什么

- 不做跨用户共享记忆（多租户隔离，一条 SQL 就能越界的事不做）
- 不让 Agent 自己决定记住什么——写入必须过校验器
- 不把对话摘要塞进向量库
- 不做偏好学习 / 个性化推荐
- 不记忆"用户上次的结论"——只记输入，结论重算

## 11. 落地顺序

| 里程碑 | 做什么 |
|---|---|
| M1 | T0 checkpoint + T1 消息 + 单轮跑通 |
| M3 | T2 事实槽 + supersede + 改口用例 |
| M5 | 过期重算 + 删除/审计分离 + RLS 策略 |

## 已实现：会话事实（sessions 表）

第一版只做"用户说过的事实"，不做结论记忆：

- 表：`sessions(session_id, profile, updated_at)`，与 `runs` / `events` / `actions` 同库。
- 写入：每次 `POST /api/runs` 带 `session_id` 与 `profile`，**只有 profile 非空才覆盖**。
- 继承：`profile` 为空时，按 `session_id` 取上次的画像；`run_created` 事件里记
  `{"session_id": ..., "profile_inherited": true}`，可审计。
- 不继承：上一轮的结论、证据、gate 状态——结论每次重算（避免把过期政策/旧判断当记忆）。
- 不通：不同 `session_id` 之间完全隔离；换浏览器/清 localStorage 即新会话。

**已升级为事实行（`profile_facts`）**：一个 key 一行，改口新增一行、旧行标
`status='superseded'` 并记 `supersedes_id`，历史不覆盖。`source` 三档：
`user`（用户填/答）、`inferred`（模型抽取，**不能单独支撑 satisfied**）、
`verified`（用户确认）。`get_profile()` 只返回 active 事实；`fact_rows()` 给审计看全部。

## 对照 Anthropic《The components of agent memory》

文章把 agent 记忆分成四层，外加一个离线巩固过程 **dreaming**。逐层对照：

| 文章 | 我们的对应 | 状态 |
|---|---|---|
| transcripts（可搜索事件日志） | `runs` + `run_events` + `traces.jsonl` | 已有，且每步落库 |
| memory notes（模型判断显著、写下的笔记） | `profile_facts` | 已有（v2：带来源与改口链） |
| representations（wiki 等结构） | 语料索引 `clauses` + 规则 YAML | **不做模型写的 wiki** |
| injected context（每次会话预加载） | prompt 里的 active 事实 + 未决问题 | 已有，<1 KB |
| dreaming（离线巩固） | 未做（计划：只产候选，不直接改 active） | 待做 |

**抄了三条**：
1. 注入层保持小（文章里 Claude Code 只加载 `MEMORY.md` 前 200 行/25 KB 当索引）；
2. 笔记要能拿 transcripts 对账（PokéCenter 错笔记的例子）→ 我们的 `inferred` 不能支撑判定；
3. 显著性交给模型、护栏放在代码（文章实测"固定规则只记失败"让 Opus 5 的记忆收益 −0.234）。

**没抄两条**：
1. **不做 wiki 表示层**：文章自己给了反例（某任务 wiki 203 KB，比 115 KB 原文还大 1.77×）。
   我们的"表示"是官方条款本身（页码 + sha256），模型再写一层摘要等于在证据链上插不可核验转述。
2. **不让 dreaming 自动改事实**：事实改错会直接改判定结论，dreaming 只允许写候选表，
   由人确认后才进 `active`。

**dreaming 的最小形态（未实现）**：夜间扫当天 `run_events` → 产出两类候选
（"用户改口"、"反复缺失的槽位"）→ 写 `memory_candidates` → 次日首轮提示用户确认；
不碰 `active`，不做自动合并。

## 怎么测"记忆有没有用"

判据：**记忆的效果必须落在判定上**。判定是代码算的、有 gold verdict，可以二值判，
不受"回复像不像"影响。四个数（`python -m tools.eval_memory`，用例在 `eval/memory_cases.json`）：

| 指标 | 定义 | 当前 | 门槛 |
|---|---|---|---|
| `verdict_accuracy_memory` | 同一会话连续追问，判定正确的比例 | **100%（6/6）** | ≥ baseline + 10pp |
| `verdict_accuracy_baseline` | 每轮当新会话（只给当轮画像） | 83%（5/6） | — |
| `inherit_accuracy` | 每轮结束后的 active 事实与期望集合一致 | **100%（6/6）** | ≥ 95% |
| `leaks` | 换 session 后带出别人的事实 | **0** | 必须 0 |

用例覆盖四类场景：改口（博士→硕士五项）、跨轮累积（分三轮补资料）、无关键词追问
（"还是刚才那个情况"）、会话隔离（另一个 session 拿不到）。每条用例带 `expect_verdict`
与 `expect_facts`，跑真实 pipeline（`RERANK=0`、`GENERATE=0`，以便无模型、秒级）。

**刻意不测的**：
- 回复措辞（不是这个功能的判据）；
- 模型抽取事实的准确率（`inferred` 目前没有入口，等有了要人工标 50 条）；
- 长期漂移（需要时间；用 `stale_facts(days=...)` 的注入时钟测，不是真等 180 天）。

**下一步**：把用例扩到 20 个会话 × 3 轮（覆盖缺槽位追问、改口后判定翻转、过期事实），
并把这四个数接进 `tools/eval_gate.py`。
