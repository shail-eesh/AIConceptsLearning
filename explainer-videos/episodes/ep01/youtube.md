# EP01 · YouTube metadata

**Video file:** `EP01-The-Big-Picture.mp4` (16:29 · 1920×1080 · 30 fps)
**Playlist:** PortfolioPilot — Build a Trustworthy AI Assistant (GenAI Engineering, start to finish)
**Category:** Education · **Language:** English · **Made for kids:** No
**Suggested thumbnail text:** "AI you can TRUST" + "EP 1 · The Big Picture"

## Title (≤ 100 chars)
Build a Trustworthy AI Assistant: The Big Picture (Architecture, RAG, Agents) | PortfolioPilot EP1

**Alternates**
- Why your LLM should never do math: architecting a production AI assistant | EP1
- GenAI system design end to end: routers, RAG, bounded agents, evals | PortfolioPilot EP1

## Description
Most AI demos work on a good day. This series is about building AI systems you can actually trust, engineered the way a bank would engineer them.

In Episode 1 we tour PortfolioPilot from 10,000 feet. It's a voice-enabled AI assistant for (synthetic) Indian stock portfolios. We cover what it does, how every piece fits together, and why each major architecture decision was made, including the alternatives we rejected.

You'll learn:
• Why the LLM must never compute numbers (deterministic tools + Decimal maths)
• The full architecture: FastAPI gateway → router → five lanes → pure domain core
• ADR-001: modular monolith vs microservices vs big ball of mud
• Hexagonal architecture (ports & adapters) in practice
• ADR-002: routing by data shape instead of "RAG everything"
• ADR-008: bounding agent loops with four budgets
• Kafka events, MCP servers, a .NET / Semantic Kernel service, and the trust layer (guardrails, OpenTelemetry, eval-gated CI)

Chapters
0:00 Cold open
0:54 What we're building
2:11 How this series works
2:36 The most important idea
3:31 Architecture at 10,000 feet
5:17 ADR-001 · Modular monolith
7:15 Ports & adapters
8:08 Life of a question
9:29 ADR-002 · Route by data shape
11:16 ADR-008 · Bounded agents
12:37 Events, MCP and .NET
13:38 The trust layer
14:29 The stack
14:59 The road ahead
15:44 Recap & quiz

Quiz answers: see the pinned comment (or quiz-answers.md in the repo).
Source code: https://github.com/Cryptlesh/AIConceptsLearning

⚠️ Educational project. All data is synthetic. Nothing in this video is investment advice.

#GenAI #AIEngineering #SystemDesign

## Tags
GenAI engineering, AI system design, LLM architecture, RAG, retrieval augmented generation, AI agents, bounded agents, tool calling, function calling, MCP, Model Context Protocol, hexagonal architecture, ports and adapters, modular monolith, architecture decision records, ADR, FastAPI, Python, pgvector, Kafka, Semantic Kernel, OpenTelemetry, LLM evals, prompt injection, guardrails, LiteLLM, Gemini, AI portfolio assistant, software architecture, production AI

## Pinned comment (quiz)
Quiz from the end of the episode. Try before you peek!
1) Why is P&L calculated with Decimal, not float?
2) Why does the router fall back to CHAT, not RAG, when it can't parse the model's output?
3) Name the four budgets that bound every agent run.
Answers: [link to quiz-answers.md]
