"""Tests for ticker disambiguation."""

from __future__ import annotations

from portfoliopilot.domain.disambiguation import disambiguate, needs_disambiguation


def test_ambiguous_name_returns_candidates() -> None:
    candidates = disambiguate("Tata")
    assert "TATAMOTORS" in candidates and "TATASTEEL" in candidates
    assert needs_disambiguation("Tata") is True


def test_specific_name_is_unambiguous() -> None:
    assert disambiguate("Tata Motors") == ["TATAMOTORS"]
    assert needs_disambiguation("Tata Motors") is False


def test_known_ticker_passthrough() -> None:
    assert disambiguate("reliance") == ["RELIANCE"]


def test_unknown_name_best_effort() -> None:
    assert disambiguate("someco") == ["SOMECO"]
    assert needs_disambiguation("someco") is False
