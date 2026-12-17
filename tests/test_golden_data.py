"""Data checks for the v2 golden set."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_rows():
    path = ROOT / "eval" / "golden.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_golden_set_has_150_questions_with_30_unanswerable():
    rows = load_rows()

    assert len(rows) == 150
    assert sum(1 for row in rows if not row["gold"]) == 30


def test_answerable_questions_are_balanced_across_families_and_subsets():
    rows = [row for row in load_rows() if row["gold"]]

    assert len(rows) == 120
    assert Counter(row["subset"] for row in rows) == {"named-doc": 60, "unnamed": 60}
    families = Counter(row["family"] for row in rows)
    assert set(families) == {"fee", "limit", "income", "process", "return", "dispute"}
    assert all(count == 20 for count in families.values())
    for family in families:
        subsets = Counter(row["subset"] for row in rows if row["family"] == family)
        assert subsets == {"named-doc": 10, "unnamed": 10}


def test_answerable_rows_carry_their_evidence_fields():
    for row in load_rows():
        if not row["gold"]:
            continue
        assert row["doc_id"] and row["product"] and row["answer_hint"]
        assert row["type"] in {"amount", "days"}
        assert row["split"] in {"dev", "held-out"}


def test_questions_do_not_repeat():
    questions = [row["question"] for row in load_rows()]

    assert len(questions) == len(set(questions))
