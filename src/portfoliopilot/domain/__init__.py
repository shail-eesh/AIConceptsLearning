"""Domain layer — the pure core.

CONCEPT: domain purity / hexagonal architecture.

Rules for everything under this package:
  * No imports from portfoliopilot.adapters, .api, or .agents (enforced by CI).
  * No third-party I/O SDKs (no sqlalchemy, httpx, redis, litellm here).
  * Only the standard library + pydantic (for typed models/validation).

WHY: business rules that never change when we swap Postgres for another DB, or
Claude for another model. Keeping this layer dependency-free is what makes those
swaps a one-adapter change instead of a rewrite (ADR-006).
"""
