"""Adapters layer — implementations of domain ports.

CONCEPT: ports & adapters (dependency inversion).

The domain declares *ports* (Protocols / abstract interfaces describing what it
needs — e.g. "something that can fetch a quote"). This package provides the
concrete *adapters* (yfinance, Postgres, LiteLLM, Redis) that satisfy them.

WHY: this is the ONLY layer allowed to import vendor SDKs. Isolating third-party
detail here means a provider change touches one file, and the domain never knows
which vendor it's talking to (ADR-001 §modular-monolith, ADR-006 §maintainability).
"""
