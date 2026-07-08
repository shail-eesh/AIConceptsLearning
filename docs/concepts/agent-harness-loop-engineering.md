# Concept: Agent harness & loop engineering

## What it is
Two distinct disciplines that together make an agent production-grade:

- **Loop engineering** — the design of the decision cycle itself: how the model plans, acts,
  observes; how the loop is bounded; how errors re-enter the loop as observations; how the
  context window is managed. *The loop decides what happens next.*
- **Agent harness** — the scaffolding **around** the loop that makes it survivable and
  inspectable: durable checkpoints, resume-after-crash, replay/debugging views, and
  human-in-the-loop escalation for high-impact actions. *The harness makes sure a crash, a
  restart, or a dangerous action doesn't turn the loop into a liability.* (This is the same
  sense in which Claude Code is a "harness" around Claude: the model runs the loop; the
  harness supplies persistence, permissions, and the pause-for-human machinery.)

## Where implemented
**Loop engineering** (was already in place):
- Bounded cycle + budgets + stall detection: `agents/orchestrator/research.py` `_loop`,
  `agents/runtime/budgets.py`.
- Errors-as-observations + retry taxonomy: `research.py` `_run_tool`, `agents/runtime/errors.py`.
- Context compaction: `research.py` `_maybe_compact`.

**Agent harness** (this addition — completes what ADR-008 §1/§4/§8 promised):
- Checkpoint store: `agents/runtime/store.py` (`RunRecord`, `RunStore` port, in-memory) +
  `adapters/db/runstore.py` (Postgres, migration `0003_agent_runs`).
- Checkpoint / crash-capture / resume: `research.py` `_checkpoint`, `_execute_run`, `resume()`.
- HITL escalation: `agents/runtime/approvals.py` (`OrderDraft`, `ApprovalQueue`) + the
  `place_order` tool (`agents/tools/portfolio_tools.py`) + the ESCALATED transition in
  `research.py`.
- Approval UI + replay view: `api/routers/agent_admin.py`
  (`GET/POST /v1/approvals`, `GET /v1/agent-runs/{run_id}`).
- Tests: `tests/agents/test_harness.py` (crash→resume cycle, escalation, approvals, scoping).

## How it works here
**Checkpoint & resume.** After every act/observe cycle (and at every terminal transition) the
agent persists a `RunRecord` — the full serialized transcript, tool trajectory, machine state,
and termination reason — upserted by `run_id`. An unexpected exception is *captured*: the run
transitions to FAILED and the final checkpoint is written **before** the exception re-raises,
so the record doubles as a post-mortem. `resume(run_id)` reloads the transcript, trims any
dangling assistant tool-call left by the crash (an ill-formed transcript for a real provider),
and re-enters the loop — the steps already paid for are not repeated. The persisted record is
also the **replay view**: `GET /v1/agent-runs/{id}` shows every message and tool call of any
checkpointed run.

**Human-in-the-loop.** `place_order` carries the `portfolio:write` scope, which chat does not
hold — the chat model can't even *see* the tool. An agent granted the scope still can't
execute an order: the tool validates the draft deterministically (Pydantic — hard rule #5),
queues a `PendingApproval`, and returns `{"status": "requires_approval"}`. The harness detects
that marker **deterministically** (never the model's choice) and transitions the run to
**ESCALATED** — the state that existed in the machine since Phase 3 and is now genuinely
exercised. A human decides via `POST /v1/approvals/{id}`; only approval triggers the (mock)
execution, and a decision is one-shot.

## Why this design
ADR-008 promised all three behaviors — "resumable after crash, fully replayable" (§1), HITL
via a mock order tool (§4), a "replay this run" view (§8) — but until now the state machine
was in-memory and ESCALATED was dead code. This addition closes the gap between the ADR and
the code, which is exactly the right reason to add it (vs. bolting on a feature for its own
sake). Checkpointing at observation boundaries (not every token) balances durability against
write volume; budgets reset per resumed leg because the previous leg already terminated —
the checkpoint retains the audit of prior spend.

## Pros / Cons
- **Pros:** a crash costs one step, not the whole run (and its token spend); every run is
  inspectable after the fact; dangerous actions are structurally impossible without a human;
  all of it is offline-testable (in-memory store + scripted LLM simulate the crash/resume
  cycle deterministically).
- **Cons:** checkpoint writes add I/O per cycle (fine at observation granularity); resumed
  legs get fresh budgets (a deliberate policy — a stricter global budget would need spend
  carried in the record); the approval queue is in-memory demo state (Redis/Postgres in prod);
  transcript trimming on resume discards the crashed step's intent (the model re-plans it).

## Alternatives
- **No harness (rerun from scratch on failure):** simplest, and fine for cheap short loops;
  wasteful and unauditable for long multi-tool runs. Rejected — the whole point of ADR-008.
- **Durable-execution engines (Temporal, Azure Durable Functions):** checkpoint/replay as a
  platform guarantee, with far more robustness (event sourcing, versioned workflows). The
  documented scale-up path; overkill to *learn* the mechanics, which is the goal here.
- **Framework harnesses (LangGraph checkpointers, ADK sessions):** LangGraph's checkpointer
  is essentially this pattern productized. Building it by hand is what makes the interview
  explanation possible; swapping to LangGraph later keeps the same mental model.
- **Approval as a prompt instruction ("ask before ordering"):** trivially bypassed by a model
  slip or injection. Rejected — the gate must be structural (scope + queue + human), not
  behavioral.

## Interview Q&A
- **Q:** What's the difference between the agent loop and the agent harness? **A:** The loop
  is the decision cycle (plan→act→observe, budgets, error re-entry); the harness is the
  scaffolding around it — durable checkpoints, resume, replay, and human escalation. My loop
  can't run away (four budgets); my harness means a crash can't lose the run either.
- **Q:** How does resume work without corrupting the transcript? **A:** Checkpoints are taken
  at observation boundaries; on resume I trim any dangling assistant tool-call the crash left,
  so the model sees a well-formed history and simply re-plans the interrupted step.
- **Q:** How do you stop an agent from executing a dangerous action? **A:** Structurally, not
  behaviorally: the tool's scope keeps it invisible to chat; even with the scope it only
  queues a validated draft and returns `requires_approval`; the runtime — not the model —
  escalates the run, and only a human decision through the API triggers execution.
- **Q:** Why not Temporal or LangGraph's checkpointer? **A:** Same answer as the runtime:
  this is a learning project — building checkpoint/resume/escalation by hand is the point.
  In production I'd reach for LangGraph's checkpointer or Temporal; the mental model
  transfers one-to-one.
