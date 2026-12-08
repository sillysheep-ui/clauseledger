.PHONY: install test index serve eval-pr eval-nightly eval-all eval-smoke eval-full eval-behavior eval-judge eval-memory eval-citation eval-gate eval-diff eval-trend eval-review

install:
	uv sync

test:
	uv run pytest -q

index:
	uv run python -m app.retrieval.index

serve:
	uv run python -m uvicorn app.api.server:app --port 8010

eval-pr:
	uv run python -m tools.evalkit --set pr

eval-nightly:
	uv run python -m tools.evalkit --set nightly --trials 3

eval-all:
	uv run python -m tools.evalkit --set all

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

eval-trend:
	uv run python -m tools.eval_trend

eval-review:
	uv run python -m tools.eval_review export --kind citation
