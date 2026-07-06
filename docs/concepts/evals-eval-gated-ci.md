# Concept: Golden-set evals & eval-gated CI

## What it is
An **eval** is a test for non-deterministic LLM behavior: instead of `assert f(x) == y`, you
run a question through the real pipeline and check the *outcome* (right tool called, answer
grounded in the right number, advice refused). A **golden set** is a curated list of such
cases. **Eval-gated CI** adds an eval stage to the pipeline — unit tests → integration →
**evals** → deploy — so a prompt/model change that drops accuracy blocks the build, just
like a failing unit test.

## Where implemented
- Runner: `evals/runner.py` (`GoldenCase`, `evaluate`, `EvalReport`).
- Golden set: `evals/golden/f1_f2.json` (7 F1/F2 cases: routing, grounding, refusals).
- Gate CLI: `evals/run.py` (`python -m evals.run`; exits non-zero below threshold).
- Harness tests: `tests/test_eval_runner.py` (scores correct/incorrect trajectories).
- CI: `.github/workflows/ci.yml` (the `Eval gate` step).
- Grep marker: `# CONCEPT: golden-set evals`.

## How it works here
Each `GoldenCase` declares a question and expectations: `expect_tool` (a tool that must be
invoked), `answer_contains` (substrings the grounded answer must include), `refuses` (the
advice guardrail should decline). `evaluate()` runs each case through a real `ChatEngine`
over a **fixed deterministic context** — a seeded in-memory portfolio + fake quotes — so the
only variable is the *model's* behavior. It returns per-case pass/fail + an accuracy score.

The gate CLI compares accuracy to a threshold (0.80) and exits non-zero if below. It needs a
model key; without one it prints `SKIP` and exits 0, so forks/local runs aren't blocked and
CI runs the gate only when the `GOOGLE_API_KEY` secret is present. The **runner logic itself**
is unit-tested with a scripted `FakeLLMProvider` (a correct trajectory passes, a wrong tool
or missing number fails) — so the thing that gates deploys is itself tested, with no key.

## Why this design
ADR-006: "eval-gated CI — a prompt or model change that drops accuracy blocks the pipeline."
Traditional tests can't catch "the assistant now calls the wrong tool" or "answers are less
grounded" — those pass every unit test while quietly regressing. Fixing the data (fake
quotes) isolates the LLM's decisions so the eval measures *routing and grounding*, not a
flaky API. Grounding checks (exact numbers must appear) enforce hard rule #1 end to end: the
answer must reflect the tool's computed value.

## Pros / Cons
- **Pros:** catches silent quality regressions; makes accuracy a release criterion; golden
  set doubles as living documentation of expected behavior; harness is key-free testable;
  deterministic context = reproducible scores.
- **Cons:** live evals cost tokens + are slightly non-deterministic (mitigated by
  temperature 0 and substring—not exact—checks); a small golden set can miss cases (grow it
  over time — "new behavior ⇒ new evals"); substring grounding is coarse (a number could
  appear coincidentally); needs a key, so the gate is conditional.

## Alternatives
- **Only unit/integration tests:** deterministic and necessary, but blind to model-quality
  regressions. Evals complement them, not replace.
- **LLM-as-judge (a model grades the answer):** flexible for open-ended answers, but adds
  cost, its own non-determinism, and a second thing to trust. We use cheap deterministic
  assertions (tool called, substring present) where they suffice; LLM-judge is the upgrade
  for free-form quality (Phase 4).
- **promptfoo / a hosted eval platform:** great tooling and dashboards; we kept a tiny
  in-repo runner so the gate logic is transparent and testable. promptfoo is an easy swap
  since the golden set is plain JSON.

## Interview Q&A
- **Q:** How do you stop a prompt change from silently degrading quality? **A:** An
  eval-gated CI stage runs a golden set through the real pipeline; if routing/grounding
  accuracy drops below a threshold, the build fails — the LLM-era equivalent of a test gate.
- **Q:** How do you make LLM evals reproducible? **A:** Fix everything except the model:
  deterministic seeded data + fake quotes + temperature 0, and assert on tool-called and
  grounded substrings rather than exact prose. The score reflects the model's decisions.
- **Q:** How do you test the eval harness without spending on a model? **A:** Script the
  model with a `FakeLLMProvider` — a correct trajectory scores pass, a wrong tool or missing
  number scores fail — so the gate logic is verified key-free; live runs measure the real
  model when a key is present.
- **Q:** Why check that a specific number appears in the answer? **A:** It enforces
  grounding — the assistant must report the tool's computed value, not a hallucinated one
  (hard rule #1), verified end to end.
