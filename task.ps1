<#
.SYNOPSIS
  Local task runner (Windows). Mirrors the Makefile targets without needing make.
.EXAMPLE
  .\task.ps1 setup
  .\task.ps1 corpus
  .\task.ps1 test
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet("setup", "corpus", "ingest", "lint", "test", "serve", "eval-ci", "clean")]
  [string]$Task = "test"
)

$ErrorActionPreference = "Stop"
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

function Invoke-Task {
  param([string]$Name)
  switch ($Name) {
    "setup" {
      python -m venv .venv
      .\.venv\Scripts\python.exe -m pip install -U pip
      .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
    }
    "corpus" {
      & $py scripts/build_corpus.py
      & $py scripts/build_sqlite.py
    }
    "ingest"  { Invoke-Task "corpus" }
    "lint"   { & $py -m ruff check src tests scripts }
    "test"   { & $py -m pytest }
    "serve"  { & $py -m uvicorn src.api.main:app --reload --port 8000 }
    "eval-ci" { & $py scripts/eval_ci.py --limit 30 --min-recall 0.95 }
    "clean"  { Remove-Item -Recurse -Force .pytest_cache, .ruff_cache, htmlcov, .coverage -ErrorAction SilentlyContinue }
  }
}

Invoke-Task $Task
