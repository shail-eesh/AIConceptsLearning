# Concept: Quote provider port (third-party isolation & deterministic testing)

## What it is
Market prices come from a flaky, non-deterministic, network-only source. We hide that
behind a **port** (`QuoteProvider`) so the rest of the system depends on an abstraction,
not on Yahoo Finance. Two adapters implement it: a **real** one (yfinance, delayed
prices) and a **fake** one (fixed prices, no network) for tests and offline demos.

## Where implemented
- Port: `src/portfoliopilot/domain/ports.py` — `QuoteProvider` (`get_quote`, batch
  `get_quotes`).
- Real adapter: `src/portfoliopilot/adapters/quotes/yfinance_provider.py`.
- Fake adapter: `src/portfoliopilot/adapters/quotes/fake.py`.
- Tests: `tests/adapters/test_quote_providers.py`.
- Grep marker: `# CONCEPT: quote-provider-port`.

## How it works here
The domain declares an async port. `YFinanceQuoteProvider` maps a bare NSE ticker to
Yahoo's symbol (`RELIANCE` → `RELIANCE.NS`), calls the **blocking** yfinance library
inside `asyncio.to_thread` (so it never stalls the FastAPI event loop), and returns a
domain `Quote` with `is_delayed=True`. Any failure — unknown symbol, missing field,
network error — becomes `None` ("unavailable"), the honest signal for a best-effort
feed. Batch `get_quotes` fans out with `asyncio.gather`, so a 12-holding portfolio is
priced in roughly one call's time, not twelve.

`FakeQuoteProvider` returns prices from a fixed table with a frozen timestamp, so P&L
tests are repeatable to the paise and run offline. Both adapters satisfy the same port
(checked by mypy), so code under test behaves identically against either.

**Typing note:** yfinance has no type stubs, so mypy strict flags it. We add a *narrow*
override (`ignore_missing_imports` for `yfinance.*` only) rather than relaxing strictness
globally — the untyped surface stays confined to one module, and our wrapper is fully
typed.

## Why this design
ADR-006 (swap a vendor by writing one adapter) + the testing pyramid (ADR-006): most
tests should be fast and deterministic. External data is the classic source of flaky
tests; isolating it behind a port with a fake removes that flakiness while a single
network-guarded smoke test still catches "the API shape changed".

## Pros / Cons
- **Pros:** deterministic, offline-capable tests; vendor swap is one file; blocking I/O
  kept off the event loop; batch fetch is concurrent; failures degrade to "no quote"
  instead of crashing a request.
- **Cons:** a fake can drift from real API behavior (mitigated by the smoke test); the
  broad `except` in the real adapter can mask a genuine bug (accepted at the data edge;
  Phase 3 agents classify such errors more granularly per ADR-008); `.NS` suffix assumes
  NSE (BSE would need the mapping seam extended).

## Alternatives
- **Call yfinance directly in the service/route:** fewer files, but couples business
  logic to a vendor, blocks the event loop, and makes tests hit the network. Rejected.
- **A paid/real-time market-data API:** out of scope (PRD: delayed free data only, no
  advice); the port means we *could* swap one in without touching callers.
- **Record/replay (VCR-style cassettes) instead of a fake:** captures real responses for
  replay — good for fidelity, heavier to maintain and still tied to response shape. A
  fake is simpler for deterministic P&L math. *When:* you must assert against exact real
  payloads.

## Interview Q&A
- **Q:** How do you test code that depends on live market data? **A:** Behind a
  `QuoteProvider` port with a deterministic fake for unit tests; one network-guarded
  smoke test validates the real adapter. Fast, offline, non-flaky.
- **Q:** yfinance is synchronous — how do you use it in async FastAPI? **A:** Wrap each
  call in `asyncio.to_thread` so the blocking I/O runs in a worker thread and the event
  loop stays free; batch calls fan out with `asyncio.gather`.
- **Q:** Why return `None` on error instead of raising? **A:** A delayed best-effort feed
  legitimately has gaps; "no quote" is a normal outcome the caller handles, not an
  exception. (Agent tool-calls in Phase 3 add richer error classification per ADR-008.)
- **Q:** You use `mypy --strict` but yfinance is untyped — how? **A:** A narrow override
  ignores missing imports for `yfinance.*` only; the adapter around it is fully typed, so
  exactly one module is untyped rather than the whole project.
