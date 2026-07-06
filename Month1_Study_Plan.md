# Month 1 Study Plan — Python + LLM Foundations
*4 hrs/day, 6 days/week (~96–110 hrs). Daily split: 2.5–3 hrs building, 1–1.5 hrs reading/watching.*

**Rule for the whole month: build > watch.** You have 20 years of engineering — you learn fastest by writing code, not sitting through beginner videos. Treat courses as reference, projects as the real work.

---

## Week 1 — Python fluency (for an experienced engineer)

Goal: read/write idiomatic Python, comfortable with pip/venv, can build a small API.

| Day | Focus (4 hrs) |
|---|---|
| 1 | Setup: Python 3.12+, VS Code, venv, pip. Official Python Tutorial ch. 3–9 at speed. Translate 5 C# idioms you know (LINQ→list comprehensions, async/await, classes, exceptions, generics→typing). |
| 2 | Collections, comprehensions, `typing`, dataclasses, decorators, context managers. Do 10–15 [Exercism Python](https://exercism.org/tracks/python) exercises. |
| 3 | Async (`asyncio`, `httpx`), error handling, packaging/project layout, `requirements.txt`/`uv`. Write a small script that calls a public REST API concurrently. |
| 4 | **FastAPI**: routes, Pydantic models, dependency injection, auto docs. Build a small CRUD API (in-memory store). It's the ASP.NET Web API of Python — you'll feel at home. |
| 5 | Add SQLite/SQL Server access (`pyodbc` or SQLAlchemy) to the CRUD API. Write pytest tests. |
| 6 | **Checkpoint mini-project:** small "watchlist" API (add tickers, fetch quotes from a free API, store, retrieve). Push to GitHub with README. |

**Resources (all free):**
- [Official Python Tutorial](https://docs.python.org/3/tutorial/) — fastest path for experienced devs
- [Exercism Python track](https://exercism.org/tracks/python) — free, mentored exercises
- [FastAPI docs/tutorial](https://fastapi.tiangolo.com/tutorial/) — excellent, hands-on
- Optional reference: *Python for C# developers* articles on Microsoft Learn

---

## Week 2 — How LLMs actually work + prompting

Goal: solid mental model of LLMs; skilled at prompting; understand the API primitives.

| Day | Focus |
|---|---|
| 1 | Andrej Karpathy — [Intro to Large Language Models](https://www.youtube.com/watch?v=zjkBMFhNj_g) (1 hr) + [3Blue1Brown Transformers/Attention videos](https://www.3blue1brown.com/topics/neural-networks). Notes: tokens, context window, temperature, why hallucination happens. |
| 2 | Karpathy — [Deep Dive into LLMs like ChatGPT](https://www.youtube.com/watch?v=7xTGNNLPyMI) (3.5 hr — watch at 1.5x, this is the single best free explainer of pretraining/RLHF). |
| 3 | Prompt engineering: [Anthropic prompt engineering docs](https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview) + DeepLearning.AI short course *ChatGPT Prompt Engineering for Developers* (free). Practice: system prompts, few-shot, XML tags, chain-of-thought. |
| 4 | First API calls: Anthropic and/or OpenAI SDK from Python. Streaming, system prompts, temperature, max tokens, token counting, pricing math. Budget ~₹500–1000 of API credits for the month — worth it. |
| 5 | Structured outputs (JSON mode / Pydantic validation) + **tool/function calling** — make the model call your Week-1 watchlist API. |
| 6 | **Checkpoint:** CLI chatbot with conversation memory, streaming, and one tool (e.g., "what's in my watchlist?"). Push to GitHub. |

**Resources:**
- [Anthropic Academy](https://anthropic.skilljar.com/) — free courses on Claude and API usage
- [Anthropic docs — tool use](https://docs.claude.com/en/docs/build-with-claude/tool-use)
- [DeepLearning.AI short courses](https://www.deeplearning.ai/courses) — free, 1–2 hrs each
- [Prompting Guide](https://www.promptingguide.ai/) — free reference

---

## Week 3 — Embeddings, retrieval basics, and the ecosystem

Goal: understand embeddings/semantic search (RAG prep for Month 2); know the ecosystem beyond one vendor.

| Day | Focus |
|---|---|
| 1 | Embeddings: what they are, cosine similarity. Generate embeddings via API; build a tiny semantic search over 50 text snippets using numpy — no vector DB yet, understand the mechanics first. |
| 2 | [Hugging Face LLM Course](https://huggingface.co/learn/llm-course) ch. 1–2 (free): pipelines, models, tokenizers. Run a small open model locally with [Ollama](https://ollama.com/) (free) — e.g., Llama/Phi on your machine. |
| 3 | Document handling: extract text from PDFs (`pypdf`/`pdfplumber`), chunking basics (fixed, by-heading, overlap). Chunk a mutual fund factsheet or SEBI circular. |
| 4 | Combine: embed the chunks, semantic search over them, feed top-k chunks to the LLM for a grounded answer. **You've just hand-built naive RAG** — Month 2 makes it production-grade. |
| 5 | Azure AI orientation: create free Azure account, deploy a model in Azure AI Foundry, call it from Python. Skim [Microsoft Learn — Generative AI for Beginners](https://github.com/microsoft/generative-ai-for-beginners) (free) lessons 1–6. |
| 6 | **Checkpoint:** "ask questions about this PDF" script with cited chunk sources. Push to GitHub. |

---

## Week 4 — Project 1: Document Q&A web app (portfolio piece #1)

Goal: a deployed, demo-able app. Suggested: **"FinDoc Assistant" — upload a financial document (factsheet, annual report, circular), get summaries and cited answers.**

| Day | Focus |
|---|---|
| 1 | Design (you're good at this): FastAPI backend, endpoints for upload/ask, simple HTML/JS or Streamlit frontend. Architecture diagram in README. |
| 2–3 | Build backend: upload → extract → chunk → embed → store; /ask → retrieve → LLM answer with citations. Streaming responses. |
| 4 | Frontend + polish: chat UI, source display, error handling, cost logging. |
| 5 | Deploy (Azure App Service free tier, or Render/Railway free tier). Write a proper README with diagram, screenshots, design decisions. |
| 6 | **Wrap-up:** LinkedIn post — "I spent a month going from .NET architect to building LLM apps — here's project #1." Review month, list gaps, preview Month 2 (production RAG). |

Use Claude/Claude Code as a pair programmer throughout, but write enough by hand that you can defend every line in an interview.

---

## Certifications — what's worth paying for

| Cert | Cost | Verdict |
|---|---|---|
| **Microsoft AI-102 (Azure AI Engineer Associate)** | ~$100 / ₹4,800 | **Yes — book it now for ~Month 4.** Most recognized by the enterprise/GCC employers you're targeting. Prep is free on Microsoft Learn. |
| Microsoft AI-900 (AI Fundamentals) | ~₹3,700 | Optional quick win in Month 1–2 if you want early momentum; skippable at your level. |
| AZ-305 (Azure Solutions Architect) | ~$165 | Yes *if* you don't hold an Azure architect cert — pairs perfectly with the "AI Solutions Architect" positioning. |
| DeepLearning.AI / Coursera specialization certs | ~₹4k/mo | Content is great (often free to audit); the *certificates* carry little hiring weight. Pay only if the deadline pressure helps you. |
| Random "GenAI certification" from training institutes | ₹30k–2L | **No.** Your GitHub portfolio + AI-102 beats all of these. |

**Total recommended spend for Month 1: ~₹1,000 API credits. Everything else free.**
