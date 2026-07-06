"""Unit tests for the pure domain models.

These need no database, network, or LLM — a direct benefit of domain purity
(hexagonal architecture). They run in milliseconds and pin the validation rules
and invariants the rest of the system relies on.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from portfoliopilot.domain.models import Holding, Quote, Watchlist


class TestHolding:
    def test_valid_holding_and_cost_basis(self) -> None:
        h = Holding(
            ticker="RELIANCE",
            quantity=Decimal("10"),
            buy_price=Decimal("2500.50"),
            buy_date=date(2025, 1, 15),
        )
        # cost_basis is exact Decimal arithmetic — no float drift.
        assert h.cost_basis == Decimal("25005.00")

    def test_ticker_is_normalized_to_uppercase(self) -> None:
        h = Holding(
            ticker="  reliance  ",
            quantity=Decimal("1"),
            buy_price=Decimal("100"),
            buy_date=date(2025, 1, 1),
        )
        assert h.ticker == "RELIANCE"

    def test_indian_symbols_with_special_chars_allowed(self) -> None:
        for symbol in ("M&M", "BAJAJ-AUTO", "500325"):
            h = Holding(
                ticker=symbol,
                quantity=Decimal("1"),
                buy_price=Decimal("100"),
                buy_date=date(2025, 1, 1),
            )
            assert h.ticker == symbol

    @pytest.mark.parametrize("bad_qty", [Decimal("0"), Decimal("-5")])
    def test_quantity_must_be_positive(self, bad_qty: Decimal) -> None:
        with pytest.raises(ValidationError):
            Holding(
                ticker="TCS",
                quantity=bad_qty,
                buy_price=Decimal("100"),
                buy_date=date(2025, 1, 1),
            )

    def test_negative_price_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Holding(
                ticker="TCS",
                quantity=Decimal("1"),
                buy_price=Decimal("-1"),
                buy_date=date(2025, 1, 1),
            )

    def test_holding_is_immutable(self) -> None:
        h = Holding(
            ticker="TCS",
            quantity=Decimal("1"),
            buy_price=Decimal("100"),
            buy_date=date(2025, 1, 1),
        )
        with pytest.raises(ValidationError):
            h.quantity = Decimal("2")  # type: ignore[misc]

    def test_unknown_field_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            Holding(
                ticker="TCS",
                quantity=Decimal("1"),
                buy_price=Decimal("100"),
                buy_date=date(2025, 1, 1),
                sector="IT",  # type: ignore[call-arg]  # not a field -> must reject
            )


class TestQuote:
    def test_defaults(self) -> None:
        q = Quote(ticker="INFY", price=Decimal("1450"), as_of=datetime.now(UTC))
        assert q.currency == "INR"
        assert q.is_delayed is True

    def test_zero_price_allowed_for_halted_scrip(self) -> None:
        q = Quote(ticker="INFY", price=Decimal("0"), as_of=datetime.now(UTC))
        assert q.price == Decimal("0")


class TestWatchlist:
    def test_dedup_preserves_first_seen_order(self) -> None:
        wl = Watchlist.create("Core", ["TCS", "reliance", "TCS", " INFY ", "RELIANCE"])
        # Normalized + deduped, order of first appearance kept.
        assert wl.tickers == ("TCS", "RELIANCE", "INFY")

    def test_empty_watchlist_is_valid(self) -> None:
        wl = Watchlist.create("Empty", [])
        assert wl.tickers == ()

    def test_name_required(self) -> None:
        with pytest.raises(ValidationError):
            Watchlist(name="")
