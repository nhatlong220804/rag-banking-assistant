VENV ?= .venv
PY = $(VENV)/bin/python

.PHONY: setup corpus ingest lint test serve docker-build eval-ci clean

setup:
	python -m venv $(VENV)
	$(PY) -m pip install -U pip
	$(PY) -m pip install -e ".[dev]"

corpus:
	$(PY) scripts/build_corpus.py
	$(PY) scripts/build_sqlite.py

ingest: corpus

lint:
	$(PY) -m ruff check src tests scripts

test:
	$(PY) -m pytest

serve:
	$(PY) -m uvicorn src.api.main:app --reload --port 8000

docker-build:
	docker build -t rag-banking-assistant .

eval-ci:
	$(PY) scripts/eval_ci.py --limit 30 --min-recall 0.95

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage
