# Concept: SSE streaming chat UI & conversation memory

## What it is
The demoable end of F2: a thin server-rendered chat page that **streams the assistant's
reasoning** — each tool call appears live, then the final answer — using **Server-Sent
Events (SSE)**, plus **conversation memory** so follow-up questions have context.

## Where implemented
- Endpoint + SSE: `src/portfoliopilot/api/routers/chat.py` (`GET /`, `GET /chat/stream`).
- UI: `src/portfoliopilot/api/templates/chat.html` (vanilla `EventSource`, no build step).
- Memory port: `SessionStore` in `src/portfoliopilot/domain/ports.py`.
- Memory adapters: `InMemorySessionStore` (`adapters/inmemory.py`),
  `RedisSessionStore` (`adapters/session_redis.py`).
- Streaming source: `ChatEngine.run_events()` (`agents/chat/engine.py`).
- Tests: `tests/api/test_chat_endpoint.py`.
- Grep markers: `# CONCEPT: SSE streaming`, `# CONCEPT: conversation memory`.

## How it works here
`ChatEngine.run_events()` is an async generator that `yield`s a `ChatEvent` per tool call
and a final event. The `/chat/stream` endpoint wraps those in SSE frames
(`event: tool` / `event: final`) via a `StreamingResponse` with media type
`text/event-stream`. The browser's `EventSource` listens for each event type and renders a
🔧 chip per tool call, then the answer bubble — so the user watches the agent *think*
(the seed of the Phase-4 reasoning-trace panel). A `meta` frame carries the prompt version
+ model, mirroring trace stamping.

**Memory:** each browser gets a random `session` id (localStorage). Per turn, the endpoint
loads history from the `SessionStore`, builds `[system, *history, user]`, streams the
answer, then appends the user turn + assistant answer. Only text turns are persisted (tool
messages stay within a turn) to keep memory compact. `InMemorySessionStore` backs the demo
and tests; `RedisSessionStore` (list per session, TTL) is the multi-worker swap-in — same
port, one line of wiring.

**Offline demo:** `USE_FAKE_QUOTES=true` swaps yfinance for the deterministic fake so P&L
and chat work with no network — verified live (12 positions, total unrealized ₹66,045.70 /
+19.28%, worst-first ordering correct).

## Why this design
ADR-003 (streaming everywhere — perceived latency is the real metric; first token/step to
the user ASAP). SSE over WebSocket because the data is one-way (server→browser), SSE is
plain HTTP with auto-reconnect, and needs no extra protocol. The UI is deliberately thin
("frontend is not the point"): server-rendered HTML + a little `EventSource` JS, no
framework or build step. Memory behind a port keeps the engine/endpoint unaware of where
history lives (Redis vs memory), consistent with the hexagonal rule.

## Pros / Cons
- **Pros:** users see progress immediately (tool chips) instead of a spinner; SSE is simple
  and robust; no frontend toolchain; memory swappable (dev vs prod) behind a port; whole
  stack testable offline by reading the SSE body.
- **Cons:** SSE is one-way (no client→server mid-stream — fine here); an in-memory store is
  process-local (needs Redis for multi-worker); persisting only text turns means the model
  can't see prior *tool results* across turns (acceptable for chat; the agent re-calls tools
  when needed); no token-level streaming yet (we stream *events*, not sub-answer tokens).

## Alternatives
- **WebSockets:** bidirectional and powerful, but heavier protocol and reconnection logic
  for a one-way stream. *When:* you need client→server messages mid-stream (live collab).
- **Poll for the full answer (no streaming):** simplest, but the user stares at a spinner
  through multi-tool turns — poor perceived latency. Rejected (ADR-003).
- **HTMX SSE extension instead of vanilla EventSource:** fine, but adds a dependency and
  indirection for what is ~20 lines of `EventSource`. We kept it dependency-free.
- **DB-backed chat memory (Postgres):** durable and queryable, but heavier than needed for
  ephemeral demo chats; Redis with a TTL self-cleans. *When:* chats are a product feature to
  retain/analyze.

## Interview Q&A
- **Q:** Why SSE and not WebSockets for chat streaming? **A:** The stream is one-way
  (server→browser). SSE is plain HTTP, auto-reconnects, and needs no extra protocol —
  simpler and sufficient. WebSockets would be over-engineering unless I needed mid-stream
  client messages.
- **Q:** How do you stream *reasoning*, not just the answer? **A:** The engine is an async
  generator yielding a `ChatEvent` per tool call; the endpoint emits each as an SSE frame,
  so the UI shows tool chips live before the final answer — the basis of the reasoning-trace
  panel.
- **Q:** Where does conversation memory live and how is it swappable? **A:** Behind a
  `SessionStore` port. In-memory for dev/tests, Redis (list per session + TTL) for
  multi-worker prod — a one-line wiring change; the engine never knows the difference.
- **Q:** How do you demo without network or an API key? **A:** `USE_FAKE_QUOTES=true` uses
  deterministic quotes so P&L/chat work offline; tests inject a `FakeLLMProvider` so the
  whole SSE stack runs with no key. A real Gemini key is only needed for live model replies.
