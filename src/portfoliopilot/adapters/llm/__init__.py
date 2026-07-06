"""LLM adapters — implementations of the `LLMProvider` port.

`litellm_provider.py` — the real adapter (vendor-neutral via LiteLLM; Gemini by default).
`logging.py`          — a decorator that logs cost/tokens/latency for every call (ADR-005).
`fake.py`             — a scripted fake for deterministic, offline, no-key tests.
"""
