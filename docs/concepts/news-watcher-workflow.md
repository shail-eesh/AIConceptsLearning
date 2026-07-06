# Concept: Event-driven watcher — workflow vs. agent, LLM-as-classifier

## What it is
An autonomous background agent that watches news for your holdings and alerts you to
material items — built as a **workflow** (a fixed pipeline where the LLM does exactly one
judgment step), not a **true agent** (an LLM-directed loop). Plus the event-driven backbone
(publish alerts to a topic) and **LLM-as-classifier at scale**.

## Where implemented
- `agents/watchers/news.py` — `NewsWatcher` (pull → dedupe → classify → publish).
- `agents/watchers/materiality.py` — the classifier (small model, structured output).
- `domain/news.py` — models + `NewsProvider`/`EventBus` ports; `adapters/eventbus.py`
  (in-memory + documented Kafka); `adapters/news_fake.py`.
- Tests: `tests/agents/test_news_watcher.py`.
- Grep markers: `# CONCEPT: workflow-vs-agent`, `LLM-as-classifier`, `event-driven architecture`.

## How it works here
The watcher runs on the ADR-008 runtime but as a **workflow**: pull headlines
(deterministic) → dedupe by a stable per-headline idempotency key → classify materiality
(the ONE LLM step) → publish material items to the `alerts` topic. It's bounded by a cost
budget and uses idempotency keys so a re-run or Kafka replay never double-alerts. The
classifier uses a small/cheap model (materiality is high-volume, low-stakes judgment — where
model tiering pays off) and returns structured output; a parse failure **fails safe** to
"routine / not material" so a bad classification never spams an alert.

**Why a workflow, not an agent:** the path never varies (Anthropic's "use the simplest
pattern that works"). An LLM-directed loop here would add cost, latency, and failure surface
for zero benefit. The project documents which agents are workflows (news-watcher,
corporate-actions) and which is a true agent (the Phase-4 multi-step research query) — and
why.

**Event-driven + replayable:** alerts go onto a topic (in-memory now; Kafka/Redpanda in
prod) so the UI and other consumers fan out independently, and the pipeline is replayable —
idempotency makes replays safe.

## Why this design
ADR-008 (simplest pattern; bounded; idempotent) + ADR-001/ARD (Kafka as the decoupled,
replayable event backbone) + ADR-003 (model tiering: small model for classification).
Autonomous alerts without a user prompt are the demo payoff; doing it as a disciplined
workflow (not a flashy agent) is the engineering-judgment signal.

## Pros / Cons
- **Pros:** cheap and reliable (fixed path, small model, fail-safe classifier); no
  double-alerts (idempotency); decoupled consumers via a topic; replayable; bounded cost.
- **Cons:** less "autonomous" than a true agent (by design); a fixed pipeline can't adapt to
  novel tasks (correct here); classification quality bounded by the small model + prompt.

## Alternatives
- **A true agent loop for news watching:** unnecessary path variability → more cost/risk for
  no gain. Rejected (workflow is the right pattern).
- **Cron + synchronous processing, no event bus:** simpler, but no fan-out, no replay, and a
  slow consumer blocks the pipeline. Kafka gives decoupling + replay (ADR-001).
- **Rules/keyword filter instead of an LLM classifier:** cheap and deterministic, but brittle
  on paraphrase and novel phrasing; the LLM generalizes, and the fail-safe keeps it bounded.

## Interview Q&A
- **Q:** Why is the news-watcher a workflow, not an agent? **A:** Its path never varies —
  pull, classify, alert. Anthropic's guidance is "simplest pattern that works"; an LLM-driven
  loop would add cost and failure surface for nothing. I reserve a true agent for the one
  flow whose path genuinely varies.
- **Q:** How do you avoid alerting the same story twice? **A:** A stable per-headline
  idempotency key + a dedupe guard; retries and Kafka replays are no-ops (ADR-008 §4).
- **Q:** Why a small model for classification? **A:** Materiality is high-volume, low-stakes
  judgment — model tiering (ADR-003) makes the cheap model the right tool; the large model is
  reserved for synthesis.
- **Q:** What if the classifier returns garbage? **A:** It fails safe to "routine / not
  material" — a bad classification never produces a spurious alert.
