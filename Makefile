.PHONY: setup lint test train serve docker-build eval-ci clean

setup:
	python -m venv .venv
	.venv/Scripts/python -m pip install -U pip
	.venv/Scripts/python -m pip install -e ".[dev]"

lint:
	.venv/Scripts/python -m ruff check src tests

test:
	.venv/Scripts/python -m pytest

train:
	.venv/Scripts/python -m src.train

serve:
	.venv/Scripts/python -m uvicorn src.api.main:app --reload --port 8000

docker-build:
	docker build -t rag-banking-assistant .

eval-ci:
	.venv/Scripts/python scripts/eval_ci.py --limit 30 --min-recall 0.70

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage
