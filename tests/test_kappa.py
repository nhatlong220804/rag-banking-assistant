"""Cohen's kappa: perfect agreement, chance correction, and bad input."""

import pytest

from src.rag.metrics import cohen_kappa


def test_identical_labels_give_kappa_one():
    assert cohen_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == 1.0


def test_kappa_corrects_for_chance_agreement():
    assert cohen_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 4]) == pytest.approx(0.75)


def test_mismatched_lengths_are_rejected():
    with pytest.raises(ValueError, match="same non-empty length"):
        cohen_kappa([1], [1, 2])


def test_empty_labels_are_rejected():
    with pytest.raises(ValueError, match="same non-empty length"):
        cohen_kappa([], [])
