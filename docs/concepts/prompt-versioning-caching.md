# Concept: Versioned prompts & prompt caching

## What it is
Two related practices:

- **Prompts as versioned artifacts** — every prompt lives in a file under `/prompts`,
  version-controlled, reviewed in PRs, and referenced by an explicit version at runtime
  (never inlined in code, never edited in production).
- **Prompt caching** — the static prefix of a request (system prompt + tool schemas) is
  reused across calls so you don't pay to re-process it every time — a large cost/latency
  saving on chat, and essential for the contextual-retrieval phase (ADR-007).

## Where implemented
- Prompt files: `prompts/chat_system/v1.md`.
- Loader: `src/portfoliopilot/agents/prompts.py` (`PromptLibrary`, `LoadedPrompt.ref`).
- Tests: `tests/agents/test_prompts.py`.
- Grep marker: `# CONCEPT: prompts as versioned artifacts`.

## How it works here
`PromptLibrary.load("chat_system")` reads `/prompts/chat_system/vN.md`, picking the latest
`vN` (or a pinned version), and returns a `LoadedPrompt` whose `.ref` is a stable string
like `chat_system@v1`. That ref is what gets stamped into logs/traces (and, in Week C, into
the Langfuse generation), so every LLM call is attributable to an exact prompt version — a
prompt change is a reviewable diff, and a quality regression can be traced to the version
that caused it. The chat endpoint (Step 10) builds the message list as
`[system(prompt.text), *history, user]`.

**Caching — provider-dependent, and that's a teaching point:**
- **Gemini (our default)** does *implicit caching* automatically on 2.5 models: when
  consecutive requests share a long common prefix (our fixed system prompt + tool schemas),
  Google reuses the cached prefix and discounts it — no code change needed. So we get the
  benefit for free simply by keeping the system prompt and tool order stable across calls.
- **Anthropic** does *explicit caching*: you mark a message with `cache_control` breakpoints
  and pay ~10% to write the cache, ~10% to read it (up to ~90% input-cost cut). This is the
  mechanism ADR-003/ADR-007 reference. The extension point is the LiteLLM adapter — adding a
  `cache_control` field to the system message when the provider is Anthropic — a two-line
  change enabled by the provider abstraction.

Either way, the *design* that makes caching effective is the same: a **stable prefix**.
Versioned prompts help here too — the system text only changes on a deliberate version bump.

## Why this design
ADR-006 (prompts are versioned artifacts; no prompt editing in production; prompt changes go
through PR + eval like code) and ADR-003/ADR-007 (caching for cost/latency). Stamping the
version into traces is what makes eval-gated prompt changes possible: you can compare
accuracy across `v1` vs `v2` on the golden set.

## Pros / Cons
- **Pros:** prompts reviewed and diffable; runtime pins an exact version (reproducible,
  A/B-able); traces attribute behavior to a version; stable prefix unlocks caching cost cuts.
- **Cons:** a loader + file layout is slightly more ceremony than an inline string; caching
  semantics differ per provider (implicit vs explicit), so "prompt caching" isn't one switch;
  aggressive caching can serve a stale prefix if you forget to bump the version.

## Alternatives
- **Inline prompt strings in code:** simplest, but changes hide in code diffs, can't be
  A/B-tested by version, and invite editing behavior without review. Rejected (ADR-006).
- **Prompts in a database / prompt-management SaaS (e.g. Langfuse prompts, PromptLayer):**
  great for non-engineer editing and runtime updates; heavier and adds a dependency. Files +
  git are enough here and keep prompts in the same review flow as code. *When:* non-devs own
  prompts or you need hot updates without a deploy.
- **No caching:** fine at toy volume, but wasteful — you re-pay for the system prompt on
  every call. Rejected once cost matters (it's the whole point of ADR-007's economics).

## Interview Q&A
- **Q:** Why keep prompts in files with versions instead of in code? **A:** So prompt
  changes are reviewed diffs, an exact version can be pinned and A/B-tested, and every trace
  attributes behavior to a version — the LLM-era equivalent of not hardcoding config.
- **Q:** How does prompt caching work, and does it differ by provider? **A:** Yes. Gemini
  caches shared prefixes implicitly (automatic on 2.5); Anthropic uses explicit
  `cache_control` breakpoints (~90% input-cost cut). Both reward a *stable prefix*, which is
  why the system prompt + tool schemas are fixed and versioned.
- **Q:** What makes caching effective? **A:** A long, stable common prefix. We put the
  system prompt and tool schemas first and only change them on a deliberate version bump, so
  the cacheable prefix stays constant across a conversation.
- **Q:** You default to Gemini — do you lose caching? **A:** No — Gemini caches implicitly.
  Anthropic's explicit mechanism (and its exact ~90% numbers) is a documented two-line
  adapter change when those lessons come up, thanks to the provider abstraction.
