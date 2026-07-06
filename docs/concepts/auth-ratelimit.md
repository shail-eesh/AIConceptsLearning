# Concept: OIDC-shaped JWT auth, scopes & rate limiting

## What it is
The security perimeter of the API:
- **JWT auth** — callers present a signed token carrying their identity + role scopes; the
  server verifies the signature and expiry. Shaped like OIDC so a real provider (Auth0/
  Cognito) drops in later with the same verification flow.
- **Scopes** — API-level roles (`viewer`, `admin`) gate endpoints (the analogue of the chat
  tool scopes — defense in depth).
- **Rate limiting** — a per-user request budget per minute, the first line of cost-DoS
  defense (a runaway or malicious client can't hammer the LLM).

## Where implemented
- JWT primitives: `src/portfoliopilot/adapters/auth.py` (`create_access_token`,
  `decode_access_token`).
- Wiring: `src/portfoliopilot/api/security.py` (`Principal`, `get_principal`,
  `require_scope`, `POST /auth/demo-login`).
- Owner resolution: `api/dependencies.py` `get_current_owner` (now = principal subject).
- Rate limiter: `RateLimiter` port (`domain/ports.py`) + `adapters/ratelimit.py`
  (in-memory + Redis); `enforce_rate_limit` dependency on `GET /chat/stream`.
- Tests: `tests/api/test_auth_ratelimit.py`.
- Grep markers: `# CONCEPT: OIDC / JWT auth`, `# CONCEPT: rate limiting`.

## How it works here
`POST /auth/demo-login` mints a short-lived HS256 JWT (`sub`, `scopes`, `exp`) and sets it
as an httponly cookie. `get_principal` reads the token from the cookie or `Authorization:
Bearer`, verifies it, and returns a `Principal`. With **no** token it auto-provisions the
demo sandbox user (so the demo is frictionless); with an **invalid** token it returns 401
(a tampered token must not be silently downgraded to anonymous). `get_current_owner` now
returns `principal.subject`, so all per-user scoping flows from auth — the swap promised
back in Step 5, with routers untouched.

`enforce_rate_limit` uses a fixed-window counter (`RateLimiter.allow(key, limit, window)`):
bucket time into 60s slots, count hits per (user, bucket), reject with 429 past the limit.
In-memory for dev/tests; the Redis adapter (atomic `INCR`+`EXPIRE`) shares the count across
workers. Secrets never live in code: the JWT secret comes from `Settings` (env / AWS Secrets
Manager in prod), and the default is deliberately obvious (`dev-insecure-change-me`).

## Why this design
ADR-004: real login even for a demo (security is a showcased dimension); least privilege via
scopes; and a per-user rate limit because **cost DoS is a real LLM threat** — unbounded
requests translate directly into unbounded token spend. Auto-provisioning the demo user
keeps the recruiter-path frictionless while still exercising the real token machinery.

## Pros / Cons
- **Pros:** stateless auth (no session lookup); same verify-shape as production OIDC;
  scopes enforce least privilege at the API edge; rate limit caps cost/abuse; secret stays
  out of code; demo stays one-click.
- **Cons:** JWTs can't be revoked before expiry (mitigate with short TTLs + a denylist if
  needed); fixed-window rate limiting allows a brief burst across a boundary (sliding
  window/token bucket is stricter but heavier); auto-provisioning demo users is a
  convenience that a real system would not do.

## Alternatives
- **Server-side sessions (cookie → session store):** easy revocation, but stateful (a store
  lookup per request) and less portable across services. JWTs are stateless and standard for
  APIs. *When:* you need instant revocation and control the whole surface.
- **Full OIDC provider now (Auth0/Cognito):** production-correct, but overkill for Phase 1
  and adds an external dependency to run the demo. Our shape makes it a later drop-in.
- **Sliding-window / token-bucket rate limiting:** smoother and stricter; we chose fixed
  window for simplicity and documented the trade-off. *When:* precise burst control matters.
- **API-gateway/WAF rate limiting (infra layer):** great in prod (offloads the app); we do
  it in-app so it's visible, testable, and per-principal. Often you'd do both.

## Interview Q&A
- **Q:** Why JWTs over server sessions? **A:** Stateless and standard for APIs — the token
  carries identity + scopes and is verified by signature, no per-request store lookup, and
  it's the same verification shape as a real OIDC provider. Trade-off is revocation, handled
  with short TTLs.
- **Q:** How does a demo have "real" auth without a login wall? **A:** No token →
  auto-provision a sandbox principal (frictionless); a present token is fully verified, and
  an invalid one is rejected with 401. The machinery is real even though the demo is open.
- **Q:** Why rate-limit an LLM app specifically? **A:** Every request can cost tokens, so
  unbounded requests are unbounded spend — cost DoS. A per-user per-minute cap (ADR-004) is
  the first defense; a global token-spend circuit breaker comes in Phase 4.
- **Q:** Where do the two kinds of scopes differ? **A:** API scopes (`viewer`/`admin`) gate
  HTTP endpoints via `require_scope`; tool scopes gate what the chat agent can invoke. Two
  layers, same least-privilege principle — defense in depth.
