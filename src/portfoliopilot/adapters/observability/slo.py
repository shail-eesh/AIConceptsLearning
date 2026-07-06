"""Latency SLO tracking (ADR-003/005).

CONCEPT: latency engineering & SLOs (see docs/concepts/guardrails-semantic-cache.md)

ADR-003 sets a latency budget (P50 < 2.5s, P95 < 6s end-to-end; Tier-1 P99 < 1.5s). "Every
number is measured, not claimed" — so we record per-route latency samples and compute
percentiles, and flag SLO breaches for the public dashboard. This in-memory tracker makes the
percentile math testable; in production the samples are OTel spans / Prometheus histograms.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class SLOTarget:
    route: str
    p50_ms: float
    p95_ms: float


def percentile(samples: list[float], p: float) -> float:
    """Nearest-rank percentile (p in [0,100]). Empty -> 0.0."""
    if not samples:
        return 0.0
    ordered = sorted(samples)
    # nearest-rank: ceil(p/100 * N) clamped to [1, N]
    rank = max(1, min(len(ordered), math.ceil(p / 100 * len(ordered))))
    return ordered[rank - 1]


class LatencyTracker:
    """Records per-route latencies and reports percentiles + SLO breaches."""

    def __init__(self) -> None:
        self._samples: dict[str, list[float]] = defaultdict(list)

    def record(self, route: str, latency_ms: float) -> None:
        self._samples[route].append(latency_ms)

    def report(self, route: str) -> dict[str, float]:
        samples = self._samples.get(route, [])
        return {
            "count": float(len(samples)),
            "p50_ms": percentile(samples, 50),
            "p95_ms": percentile(samples, 95),
        }

    def breaches(self, targets: list[SLOTarget]) -> list[str]:
        """Return human-readable breach messages for targets that are violated."""
        out: list[str] = []
        for target in targets:
            report = self.report(target.route)
            if report["count"] == 0:
                continue
            if report["p50_ms"] > target.p50_ms:
                out.append(f"{target.route}: P50 {report['p50_ms']:.0f}ms > {target.p50_ms:.0f}ms")
            if report["p95_ms"] > target.p95_ms:
                out.append(f"{target.route}: P95 {report['p95_ms']:.0f}ms > {target.p95_ms:.0f}ms")
        return out
