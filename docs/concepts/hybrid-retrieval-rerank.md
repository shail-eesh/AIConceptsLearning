# Concept: Hybrid retrieval (BM25 + vector) & reranking

## What it is
Combining **lexical** search (BM25 / Postgres full-text — great for exact terms, tickers,
numbers) with **semantic** vector search (great for meaning/paraphrase), running them in
**parallel** and **fusing** the results, then **reranking** the top candidates with a more
accurate model. Lexical and semantic each miss things the other catches; together + reranked
they're much stronger.

## Where implemented
- Hybrid search: `adapters/vectorstore/chunks.py` `HybridSearcher` (parallel BM25 + vector,
  Reciprocal Rank Fusion).
- Reranker: `adapters/rerank.py` `LexicalReranker` (Reranker port; cross-encoder/API drop-in).
- Grep marker: `# CONCEPT: hybrid retrieval`.

## How it works here
`HybridSearcher.search` fires two queries concurrently (`asyncio.gather` over two
connections): a Postgres full-text query (`ts_rank` over the generated `tsv`) and a pgvector
cosine query (`<=>`), each over `embed_text` (so both are *contextual* — ADR-007). Their
ranked lists are merged with **Reciprocal Rank Fusion**: `score = Σ 1/(k + rank)`. RRF is
rank-based, so it doesn't matter that BM25 and cosine scores live on different scales — a
robust, tuning-free merge. Running both in parallel means hybrid quality at `max(t1, t2)`, not
`t1 + t2` (ADR-003). The top-N candidates then go to the **reranker** (top-20 → top-5), which
reorders by joint (query, chunk) relevance — here a deterministic overlap stand-in, with a
cross-encoder / Cohere rerank API as the documented production drop-in.

## Why this design
ADR-003. Financial questions mix exact tokens ("₹8 per share", "resolution 4") where BM25
wins and paraphrased intent ("what payout did they approve") where vectors win. Hybrid +
rerank is the recipe that (with contextual chunks) reaches Anthropic's ~67% failure
reduction. Parallelism and a top-20-only rerank keep it inside the latency budget.

## Pros / Cons
- **Pros:** covers both lexical and semantic matches; RRF needs no score calibration; parallel
  keeps latency low; reranking is a big precision boost for ~100-200ms on only 20 items.
- **Cons:** two indexes to maintain (FTS + vector); RRF ignores score magnitude (usually fine);
  a real reranker is another model to host (start with an API); more moving parts than pure
  vector search.

## Alternatives
- **Vector-only search:** simplest, but misses exact-term matches (tickers, amounts) that BM25
  nails. Rejected for finance text.
- **BM25-only:** no semantic/paraphrase matching. Rejected.
- **Weighted score blend instead of RRF:** possible, but requires calibrating two different
  score scales; RRF sidesteps that. *When:* you have labeled data to tune weights.
- **Rerank everything (no first-stage):** cross-encoders are too slow to run over the whole
  corpus; two-stage (cheap retrieve → accurate rerank) is why this works.

## Interview Q&A
- **Q:** Why hybrid instead of just vectors? **A:** Lexical (BM25) catches exact terms —
  tickers, amounts, resolution numbers — that embeddings blur; vectors catch paraphrase. Fusing
  both beats either alone, especially on filings.
- **Q:** How do you merge two differently-scaled score lists? **A:** Reciprocal Rank Fusion —
  it sums `1/(k+rank)`, so it's rank-based and needs no score calibration.
- **Q:** Why parallelize the two searches? **A:** So hybrid costs `max(t1,t2)` not `t1+t2` —
  a latency tactic from ADR-003; they run on separate connections via `asyncio.gather`.
- **Q:** Why rerank only 20 items? **A:** Cross-encoders are accurate but slow; running one
  over the whole corpus is infeasible. Cheap first-stage retrieval narrows to 20, then the
  reranker gives a big precision gain on just those.
