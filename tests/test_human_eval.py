"""Rule-based faithfulness label used to prepare the human calibration sample."""

from src.rag.human_eval import rule_faithfulness


def test_supported_verbatim_answer_scores_five():
    score = rule_faithfulness(
        "Phí là 200.000 đồng.",
        ["d1:p1:c0"],
        {"d1:p1:c0": "Phí là 200.000 đồng. Ghi chú khác."},
        ["d1:p1:c0"],
    )

    assert score == 5


def test_verbatim_answer_with_unsupported_citation_scores_three():
    score = rule_faithfulness(
        "Phí là 200.000 đồng.",
        ["d1:p1:c0"],
        {"d1:p1:c0": "Phí là 200.000 đồng."},
        ["d2:p1:c0"],
    )

    assert score == 3


def test_answer_not_in_cited_context_scores_one():
    score = rule_faithfulness(
        "Phí là 500.000 đồng.",
        ["d1:p1:c0"],
        {"d1:p1:c0": "Phí là 200.000 đồng."},
        ["d1:p1:c0"],
    )

    assert score == 1


def test_missing_citation_scores_one():
    assert rule_faithfulness("Phí là 200.000 đồng.", [], {"d1:p1:c0": "Phí"}, []) == 1
