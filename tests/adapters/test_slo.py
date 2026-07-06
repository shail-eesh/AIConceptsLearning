"""Tests for the latency SLO tracker."""

from __future__ import annotations

from portfoliopilot.adapters.observability.slo import (
    LatencyTracker,
    SLOTarget,
    percentile,
)


def test_percentile_nearest_rank() -> None:
    samples = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert percentile(samples, 50) == 30.0
    assert percentile(samples, 95) == 50.0
    assert percentile([], 50) == 0.0


def test_report_and_breaches() -> None:
    tracker = LatencyTracker()
    for ms in (100, 200, 300, 400, 5000):  # one slow outlier
        tracker.record("portfolio", float(ms))
    report = tracker.report("portfolio")
    assert report["count"] == 5.0

    # P95 target of 1500ms is breached by the 5000ms outlier; P50 (300ms) is fine.
    breaches = tracker.breaches([SLOTarget("portfolio", p50_ms=1500, p95_ms=1500)])
    assert any("P95" in b for b in breaches)
    assert not any("P50" in b for b in breaches)


def test_no_breach_when_under_target() -> None:
    tracker = LatencyTracker()
    for ms in (50, 60, 70):
        tracker.record("kb_fact", float(ms))
    assert tracker.breaches([SLOTarget("kb_fact", p50_ms=1000, p95_ms=1500)]) == []
