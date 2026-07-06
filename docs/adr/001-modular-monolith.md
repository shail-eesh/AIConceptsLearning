# ADR-001: Modular monolith first, selective services

**Status:** Accepted · 2026-07-06

## Context
Solo builder, enterprise-grade showcase. Microservices everywhere = ops theater for one person; a big-ball-of-mud monolith = no architecture story.

## Decision
Single deployable FastAPI "core" with strict internal module boundaries (portfolio, retrieval, orchestration; enforced by import-linter in CI). Separate services only for genuinely async/polyglot workloads: Kafka agents, ingestion pipeline, .NET/Semantic Kernel corporate-actions service.

## Consequences
- (+) Low ops burden, fast iteration, single trace context.
- (−) Boundaries held by discipline; one bad module can degrade the process.
- Extraction triggers documented (independent scaling need, team boundary, deploy cadence divergence).

## Alternatives rejected
Full microservices (ops cost, no benefit at this scale); plain monolith (no extraction option, weaker interview story).
