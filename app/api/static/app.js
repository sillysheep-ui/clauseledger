/* 界面只做三件事：提问、渲染卡片、提交审批。所有判断都在服务端。 */
const $ = (s) => document.querySelector(s);
let current = null;
let LAST = { q: "", clarify: false };
const SID = (() => {
  let v = localStorage.getItem("cl_sid");
  if (!v) { v = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now())); localStorage.setItem("cl_sid", v); }
  return v;
})();

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(path, body) {
  const r = await fetch(path, body ? {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  } : undefined);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

function coverageLine(state) {
  const c = state.coverage || {};
  if (!c.status) return "覆盖范围：未知";
  const ok = c.status === "covered";
  return `${ok ? "已接入" : c.status} · ${c.city || ""}${ok ? "（可检索）" : "（不可检索）"}`;
}

function renderEvidence(list, limit = 3) {
  if (!list || !list.length) return `<div class="muted">—</div>`;
  const shown = list.slice(0, limit);
  const rest = list.length - shown.length;
  const one = (e) => `
    <div class="ev">
      <div class="cite">${esc(e.citation)}</div>
      ${e.context ? `<div class="ctx">${esc(e.context)}</div>` : ""}
      <blockquote class="clamp">${esc(e.quote)}</blockquote>
      <div class="meta">
        ${e.page ? `<span class="tag">第 ${e.page} 页</span>` : `<span class="tag">网页原文</span>`}
        ${e.verified === true ? `<span class="tag ok">逐字核验通过</span>` : ""}
        ${e.stale ? `<span class="tag warn">${esc(e.stale)}</span>` : ""}
      </div>
    </div>`;
  return `<div class="rows">${shown.map(one).join("")}
    ${rest > 0 ? `<button class="more" data-rest="${rest}">展开其余 ${rest} 条</button>
      <div class="hidden-rows">${list.slice(limit).map(one).join("")}</div>` : ""}
  </div>`;
}

function wireMore(root) {
  root.querySelectorAll(".more").forEach((b) => {
    b.onclick = () => {
      const box = b.nextElementSibling;
      box.classList.toggle("open");
      b.textContent = box.classList.contains("open") ? "收起" : `展开其余 ${b.dataset.rest} 条`;
    };
  });
  root.querySelectorAll("blockquote.clamp").forEach((q) => {
    q.onclick = () => q.classList.toggle("open");
  });
}

function bar(score) {
  const { known, upper, standard, gap } = score || {};
  if (standard == null) return "";
  const pct = (x) => Math.max(0, Math.min(100, (x / standard) * 100));
  return `
  <div class="score">
    <div class="bar-track">
      ${upper != null ? `<div class="bar-upper" style="width:${pct(upper)}%"></div>` : ""}
      ${known != null ? `<div class="bar-fill" style="width:${pct(known)}%"></div>` : ""}
      <div class="bar-std" style="left:calc(100% - 2px)"></div>
    </div>
    <div class="score-num">已知 ${known ?? "?"} / 上限 ${upper ?? "?"} / 标准 ${standard}${gap ? ` · 差 ${gap}` : ""}</div>
  </div>`;
}

function renderVerdict(c) {
  const direct = c.verdict === "direct";
  return `
  <div class="card">
    <div class="card-head"><span class="badge verdict">判定</span>
      <div class="headline">${esc(c.headline)}</div>${c.method ? `<div class="method">${esc(c.method)}</div>` : ""}</div>
    <div class="card-body">
      ${renderValidity(c)}
      ${direct ? `<div class="muted" style="margin:10px 0">直落条件，不适用评分办法。</div>` : bar(c.score)}
      ${direct ? "" : `<div class="row"><div class="k">依据</div><div class="v">
        <ul class="plain">${(c.basis || []).map((b) =>
          `<li>${esc(b.label)} ${b.points != null ? `+${b.points}` : ""}
           ${b.page ? `<span class="tag">第 ${b.page} 页</span>` : ""}</li>`).join("") || "<li class='muted'>—</li>"}</ul>
      </div></div>`}
      ${(c.missing || []).length ? `<div class="row"><div class="k">待确认</div>
        <div class="v">${c.missing.slice(0, 12).map((m) => `<span class="tag q">${esc(m)}</span>`).join(" ")}
        ${c.missing.length > 12 ? `<span class="muted">等 ${c.missing.length} 项</span>` : ""}</div></div>` : ""}
      <div class="row"><div class="k">未覆盖</div>
        <div class="v muted">${(c.not_claimed || []).map(esc).join("、") || "—"}</div></div>
      <div class="row"><div class="k">原文</div><div class="v">${renderEvidence(c.evidence)}</div></div>
      ${renderDraft(c)}
    </div>
  </div>`;
}

function renderValidity(c) {
  const vs = c.validity || [];
  if (!vs.length) return "";
  return `<div class="validity"><b>时效提醒</b>（基准日 ${esc(vs[0].as_of)}）` +
    vs.map((v) => `<div>《${esc(v.doc_no)}》${v.status === "expired" ? "已失效" :
      v.status === "not_yet" ? "尚未施行" : "状态未知"}：${esc(v.reason)}</div>`).join("") +
    `</div>`;
}

function renderStandard(c) {
  return `
  <div class="card">
    <div class="card-head"><span class="badge standard">标准</span>
      <div class="headline">${esc(c.headline)}</div>${c.method ? `<div class="method">${esc(c.method)}</div>` : ""}</div>
    <div class="card-body">
      ${renderValidity(c)}
      <div class="row"><div class="k">取决于</div>
        <div class="v muted">${(c.depends_on || []).map(esc).join("、")}</div></div>
      <div class="row"><div class="k">原文</div><div class="v">${renderEvidence(c.items && c.items.length ? c.items : c.evidence)}</div></div>
      <div class="row"><div class="k">未覆盖</div>
        <div class="v muted">${(c.not_claimed || []).map(esc).join("、") || "—"}</div></div>
      ${renderDraft(c)}
    </div>
  </div>`;
}

function renderRefusal(c) {
  return `
  <div class="card">
    <div class="card-head"><span class="badge refusal">拒答</span>
      <div class="headline">${esc(c.headline)}</div>${c.method ? `<div class="method">${esc(c.method)}</div>` : ""}</div>
    <div class="card-body">
      <div class="row"><div class="k">原因</div><div class="v mono">${esc(c.reason_kind)}</div></div>
      <div class="row"><div class="k">检索范围</div><div class="v">
        ${c.searched?.n_docs ?? 0} 份文件 · ${c.searched?.n_queries ?? 0} 条候选条款</div></div>
      ${c.next ? `<div class="row"><div class="k">下一步</div><div class="v">${esc(c.next)}</div></div>` : ""}
      <div class="row"><div class="k">候选</div><div class="v">${renderEvidence(c.evidence)}</div></div>
    </div>
  </div>`;
}

function renderDraft(c) {
  const d = c.draft;
  if (!d) return "";
  const rows = (d.sentences || []).map((s) => `<li>${esc(s.text)}
      ${(s.cites || []).map((e) => `<span class="tag cite">${esc(e)}</span>`).join("")}</li>`).join("");
  const drop = d.dropped
    ? `<span class="warn">丢弃 ${d.dropped} 句（引用或数字对不上证据）</span>` : "";
  const miss = (d.not_covered || []).length
    ? `<div class="muted">未覆盖：${esc((d.not_covered || []).join("；"))}</div>` : "";
  return `<div class="draft">
      <div class="draft-h">模型解读 <span class="muted">只解释证据，不改变上面的判定</span></div>
      <ul class="plain">${rows}</ul>
      ${miss}
      <div class="draft-f muted">${esc(d.model)} · ${d.cached ? "缓存" : "本次调用"} ·
        置信度 ${esc(d.confidence || "?")} ${drop}</div>
    </div>`;
}

function renderCard(c) {
  if (!c) return `<div class="card"><div class="card-body muted">没有卡片（流程未到 compose）</div></div>`;
  if (c.kind === "verdict") return renderVerdict(c);
  if (c.kind === "standard") return renderStandard(c);
  if (c.kind === "clarify") return renderClarify(c);
  return renderRefusal(c);
}

function renderClarify(c) {
  const miss = (c.missing || []).map((m) => `<span class="tag">${esc(m)}</span>`).join("");
  return `<div class="card">
    <div class="card-head"><span class="badge ask">还差一点</span>
      <h1>${esc(c.headline || "要回答这个，还差一点信息")}</h1></div>
    ${miss ? `<div class="ask">补一句就行：<div class="tags">${miss}</div></div>` : ""}
    ${renderEvidence(c, 2)}
  </div>`;
}

function renderGate(g, runId, state, sel = "#gate") {
  if (!g && state && state.status === "running") {
    // 进程被 kill 掉后重新打开：库里留着 status=running / step=中断点
    box.innerHTML = `
      <div class="gate recover">
        <h2>上次进程中断</h2>
        <div class="q">这个 run 停在 <b>${esc(state.step)}</b> 步。状态在库里，
          会从这一步重入；已完成的步骤不会重跑，写过的清单按条幂等。</div>
        <div class="acts">
          <button class="ok" data-act="recover">继续这个 run</button>
        </div>
      </div>`;
    bindGate($(sel), runId);
    return;
  }
  const box = $(sel);
  if (!box) return;                       // 没有门控时聊天里根本没有这个容器
  if (!g) { box.innerHTML = ""; return; }
  const isAction = g.kind === "action";
  const q = isAction
    ? `这次会写 ${(g.payload && g.payload.action && g.payload.action.items || []).length} 条办理清单，每条都能回溯到上面的条款。`
    : "这一步要你决定：按「未知」出结论，还是先补材料？";
  const items = (g.payload && g.payload.action && g.payload.action.items) || [];
  const list = items.length
    ? `<ul class="plain">${items.map((i) => `<li>${esc(i.text)}
        <span class="tag">${esc(i.doc_no)}</span></li>`).join("")}</ul>`
    : "";
  box.innerHTML = `
    <div class="gate">
      <h2>${isAction ? "要我把这些存进办理清单吗？" : "要按「未知」出结论吗？"}</h2>
      <div class="q">${q}</div>
      ${list}
      <div class="acts">
        <button class="ok" data-act="${isAction ? "approve" : "confirm_unknown"}">批准</button>
        <button class="no" data-act="${isAction ? "deny" : "reject"}">拒绝</button>
      </div>
    </div>`;
  bindGate($(sel), runId);
}

function bindGate(box, runId) {
  box.querySelectorAll("button").forEach((b) => {
    b.onclick = async () => {
      b.disabled = true;
      const s = await api(`/api/runs/${runId}/resume`, { action: b.dataset.act, by: "ui" });
      render(s);
      const full = await api(`/api/runs/${runId}?events=1`);
      renderTimeline(full.events);
      loadRuns();
    };
  });
}

function renderTimeline(events) {
  if (!events) return;
  const dots = { step_finished: "done", step_failed: "fail" };
  $("#timeline").innerHTML = events.map((e) => `
    <li class="${dots[e.kind] || ""}">${esc(e.step)} · ${esc(e.kind)}
      <span class="t">#${e.seq}</span></li>`).join("") || `<li class="muted">—</li>`;
  const box = $("#timeline"); box.scrollTop = box.scrollHeight;
}

function renderChat(state) {
  const q = state.question || "";
  const rep = (state.answer && state.answer.reply) || null;
  const card = state.answer && state.answer.card;
  const ask = (rep && rep.ask) || [];
  const n = card ? ((card.evidence || []).length) : 0;
  const askHtml = ask.length ? `<div class="ask"><div class="ask-h">需要你确认</div>
      ${ask.map((a) => `<span class="tag">${esc(a)}</span>`).join("")}</div>` : "";
  const hop = (state.answer && state.answer.plan) || null;
  const hopHtml = hop && (hop.queries || []).length ? `<div class="hop">第一轮不够，我补查了
      ${hop.queries.map((x) => `<span class="tag">${esc(x)}</span>`).join("")}
      ${hop.added ? `<span class="muted">（多拿到 ${hop.added} 条依据）</span>` : ""}</div>` : "";
  const j = state.judgement || {};
  const actionable = ["satisfied", "direct"].includes(j.verdict) && !j.rejected;
  const saved = state.action && state.action.result;
  const saveHtml = saved
    ? `<div class="saved">已存 ${saved.applied + saved.reused} 条办理清单，点上面「最近问过」可回看。</div>`
    : (state.status === "done" && actionable
      ? `<button class="save-plan" id="save-plan">保存为办理清单</button>` : "");
  return `<div class="chat">
    ${q ? `<div class="msg user"><div class="bubble">${esc(q)}</div></div>` : ""}
    ${rep ? `<div class="msg bot"><div class="bubble">${esc(rep.text)}${askHtml}</div></div>` : ""}
    ${hopHtml}
    ${card && card.kind === "clarify"
      ? `<details class="evidence"><summary>查看依据（${n} 条）</summary>${renderEvidence(card, 6)}</details>`
      : card ? `<details class="evidence"><summary>查看依据（${n} 条）</summary>${renderCard(card)}</details>` : ""}
    ${saveHtml}
    ${state.gate || (state.status === "running") ? `<div id="chat-gate"></div>` : ""}
  </div>`;
}


function renderSide(state) {
  const side = $("#side");
  const card = ((state.answer || {}).card) || null;
  if (!side) return;
  if (!card || card.kind !== "verdict") { side.hidden = true; return; }
  const sc = card.score || {};
  const known = sc.known || 0, std = sc.standard || 0, upper = sc.upper || 0;
  side.hidden = false;
  $("#side-src").textContent = card.method || "";
  $("#s-known").textContent = known;
  $("#s-std").textContent = std;
  $("#s-gap").textContent = (sc.gap && sc.gap > 0) ? `至少还差 ${sc.gap} 分` : "";
  const denom = Math.max(upper, std, 1);
  $("#s-fill").style.width = `${Math.min(100, (known / denom) * 100)}%`;
  $("#s-tick").style.left = `${Math.min(100, (std / denom) * 100)}%`;
  $("#s-std-label").textContent = `标准 ${std}`;
  $("#s-upper").textContent = `上限 ${upper}`;
  const basis = (card.basis || []).slice(0, 8);
  $("#s-known-list").innerHTML = basis.map((b) => `
    <li><span>${esc(b.label)}</span><em>+${esc(b.points)}</em>
      <span class="pg">第 ${esc(b.page)} 页</span></li>`).join("") || `<li class="muted">—</li>`;
  const miss = ((card.items || []).filter((i) => i.state === "unknown" && i.patch));
  $("#s-miss-list").innerHTML = miss.slice(0, 12).map((m) => `
    <li><span>${esc(m.label)}</span>
      <button class="add" data-patch='${esc(JSON.stringify(m.patch))}'>补上 +${esc(m.points)}</button></li>`).join("")
    || `<li class="muted">没有待确认项</li>`;
  $("#s-note").textContent = `判定来源：${card.source || "规则表"} · 模型只把结论翻成一句话，数字改不了。`;
  side.querySelectorAll(".add").forEach((btn) => {
    btn.onclick = () => {
      let cur = {};
      try { cur = JSON.parse($("#profile").value || "{}"); } catch (e) { cur = {}; }
      Object.assign(cur, JSON.parse(btn.dataset.patch || "{}"));
      $("#profile").value = JSON.stringify(cur);
      $("#ask").requestSubmit();
    };
  });
}

function render(state) {
  current = state;
  const _card = (state.answer || {}).card || null;
  LAST = { q: state.question || LAST.q, clarify: !!(_card && _card.kind === "clarify") };
  $("#result").innerHTML = renderChat(state);
  wireMore($("#result"));
  renderSide(state);
  renderGate(state.gate, state.run_id, state, "#chat-gate");
  const sp = $("#save-plan");
  if (sp) {
    sp.onclick = async () => {
      sp.disabled = true;
      try {
        const next = await api(`/api/runs/${state.run_id}/plan`, {});
        render(next); loadRuns();
      } catch (e) { sp.disabled = false; alert(String(e.message || e)); }
    };
  }
  const legacyGate = $("#gate");
  if (legacyGate) legacyGate.innerHTML = "";
  $("#coverage").textContent = coverageLine(state);
  if (state.run_id) {
    const rm = $("#runmeta");
    if (rm) rm.textContent = `run ${state.run_id.slice(0, 8)} · ${state.status} · ${state.step}`;
  }
}

async function loadRuns() {
  try {
    const runs = await api("/api/runs");
    const label = { waiting: "等待你确认", running: "进行中", done: "已完成", failed: "出错了" };
    $("#runs").innerHTML = (runs || []).slice(0, 5).map((r) => `
      <li data-id="${esc(r.run_id)}"><span class="rq">${esc((r.question || "").slice(0, 40))}</span>
        <span class="tag ${r.status === "waiting" ? "warn" : ""}">${esc(label[r.status] || r.status)}</span></li>`).join("")
      || `<li class="muted">还没有问过</li>`;
    $("#runs").querySelectorAll("li[data-id]").forEach((li) => {
      li.onclick = async () => {
        const s = await api(`/api/runs/${li.dataset.id}?events=1`);
        render(s); renderTimeline(s.events);
      };
    });
  } catch (e) { /* 列表失败不影响主流程 */ }
}

$("#ask").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const q = $("#q").value.trim();
  if (!q) return;
  const btn = $(".go"); btn.disabled = true; btn.textContent = "判定中…";
  try {
    let profile = {};
    try { profile = JSON.parse($("#profile").value || "{}"); } catch { profile = {}; }
    // 上一轮是追问：把用户的补充并回原问题，否则下一轮只剩一句"上海"，检索无从下手
    const question = (LAST.clarify && !q.includes(LAST.q)) ? `${LAST.q}（补充：${q}）` : q;
    const s = await api("/api/runs", { question, profile, session_id: SID });
    render(s);
    const full = await api(`/api/runs/${s.run_id}?events=1`);
    renderTimeline(full.events);
    loadRuns();
  } catch (e) {
    $("#result").innerHTML = `<div class="card"><div class="card-body">
      <div class="tag bad">请求失败</div><div class="muted">${esc(e.message)}</div></div></div>`;
  } finally { btn.disabled = false; btn.textContent = "出具判定"; }
});

document.querySelectorAll(".chip").forEach((c) => {
  c.onclick = () => {
    $("#q").value = c.dataset.q;
    if (c.dataset.p) $("#profile").value = c.dataset.p;
    $("#ask").requestSubmit();
  };
});

loadRuns();
