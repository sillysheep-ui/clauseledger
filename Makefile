.PHONY: eval-smoke eval-full eval-behavior eval-citation eval-gate

eval-smoke:
	uv run python -m tools.evalkit.run --suite smoke

eval-full:
	uv run python -m tools.evalkit.run --suite full

eval-judge:
	$(PY) -m tools.eval_judge --gate

eval-behavior:
	uv run python -m tools.eval_behavior

eval-memory:
	$(PY) -m tools.eval_memory

eval-citation:
	uv run python -m tools.eval_citation --sample 50

eval-diff:
	@echo "用法: python -m tools.eval_diff --a A.json --b B.json [--metric aec|rank5|rank10|answered]"

eval-gate:
	uv run python -m tools.eval_gate
