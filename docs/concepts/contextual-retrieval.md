# Concept: Chunking & Anthropic Contextual Retrieval (ADR-007)

## What it is
Splitting documents into retrievable **chunks**, and — crucially — giving each chunk a short
**situating context** before embedding it, so a fragment like "the resolution passed with
99.2%" still says *which* company/meeting/resolution. That's Anthropic's **Contextual
Retrieval**: an LLM writes a 50-100 token context using the whole document, prepended to the
chunk for BOTH the embedding and the BM25 index. Measured with **recall@k**.

## Where implemented
- Chunker: `src/portfoliopilot/agents/ingestion/chunk.py` (deterministic, overlap, headings).
- Contextualizer: `agents/ingestion/contextualize.py` + `prompts/contextualize/v1.md`.
- The payload: `Chunk.embed_text` (context + text) in `domain/rag.py`.
- Metric: `evals/retrieval.py` (`recall_at_k`), tests in `tests/test_retrieval_metric.py`.
- Grep markers: `# CONCEPT: chunking strategies`, `# CONCEPT: contextual retrieval`.

## How it works here
`chunk_document` splits on paragraphs, packs to a char budget with overlap, and tags a
section from headings — deterministic code (the LLM never chunks). Then, for each chunk,
`contextualize_chunks` sends the **whole document (as a delimited data block) + the chunk** to
a small model and prepends the returned context. The same enriched `embed_text` feeds both the
vector index and the Postgres full-text index (contextual embeddings + contextual BM25).

**Cost control (as Anthropic recommends):** the document block is identical across a
document's chunk calls → a cacheable prefix (~90% input-cost cut via prompt caching); a small
model; one-time, on the async ingestion path, not the query path. The `contextualize` toggle
on the pipeline lets us ingest the same corpus with and without context and chart the
**recall@5 before/after** — reproducing Anthropic's benchmark on our own labeled set.

## Why this design
ADR-007. Filings are exactly the document type naive chunking hurts most (numbers and
resolutions lose their subject). Anthropic's published numbers: contextual embeddings cut
retrieval failure ~35%, + contextual BM25 ~49%, + reranking ~67%. We implement the full stack
and *measure* it rather than claiming it.

## Pros / Cons
- **Pros:** large precision gain on our document type; pairs with (not replaces) hybrid
  search + rerank; a second, concrete demonstration of prompt caching; measurable.
- **Cons:** ingestion is slower and costs tokens (one LLM call per chunk); re-contextualize if
  chunking strategy changes (mitigated: ingestion is replayable from the source document);
  char-budget chunking is structure-blind (heading/token-aware is the upgrade).

## Alternatives
- **Naive fixed-size chunks, no context:** simplest, and the baseline we measure against —
  poor recall on fragments. Rejected as the default.
- **Bigger chunks / whole-document embedding:** keeps context but kills precision and blows
  the context budget at answer time. *When:* very short documents.
- **Semantic/late chunking, sentence-window, parent-document retrieval:** all valid context-
  preservation strategies; contextual retrieval is the one ADR-007 commits to and benchmarks.

## Interview Q&A
- **Q:** Why not just embed raw chunks? **A:** Naive chunks lose their subject — "99.2% in
  favour" doesn't say of what. Prepending an LLM-written situating context (contextual
  retrieval) cut our retrieval failures materially; I measured recall@5 before/after.
- **Q:** Isn't an LLM call per chunk expensive? **A:** It's a one-time ingestion cost, off the
  query path, on a small model, with the document cached as a shared prefix (~90% cheaper) —
  exactly Anthropic's cost recipe.
- **Q:** How do you know it helped? **A:** recall@5 on a labeled set, contextual on vs off —
  the before/after goes on the public quality dashboard.
- **Q:** What breaks if you change chunking later? **A:** You re-contextualize and re-embed;
  because ingestion replays from the source document, that's a re-run, not a data-loss event.
