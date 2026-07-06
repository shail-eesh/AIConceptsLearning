"""Unit tests for the recall@k metric."""

from __future__ import annotations

from evals.retrieval import hit_keys, recall_at_k


def test_perfect_recall() -> None:
    assert recall_at_k(["a", "b", "c"], ["a", "b"], k=3) == 1.0


def test_partial_recall() -> None:
    # Only one of two relevant items is in the top-2.
    assert recall_at_k(["a", "x", "b"], ["a", "b"], k=2) == 0.5


def test_zero_recall() -> None:
    assert recall_at_k(["x", "y"], ["a"], k=2) == 0.0


def test_empty_relevant_is_trivially_satisfied() -> None:
    assert recall_at_k(["x"], [], k=1) == 1.0


def test_hit_keys_maps_substrings() -> None:
    retrieved = ["The board approved a dividend of 8 rupees.", "Plant opened in Gujarat."]
    keys = hit_keys(retrieved, ["dividend", "AGM"])
    assert keys == ["dividend"]
