# Concept: Embeddings & the pgvector store (HNSW)

## What it is
**Embeddings** turn text into vectors where nearby vectors ≈ similar meaning, enabling
semantic search. We store them in **Postgres + pgvector** with an **HNSW** index for fast
approximate nearest-neighbour search — one database for relational data *and* vectors.

## Where implemented
- Port: `Embedder` in `domain/rag.py`. Adapters: `adapters/embeddings/gemini.py` (real,
  768-dim, via LiteLLM) + `adapters/embeddings/fake.py` (deterministic, same dim, offline).
- Column + index: migration `0002` (`Vector(768)`, HNSW `vector_cosine_ops`), ORM `ChunkRow`.
- Write/search: `adapters/vectorstore/chunks.py`.
- Grep marker: `# CONCEPT: embeddings`.

## How it works here
The `Embedder` port has `dimension` + batch `embed`. Gemini's `gemini-embedding-001` (asked for 768 dims) returns
768-dim vectors (Anthropic has no embeddings API — a point in Gemini's favour here); the fake
uses bag-of-words hashing into the *same* 768 dims so tests hit the identical schema. We
L2-normalize, so cosine similarity is a dot product. The `chunks.embedding` column is
`vector(768)` with an **HNSW** index using cosine ops; search orders by the `<=>` cosine
distance operator. HNSW (a navigable small-world graph) gives better recall/latency than
IVFFlat at this scale (ADR-003); `m` and `ef_construction` are documented tunables.

**Critical invariant:** the *same* embedder must be used for ingestion and query — different
models produce incomparable vector spaces. One config flag (`USE_FAKE_EMBEDDINGS`) governs
both.

## Why this design
ADR-002/003: one database for facts + chunks means fewer moving parts and transactional
consistency (a chunk and its document commit together), and pgvector is enough at demo scale
— with a documented revisit threshold (~5M vectors / 100 QPS) before reaching for a dedicated
vector DB. That "here's exactly when I'd change this" is the senior-architect signal.

## Pros / Cons
- **Pros:** one DB to run/back up; transactional; HNSW is fast + high-recall; Gemini
  embeddings are free-tier and first-party; fake keeps tests offline and schema-identical.
- **Cons:** pgvector isn't a specialized vector DB (scaling ceiling — documented); HNSW index
  build is memory-heavy and its params need tuning; embedding dim is fixed at the column level
  (a model change with a new dim = a migration + re-embed).

## Alternatives
- **Dedicated vector DB (Pinecone/Weaviate/Qdrant):** more scale/features, but another managed
  service + bill + consistency seam. Rejected until the documented threshold. *When:* millions
  of vectors or high QPS.
- **IVFFlat instead of HNSW:** cheaper to build, but worse recall/latency trade-off at our
  scale. HNSW chosen deliberately.
- **In-process FAISS / numpy search:** great for prototypes, but no persistence/transactions;
  we hand-built numpy search while learning, then moved to pgvector for production shape.

## Interview Q&A
- **Q:** Why keep vectors in Postgres instead of a vector DB? **A:** One database for
  relational + vector = fewer services, transactional consistency, and pgvector is sufficient
  at this scale. I documented the exact threshold (~5M vectors / 100 QPS) to revisit.
- **Q:** HNSW vs IVFFlat? **A:** HNSW gives better recall/latency at our scale for a higher
  build cost; I picked it and recorded the `m`/`ef_construction` tunables.
- **Q:** Biggest embedding footgun? **A:** Using different embedders for ingest vs query —
  incomparable vector spaces. One config flag governs both here.
- **Q:** Why is the fake embedder the same dimension as Gemini? **A:** So tests exercise the
  real `vector(768)` column and index, not a toy schema.
