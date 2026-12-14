"""Typed application configuration (12-factor).

CONCEPT: 12-factor config. Configuration comes from the environment (or a local
`.env` file), is parsed and validated ONCE into a typed `Settings` object, and is
read from there everywhere else. No `os.environ["..."]` scattered through the code.

WHY pydantic-settings: same validation engine as our domain models, so a missing or
malformed setting fails loudly at startup with a clear message — not at 2am when the
code path that needed it finally runs. In production these values come from AWS
Secrets Manager / task env, never a committed file (ADR-004).

This module lives at the package root (not in `domain/`) because it's infrastructure
concern — the pure domain must not depend on process configuration.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Single demo owner for Phase 1. Real per-user scoping arrives with auth in Week C;
# threading an `owner` through the repositories now (defaulted to this) means that
# change is additive, not a rewrite. WHY: cheap forward-compatibility, like choosing
# the pgvector image before we need vectors.
DEMO_OWNER = "demo-user"


class Settings(BaseSettings):
    """All runtime configuration, loaded from env / `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # tolerate unrelated env vars on the host
    )

    # Postgres (async driver). Matches docker-compose.yml (host ports 5433/6380 chosen to
    # avoid clashing with any other Postgres/Redis already running on the machine).
    database_url: str = Field(
        default="postgresql+asyncpg://pilot:pilot@localhost:5433/portfoliopilot",
    )
    redis_url: str = Field(default="redis://localhost:6380/0")

    # LLM (used from Week B). Model tiering: small for routing/classification,
    # large for synthesis (ADR-003). Defaults to Google Gemini via LiteLLM (free tier,
    # ₹0 to run while learning). The `gemini/` prefix routes LiteLLM to Google AI Studio.
    # Swapping to Anthropic later is just changing these strings + the api key.
    llm_small_model: str = Field(default="gemini/gemini-3.5-flash-lite")
    llm_large_model: str = Field(default="gemini/gemini-3.5-flash")
    # "Thinking" models (Gemini 3.x Flash) reason before answering, and those hidden tokens
    # count against max_tokens: a 400-token cap can be spent entirely on thinking and the
    # answer comes back cut off. Our tasks (route, summarise, answer from given passages)
    # don't need it, so it's off by default. Set "low"/"medium"/"high" to experiment, and
    # raise the max_tokens caps when you do.
    llm_reasoning_effort: str = Field(default="disable")
    # Advice guardrail, layers 2-3 (ADR-010). "gemini_decisions": a decision model that
    # scores fixed options (default, cheapest); "llm": the small chat model picks a label;
    # "none": keyword rules only. Block when P(advice) >= threshold (tuned on the golden set).
    advice_classifier: Literal["gemini_decisions", "llm", "none"] = Field(
        default="gemini_decisions"
    )
    advice_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    # LiteLLM reads the Gemini key for `gemini/*` models; we pass it explicitly so we
    # never mutate global process env. Get a free key at https://aistudio.google.com.
    google_api_key: str = Field(default="")
    # Used only when a model string is anthropic/...; Gemini models use google_api_key.
    # (MCP and prompt caching don't depend on it: see prompt-versioning-caching.md.)
    anthropic_api_key: str = Field(default="")

    app_env: str = Field(default="local")

    # Observability (ADR-005). If the OTLP endpoint is set, spans are exported to a
    # collector (e.g. Grafana Tempo/Jaeger); otherwise tracing is a no-op exporter so the
    # app runs identically with or without a collector. Langfuse keys enable LLM-native
    # telemetry (generations with cost/prompt version) — documented drop-in, off by default.
    otel_exporter_otlp_endpoint: str = Field(default="")
    otel_service_name: str = Field(default="portfoliopilot")
    langfuse_public_key: str = Field(default="")
    langfuse_secret_key: str = Field(default="")
    langfuse_host: str = Field(default="https://cloud.langfuse.com")

    # Offline demo mode: use the deterministic FakeQuoteProvider instead of yfinance, so
    # P&L and chat work with no network (yfinance is free but flaky/rate-limited). Set
    # USE_FAKE_QUOTES=true in .env for a reliable local/demo run.
    use_fake_quotes: bool = Field(default=False)
    # Use the deterministic FakeEmbedder instead of Gemini (offline RAG demo/tests). MUST be
    # the same for ingestion and query — the two embedders live in different vector spaces.
    use_fake_embeddings: bool = Field(default=False)

    # Auth (ADR-004). OIDC-shaped demo: short-lived HS256 JWTs with role scopes. In prod the
    # secret comes from AWS Secrets Manager and tokens from a real OIDC provider (Auth0/
    # Cognito). This default is deliberately obvious so it's never mistaken for a real secret.
    jwt_secret: str = Field(default="dev-insecure-change-me")
    jwt_expiry_minutes: int = Field(default=60)

    # Rate limiting (ADR-004 cost-DoS defense): max requests per principal per minute.
    rate_limit_per_minute: int = Field(default=60)

    # Tool execution mode for chat (ADR-009). "classic": one LLM round trip per tool step
    # (function calling). "code_mode": the model writes one program against a typed API
    # generated from the tool schemas, and a capability-safe sandbox runs it. Same tools,
    # same scopes, same hard rules. Default stays classic until the eval gate says otherwise.
    tool_execution_mode: Literal["classic", "code_mode"] = Field(default="classic")

    @property
    def llm_live(self) -> bool:
        """True when the configured provider has a key, i.e. real LLM calls can be made.

        False means *offline mode*: the app swaps each LLM step for a clearly labelled
        deterministic stand-in (keyword router, template answers, extractive RAG) so the
        rest of the pipeline still runs and can be inspected without any API key.
        """
        model = self.llm_large_model
        if model.startswith("gemini/"):
            return bool(self.google_api_key)
        if model.startswith(("anthropic/", "claude")):
            return bool(self.anthropic_api_key)
        return True  # other providers (e.g. a local model) need no key here


@lru_cache
def get_settings() -> Settings:
    """Return a cached, process-wide Settings instance.

    `lru_cache` makes this a lazy singleton: parsed once, reused everywhere. FastAPI
    dependency-injects this so tests can override it with a different Settings.
    """
    return Settings()
