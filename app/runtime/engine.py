"""引擎：一次 run 从进来到出去，中间可能停很多次。

三条不变量（对应 docs/FOUNDATION.md §8 的验收）：
1. **每个 step 都有开始/结束两条事件**，崩溃后能看出死在哪；
2. **恢复只重入被中断的 step**，之前完成的不再跑；
3. **`act` 幂等**，重复恢复不会产生第二条待办。
"""
from __future__ import annotations

from . import tracing
from .gates import PendingGate
from .state import STEPS, RunState
from .steps import STEPS_FN
from .store import Store


def _next(name: str) -> str:
    i = STEPS.index(name)
    return STEPS[i + 1] if i + 1 < len(STEPS) else "done"


class Engine:
    def __init__(self, store: Store | None = None) -> None:
        self.store = store or Store()

    # ---- 创建 ----
    def start(self, question: str, profile: dict | None = None,
              session_id: str | None = None, advance: bool = True) -> RunState:
        given = dict(profile or {})
        # 会话记忆：这一轮给了画像就写成新事实（改口会保留旧行），没给就沿用。
        # 只继承"用户说过的事实"，不继承上一轮的结论/证据（结论必须重算）。
        changed = self.store.put_profile(session_id, given, source="user")
        profile = self.store.get_profile(session_id) or dict(given)
        state = RunState(run_id=self.store.new_id() if hasattr(self.store, "new_id") else _id(),
                         question=question, profile=profile,
                         trace_id=tracing.new_trace_id())
        self.store.put_profile(session_id, profile)
        self.store.commit(state, "run", "run_created",
                          {"question": question, "session_id": session_id,
                           "profile_inherited": (not given) and bool(profile),
                           "facts_changed": changed})
        return self.advance(state) if advance else state

    def save_plan(self, run_id: str) -> RunState:
        """用户点「保存为办理清单」：把已完成的 run 重新推进到写清单那一步。

        只在判定可执行时允许；已经是 waiting 的直接返回（幂等）。
        """
        st = self.store.load(run_id)
        if st.status == "waiting":
            return st
        j = st.judgement or {}
        if j.get("verdict") not in ("satisfied", "direct") or j.get("rejected"):
            raise ValueError("这个判定没有可执行的办理清单")
        if st.status != "done":
            raise ValueError(f"{run_id} 还没有结论，不能保存清单")
        st.want_plan = True
        st.status = "running"
        st.step = "gate_action"
        self.store.save(st)
        self.store.event(st, "gate_action", "plan_requested", {"by": "user"})
        return self.advance(st)

    # ---- 推进 ----
    def advance(self, state: RunState, decision: dict | None = None) -> RunState:
        import time
        while state.status == "running" and state.step != "done":
            name = state.step
            fn = STEPS_FN[name]
            self.store.event(state, name, "step_started", {"attempt": len(state.done_steps) + 1})
            t0 = time.time()
            try:
                with tracing.use_trace(state.trace_id), tracing.span(
                        f"step.{name}", **{"run.id": state.run_id, "step": name,
                                           "attempt": len(state.done_steps) + 1}):
                    nxt = fn(state, decision)
            except PendingGate as g:
                state.gate = g.as_dict()
                state.status = "waiting"
                state.updated_at = state.gate["opened_at"]
                self.store.commit(state, name, "gate_opened",
                                  {"kind": g.kind, "question": g.question, "payload": g.payload})
                return state
            except Exception as e:  # noqa: BLE001 - 失败必须落盘，不能静默
                state.fail(f"{type(e).__name__}: {e}")
                self.store.commit(state, name, "step_failed", {"error": state.error})
                return state
            decision = None          # 决定只消费一次
            if name not in state.done_steps:
                state.done_steps.append(name)
            state.advance_to(nxt or _next(name))
            self.store.commit(state, name, "step_finished",
                              {"ms": int((time.time() - t0) * 1000)})
        return state

    # ---- 恢复 ----
    def resume(self, run_id: str, decision: dict | None = None) -> RunState:
        state = self.store.load(run_id)
        if state.status == "done":
            # 已经跑完的 run 不允许再推一次：重复执行 = 重复副作用，宁可直接拒绝。
            raise ValueError(f"{run_id} 已完成，不能重复执行（需要重跑请新建 run）")
        if state.status == "running":
            # 崩溃恢复：进程在最外面被 kill 掉时，库里留着 status=running、step=X。
            # 这里**不加决定**，直接重入 X——被中断的 step 重跑一遍，
            # 之前的 step 不会重跑（state.step 已经指向中断点）。
            self.store.event(state, state.step, "run_recovered",
                             {"step": state.step, "done_steps": list(state.done_steps)})
            return self.advance(state)
        if state.status == "failed":
            raise ValueError(f"{run_id} 已失败（{state.error}），需要重跑请新建 run")
        if not state.gate:
            raise ValueError(f"{run_id} 没有待处理的审批（status={state.status}）")
        self.store.event(state, state.step, "gate_resolved", {"decision": decision or {}})
        state.gate = None
        state.status = "running"
        return self.advance(state, decision)

    # ---- 便捷 ----
    def run(self, question: str, profile: dict | None = None,
            approvals: dict[str, dict] | None = None) -> RunState:
        """一路跑到结束；`approvals` 按门槛类型预先给决定，用于批处理/测试。"""
        approvals = approvals or {}
        state = self.start(question, profile, advance=False)
        # 测试/批处理里预先给"批准写清单"，等价于用户先点了「保存为办理清单」
        if "action" in approvals:
            state.want_plan = True
        state = self.advance(state)
        guard = 0
        while state.status == "waiting" and guard < 10:
            guard += 1
            kind = (state.gate or {}).get("kind", "")
            if kind not in approvals:
                break
            state = self.resume(state.run_id, approvals[kind])
        return state


def _id() -> str:
    import uuid
    return "run_" + uuid.uuid4().hex[:12]
