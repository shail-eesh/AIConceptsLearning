# Concept: Grounded synthesis, citations & out-of-corpus refusal

## What it is
Turning retrieved chunks into an **answer grounded only in those sources**, with **inline
citations**, and **refusing** when the corpus doesn't contain the answer instead of
hallucinating from the model's parametric memory.

## Where implemented
- Synthesizer: `agents/rag/synthesize.py` + `prompts/rag_answer/v1.md`.
- Service: `agents/rag/service.py` `RagService` (embed → search → rerank → synthesize).
- Endpoint: `api/routers/ask.py` (`GET /v1/ask`). Domain: `RagAnswer` in `domain/rag.py`.
- Grep marker: `# CONCEPT: grounded citations`.

## How it works here
`synthesize_answer` builds a numbered SOURCES block from the reranked top chunks and instructs
the model (via a versioned prompt) to answer using ONLY those sources, citing them inline
`[1] [2]`, and to reply with a fixed refusal sentence if the sources don't contain the answer.
Two hallucination controls:
1. **Deterministic refusal on weak retrieval** — if nothing was retrieved (or everything is
   below a relevance floor), we refuse *without calling the LLM*. Out-of-corpus questions must
   not be answered from memory.
2. **Grounding by construction** — the prompt forbids outside knowledge; the returned
   `citations` are exactly the filings passed in; a model refusal is detected and its citations
   cleared.
The source text is passed as data (never instructions), consistent with the injection defense.

## Why this design
ADR-002/004. The whole promise of RAG here is *grounded, cited* answers over real filings; an
ungrounded or uncited answer is worse than no answer in a finance context. Refusing on
out-of-corpus questions is a feature (and an eval): it's how we keep the assistant from
confidently inventing a dividend it never read.

## Pros / Cons
- **Pros:** answers are traceable to a source (page/section citation); out-of-corpus refusals
  prevent confident hallucination; deterministic refusal saves a pointless LLM call; the
  service is one clean Tier-3 step the router can call.
- **Cons:** citation enforcement is prompt-driven (a determined model can still miscite —
  Phase-4 evals add a citation-validity check); a fixed relevance floor is coarse; the final
  answer genuinely needs an LLM (no fully-offline answer path — retrieval is offline-testable,
  synthesis is not).

## Alternatives
- **Answer from the LLM's own knowledge (no retrieval):** fast, but ungrounded and
  hallucination-prone on specific filings — the opposite of the goal.
- **Extractive QA (return the exact source span, no generation):** maximally grounded, but
  clunky for multi-source or paraphrased answers; generation with citations is friendlier.
- **Always answer, never refuse:** higher coverage, but invites confident wrong answers on
  out-of-corpus questions. We refuse deliberately and measure it.
- **LLM-as-judge citation checking now:** valuable, deferred to Phase-4 evals to keep this
  step simple.

## Interview Q&A
- **Q:** How do you stop the RAG answer from hallucinating? **A:** The prompt restricts the
  model to the provided sources and requires citations; and if retrieval is empty/weak we
  refuse deterministically without even calling the model — out-of-corpus questions aren't
  answered from parametric memory.
- **Q:** What does a citation point to? **A:** The document title + section/page of the chunk
  the claim came from; `RagAnswer.citations` are the exact sources used.
- **Q:** Why refuse instead of doing your best? **A:** In finance a confident wrong answer is
  worse than "I don't have that." Refusal is a tested behavior, not a failure.
- **Q:** Can you run RAG fully offline? **A:** Retrieval yes (fake embedder, real Postgres);
  the final grounded answer needs an LLM — that's the one piece that needs a key.
