"""Tests for the deterministic P&L service.

Two styles, deliberately:
  * **Example-based** tests pin specific, human-checkable numbers (the kind you'd show
    in a demo).
  * **Property-based** tests (hypothesis) assert *invariants* that must hold for ANY
    valid inputs — it generates hundreds of holding/quote combinations and tries to
    break them. This is how you gain confidence that "the numbers are always right"
    without enumerating every case by hand — exactly the guarantee a finance system
    needs (hard rule #1).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from portfoliopilot.domain.models import Holding, Quote
from portfoliopilot.domain.pnl import (
    compute_portfolio_pnl,
    compute_position_pnl,
    sort_by_performance,
)


def _holding(ticker: str, qty: str, buy: str) -> Holding:
    return Holding(
        ticker=ticker,
        quantity=Decimal(qty),
        buy_price=Decimal(buy),
        buy_date=date(2024, 1, 1),
    )


def _quote(ticker: str, price: str) -> Quote:
    return Quote(ticker=ticker, price=Decimal(price), as_of=datetime.now(UTC))


# --------------------------------------------------------------------------- examples


class TestExamples:
    def test_profit_position(self) -> None:
        pnl = compute_position_pnl(_holding("TCS", "10", "3000"), _quote("TCS", "3500"))
        assert pnl.cost_basis == Decimal("30000")
        assert pnl.market_value == Decimal("35000")
        assert pnl.unrealized_pnl == Decimal("5000")
        assert pnl.unrealized_pnl_pct == Decimal("16.67")  # 5000/30000 -> 16.666.. -> 16.67

    def test_loss_position(self) -> None:
        pnl = compute_position_pnl(_holding("INFY", "5", "2000"), _quote("INFY", "1800"))
        # 5 shares x (1800 - 2000) = -1000; -1000 / 10000 = -10%.
        assert pnl.unrealized_pnl == Decimal("-1000")
        assert pnl.unrealized_pnl_pct == Decimal("-10.00")

    def test_flat_position(self) -> None:
        pnl = compute_position_pnl(_holding("ITC", "100", "450"), _quote("ITC", "450"))
        assert pnl.unrealized_pnl == Decimal("0")
        assert pnl.unrealized_pnl_pct == Decimal("0.00")

    def test_portfolio_aggregates_and_skips_unpriced(self) -> None:
        holdings = [
            _holding("TCS", "10", "3000"),
            _holding("INFY", "5", "2000"),
            _holding("NOQUOTE", "1", "100"),  # no quote -> skipped
        ]
        quotes = {"TCS": _quote("TCS", "3500"), "INFY": _quote("INFY", "1800")}
        pf = compute_portfolio_pnl(holdings, quotes)
        assert len(pf.positions) == 2
        assert pf.total_cost_basis == Decimal("40000")
        assert pf.total_market_value == Decimal("44000")
        assert pf.total_unrealized_pnl == Decimal("4000")

    def test_sort_worst_first(self) -> None:
        holdings = [_holding("TCS", "10", "3000"), _holding("INFY", "5", "2000")]
        quotes = {"TCS": _quote("TCS", "3500"), "INFY": _quote("INFY", "1800")}
        pf = compute_portfolio_pnl(holdings, quotes)
        worst = sort_by_performance(pf, worst_first=True)
        assert [p.ticker for p in worst] == ["INFY", "TCS"]  # -10% before +16.67%


# ------------------------------------------------------------------- property-based

# Bounded, exact-decimal strategies: positive prices/quantities, no NaN/Inf, sane ranges.
_qty = st.decimals(min_value=Decimal("0.0001"), max_value=Decimal("100000"), places=4)
_price = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1000000"), places=2)


class TestInvariants:
    @given(qty=_qty, buy=_price, now=_price)
    def test_unrealized_equals_market_minus_cost(
        self, qty: Decimal, buy: Decimal, now: Decimal
    ) -> None:
        h = Holding(ticker="X", quantity=qty, buy_price=buy, buy_date=date(2024, 1, 1))
        q = Quote(ticker="X", price=now, as_of=datetime.now(UTC))
        pnl = compute_position_pnl(h, q)
        # The core identity — exact, no rounding slack.
        assert pnl.unrealized_pnl == pnl.market_value - pnl.cost_basis
        assert pnl.market_value == qty * now
        assert pnl.cost_basis == qty * buy

    @given(qty=_qty, buy=_price, now=_price)
    def test_pnl_sign_tracks_price_direction(
        self, qty: Decimal, buy: Decimal, now: Decimal
    ) -> None:
        h = Holding(ticker="X", quantity=qty, buy_price=buy, buy_date=date(2024, 1, 1))
        q = Quote(ticker="X", price=now, as_of=datetime.now(UTC))
        pnl = compute_position_pnl(h, q)
        if now > buy:
            assert pnl.unrealized_pnl > 0
        elif now < buy:
            assert pnl.unrealized_pnl < 0
        else:
            assert pnl.unrealized_pnl == 0

    @given(
        data=st.lists(
            st.tuples(_qty, _price, _price),
            min_size=1,
            max_size=8,
        )
    )
    def test_portfolio_total_is_sum_of_positions(
        self, data: list[tuple[Decimal, Decimal, Decimal]]
    ) -> None:
        holdings = []
        quotes = {}
        for i, (qty, buy, now) in enumerate(data):
            ticker = f"T{i}"
            holdings.append(
                Holding(ticker=ticker, quantity=qty, buy_price=buy, buy_date=date(2024, 1, 1))
            )
            quotes[ticker] = Quote(ticker=ticker, price=now, as_of=datetime.now(UTC))
        pf = compute_portfolio_pnl(holdings, quotes)
        # Aggregate identity holds exactly for any number of positions.
        assert pf.total_unrealized_pnl == pf.total_market_value - pf.total_cost_basis
        assert pf.total_unrealized_pnl == sum((p.unrealized_pnl for p in pf.positions), Decimal(0))
