# Concept: Fact extraction & the Tier-2 knowledge base

## What it is
Turning unstructured filing text into **structured facts** (AGM date, dividend, ex-date,
board change) stored in a relational **Tier-2 knowledge base** for exact, keyed lookup — no
RAG, no LLM at query time. The LLM does the *fuzzy* extraction; **deterministic code
validates** every proposal before it enters the KB.

## Where implemented
- Extractor: `agents/ingestion/facts.py` + `prompts/extract_facts/v1.md`.
- KB store: `adapters/vectorstore/facts.py` `FactRepository` (keyed lookup, idempotent upsert);
  `facts` table in migration `0002` (JSONB attributes, `(ticker,kind,source)` unique key).
- Grep markers: `# CONCEPT: LLM-as-extractor`, `# CONCEPT: validation before mutation`.

## How it works here
`extract_facts` sends the filing (as a delimited data block) to the LLM asking for a JSON
array of `{kind, attributes, effective_date}`. The response passes through a **deterministic
gate** (`_validate`): only allowed `kind`s, well-formed `attributes`, parseable dates become
`Fact`s — everything else is dropped. So the LLM's judgment is used, but *what enters the KB
is validated code output* (hard rule #5: no LLM decision mutates state without a deterministic
validation layer). Facts upsert on `(ticker, kind, source)`, so re-ingesting a document
updates rather than duplicates — the ingestion event is the single source of truth (ADR-002).
Queries are exact keyed lookups (`lookup(ticker, kind)`) — microsecond-fast, zero
hallucination surface. "When is Reliance's AGM?" is answered from here, not RAG.

## Why this design
ADR-002: route by data shape. Stable, exact facts belong in a structured store answered by a
keyed lookup, not a probabilistic RAG pass. It's faster, cheaper, 100% precise, and degrades
gracefully (Tier-2 answers even if vector search is down). Fine-tuning was rejected for
knowledge injection — facts change and fine-tuning bakes in stale data.

## Pros / Cons
- **Pros:** exact + instant lookups; no query-time LLM/tokens; no hallucination on facts;
  idempotent + replayable; robust (best-effort — a failed extraction degrades to zero facts,
  not a crashed document).
- **Cons:** the extraction pipeline is extra build cost; two stores (KB + vector) kept
  consistent (mitigated by one ingestion source); the fixed `kind` taxonomy needs extending as
  new fact types appear; extraction quality depends on the model + prompt.

## Alternatives
- **RAG everything (answer fact questions from chunks):** slower, probabilistic, and can
  hallucinate a date. Rejected — the anti-pattern ADR-002 exists to avoid.
- **Fine-tuning to "know" the facts:** bakes in stale data, costs more, wrong tool for
  knowledge injection. Rejected (documented for interview discussion).
- **Manual/rule-based extraction (regex/templates):** precise where filings are uniform, but
  brittle across formats; the LLM generalizes, and the validation gate keeps it honest.
- **GraphRAG everywhere:** overkill; light graph edges in Tier-2 capture the useful structure.

## Interview Q&A
- **Q:** Why not answer "when is the AGM?" with RAG? **A:** It's an exact fact — a keyed Tier-2
  lookup is faster, cheaper, and 100% precise; RAG would be slower and could hallucinate.
  Route by data shape (ADR-002).
- **Q:** An LLM extracts your facts — how do you trust them? **A:** The LLM only *proposes*;
  deterministic validation (allowed kinds, date parsing, shape) gates what actually enters the
  KB. Judgment from the model, correctness from the code.
- **Q:** Why not fine-tune the model on the facts? **A:** Facts change; fine-tuning bakes in
  stale data and is the wrong tool for knowledge injection. A KB updates with each ingestion.
- **Q:** How do you avoid duplicate facts on re-ingest? **A:** Upsert on
  `(ticker, kind, source)`; re-running the pipeline updates in place — ingestion is replayable
  and idempotent.
