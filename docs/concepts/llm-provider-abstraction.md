# Concept: LLM provider abstraction (vendor neutrality, model tiering, cost as NFR)

## What it is
The single most important port in the repo: an `LLMProvider` interface that lets the whole
application talk to *any* language model without knowing which one. A LiteLLM adapter
implements it (Gemini by default; Anthropic/OpenAI by config), a logging decorator wraps
it to record cost, and a scripted fake replaces it in tests. Three ideas ride along:

- **Vendor neutrality** — swap the model with an env change, not a code change.
- **Model tiering** — cheap model for routing/classification, larger model for synthesis.
- **Cost as a first-class NFR** — every call's tokens + USD cost are logged from day one.

## Where implemented
- Port + domain types: `src/portfoliopilot/domain/llm.py`
  (`LLMProvider`, `Message`, `ToolSpec`, `ToolCall`, `LLMResponse`, `Usage`).
- Real adapter: `src/portfoliopilot/adapters/llm/litellm_provider.py`.
- Cost logging decorator: `src/portfoliopilot/adapters/llm/logging.py`.
- Fake: `src/portfoliopilot/adapters/llm/fake.py`.
- Config: `config.py` (`llm_small_model`, `llm_large_model`, `google_api_key`).
- Grep marker: `# CONCEPT: llm-provider-abstraction`.

## How it works here
The domain defines vendor-neutral message/tool/response shapes (mirroring the OpenAI chat
format, which LiteLLM normalizes every provider to — so it's a lingua franca, not lock-in).
`LiteLLMProvider` is the entire vendor seam: two mapping functions translate domain
objects ↔ OpenAI-format dicts, `litellm.acompletion` makes the call, and cost is read from
LiteLLM's pricing tables. `complete()` **requires** an explicit `model` argument, so model
tiering is a conscious choice at every call site, never a hidden default.

`LoggingLLMProvider` demonstrates the **decorator pattern over a port**: it *is* an
`LLMProvider`, wraps another one, and logs `model/tokens/cost/latency` per call before
returning the response untouched. Callers can't tell it's there — so we can add
observability (and, in Week C, an OTel span + Langfuse generation) without touching a
single call site.

`FakeLLMProvider` replays scripted responses (plain text or tool calls) and records every
call, so the chat loop, tool routing, and repair logic (Step 8) are tested offline with no
key and full determinism.

## Why this design
ADR-006 (swap providers by changing one adapter) + ADR-003 (model tiering = ~10× cost/
latency saving on the ~70% of calls that are simple) + the CLAUDE.md hard rule "LLM access
only through the provider abstraction." Choosing Gemini's free tier by default keeps
learning at ₹0; because it's behind the port, moving to Anthropic (for the prompt-caching /
MCP lessons) is later a two-line change.

## Pros / Cons
- **Pros:** provider swap is trivial; tests need no key/network; cost visible from the
  first call; tiering explicit; decorators add cross-cutting concerns without churn.
- **Cons:** an extra abstraction layer (LiteLLM itself + our port) — a small indirection
  cost and occasional lag behind a brand-new provider feature; the OpenAI-shaped message
  model can't express every provider's bespoke feature 1:1 (acceptable — those are rare
  and can be added to the port when needed).

## Alternatives
- **Call a provider SDK (anthropic / google-genai) directly:** simplest, but hard-codes a
  vendor into the app and forbids per-route model choice. Rejected (violates the hard rule).
- **LiteLLM directly, no port of our own:** removes one layer, but then LiteLLM *is* our
  interface — replacing it later touches every call site. The thin port is cheap insurance.
- **LangChain/LlamaIndex model wrappers:** heavier frameworks that bring their own
  abstractions and opinions; overkill when all we need is "messages+tools → response".
- **Env-var API keys (LiteLLM default):** convenient, but global mutable state; we pass the
  key explicitly from typed Settings so multiple providers can coexist cleanly.

## Interview Q&A
- **Q:** How do you stay vendor-neutral across LLMs? **A:** The app depends on our
  `LLMProvider` port; one LiteLLM adapter translates to whatever provider a config string
  names. Swapping Gemini→Anthropic is an env change; import-linter keeps SDKs out of the
  domain.
- **Q:** What's model tiering and where does it live? **A:** Cheap model for routing/
  classification, large for synthesis (ADR-003). `complete()` requires an explicit `model`,
  so the tier is chosen consciously per call — small model for the ~70% simple calls.
- **Q:** How do you track LLM cost? **A:** A `LoggingLLMProvider` decorator logs tokens +
  USD cost + latency for every call; it's the seam that becomes an OTel span + Langfuse
  generation in Week C. You can't manage what you don't measure.
- **Q:** How do you test LLM-dependent code without flakiness or spend? **A:** A
  `FakeLLMProvider` replays scripted responses (including tool calls) and records inputs,
  so the whole chat loop is deterministic and offline; one integration test hits the real
  model and self-skips without a key.
- **Q:** Why Gemini by default here? **A:** Free tier → ₹0 learning cost, and everything
  except Anthropic's specific prompt-caching/MCP is provider-agnostic. The port makes the
  Anthropic drop-in a two-line change when those lessons come up.
