"""Compute Cohen's kappa for judge-vs-human labels.

Usage:
    python scripts/kappa.py --path docs/human_eval.csv

CSV columns: human_score, judge_score (both on the 1-5 rubric in docs/eval_rubric.md).
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.metrics import cohen_kappa  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", default=str(ROOT / "docs" / "human_eval.csv"))
    parser.add_argument("--threshold", type=float, default=0.60)
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists():
        raise SystemExit(f"labels file not found: {path}")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    human = [int(row["human_score"]) for row in rows if row.get("human_score", "").strip()]
    judge = [int(row["judge_score"]) for row in rows if row.get("judge_score", "").strip()]
    if len(human) != len(judge) or len(human) < 2:
        raise SystemExit("need at least 2 paired human_score/judge_score rows")

    kappa = cohen_kappa(human, judge)
    verdict = "trustworthy" if kappa >= args.threshold else "below threshold"
    print(f"n={len(human)} kappa={kappa:.3f} threshold={args.threshold:.2f} {verdict}")
    return 0 if kappa >= args.threshold else 1


if __name__ == "__main__":
    raise SystemExit(main())
