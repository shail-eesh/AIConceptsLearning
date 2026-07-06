# ADR-004: Security architecture

**Status:** Accepted · 2026-07-06 · Threat model: STRIDE-lite + OWASP Top 10 for LLM Applications (mapped item-by-item in repo)

## Decision
- **Identity:** OIDC login, short-lived JWTs, role scopes (`viewer`/`admin`); demo mode = sandboxed auto-provisioned user.
- **Prompt injection via documents:** ingested text = data, never instructions — delimited context blocks, never concatenated into system prompt; injection heuristics flag suspicious chunks at ingestion; citation checks in evals catch derailment.
- **Tool least privilege:** tools declare scopes; per-route allowlists enforced by the runtime; all tool calls audited.
- **Excessive agency:** background agents read-and-notify only; no LLM decision mutates state without a deterministic validation layer; high-impact actions (mock order tool) require human-in-the-loop approval.
- **Output handling:** sanitize before render (XSS); advice-refusal guardrail; PII-scrubbed logs.
- **Platform:** secrets in Secrets Manager; TLS; private subnets for DB/Redis/Kafka; per-user rate limits + global token-spend circuit breaker (cost-DoS).
- **Supply chain:** pip-audit/Dependabot, pinned versions, signed containers.

## Consequences
(+) Interview-differentiating; safe public demo. (−) Auth/infra effort on a demo app — accepted, it's a showcased dimension.
