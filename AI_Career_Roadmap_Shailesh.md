# Career Plan & AI Learning Roadmap
*For: 20-yr .NET/fintech engineer (Fidelity, LPL Financial), Mumbai (Airoli/central line) or remote*
*Prepared: July 2026*

---

## 1. Your Positioning & Salary Target

Your profile is stronger than a generic ".NET developer": **20 years building trading applications for US financial clients** (Fidelity, LPL) with .NET, Kafka, SQL Server, Angular. That's capital-markets domain + event-streaming + full-stack — exactly what BFSI Global Capability Centers (GCCs) in Mumbai/Navi Mumbai hire architects for.

### Realistic salary bands (2026, 20 yrs exp)

| Employer type | Typical CTC | Notes |
|---|---|---|
| Service companies (Capgemini, TCS, Infosys, LTIMindtree) | ₹30–40 L | Your current band; limited upside |
| Product companies / fintechs | ₹40–55 L | Higher bar, higher pay |
| **BFSI GCCs / captives** (Morgan Stanley, Nomura, JPMC, UBS, BNP Paribas, Mastercard, Fidelity FMR India) | **₹40–60 L+** | Best fit for your profile |
| Same roles + demonstrated GenAI skills | +20–40% premium | The market pays extra for AI-capable architects |

**Target ask: ₹42–50 L** for Solution/Senior Architect roles at a GCC. Coming from ₹30 L at Capgemini, a 35–60% jump when moving service → captive/product is normal, not greedy.

### Location advantage (Airoli / central line)
- **Airoli–Ghansoli (Mindspace, Gigaplex):** Accenture, Capgemini, Mastercard, CitiusTech, Quantiphi, TCS
- **Powai:** Nomura, CRISIL
- **Vikhroli/Kanjurmarg:** Godrej One area, JPMC (nearby BKC), Colgate GBS
- **BKC/Lower Parel (doable on central line):** JPMC, UBS, Morgan Stanley, BNP Paribas (also has Ghansoli office)
- Remote: US-fintech-serving product companies and startups; your US client experience + overlap willingness is a real asset

### Note on the career break
Frame it proactively in one line: "Took a planned break; used it to upskill in AI — here are the projects I built." A break plus a visible learning portfolio reads far better than a break alone. This is exactly what the roadmap below produces.

---

## 2. AI Learning Roadmap (6 months, ~2 hrs/day)

Strategy: **don't become an ML researcher — become an AI Solutions Architect.** Companies desperately need people who can design and ship production LLM systems into enterprise (especially financial) environments. That's 20% new AI knowledge + 80% the architecture skills you already have. LLM/RAG/agent skills carry a 25–40% pay premium in India right now.

### Month 1 — Foundations
- **Python working fluency** (you don't need mastery; 2 weeks). You know programming — learn idioms, pip/venv, FastAPI basics.
- **LLM fundamentals:** tokens, context windows, embeddings, prompting patterns, function/tool calling. Do this by *building*, not watching videos.
- Call OpenAI/Anthropic/Azure OpenAI APIs directly (no frameworks yet).
- **Project 1:** CLI/simple web tool that summarizes and answers questions over a document via API.
- Keep using Claude/Claude Code daily — AI-assisted development itself is now an interview topic.

### Month 2 — RAG (the #1 hireable skill)
- Embeddings + vector stores (start pgvector or Azure AI Search — enterprise-relevant; try Qdrant/Chroma too).
- Chunking strategies, hybrid search, re-ranking, citations.
- **Project 2 (portfolio centerpiece):** *Financial document intelligence app* — RAG over mutual fund factsheets / SEBI circulars / brokerage research reports, with cited answers. This screams "fintech + AI."

### Month 3 — Agents, tool use & .NET bridge
- Agent patterns: tool calling, planning, multi-step workflows, MCP (Model Context Protocol).
- **Semantic Kernel (.NET)** — this is your unfair advantage: enterprise .NET shops adopting AI use Semantic Kernel + Azure OpenAI, and very few people know both deeply.
- **Project 3:** An agent in .NET/Semantic Kernel — e.g., a "portfolio operations assistant" that reads positions from SQL Server, checks corporate-action feeds, drafts client notifications.

### Month 4 — Production & Azure AI
- Evals (promptfoo/custom), guardrails, hallucination handling, cost/latency optimization, observability.
- Azure AI Foundry, Azure OpenAI, AI Search, content safety — the enterprise stack.
- **Certification: Azure AI Engineer Associate (AI-102).** Cheap, fast, and HR filters look for it. (Optional second: Azure Solutions Architect AZ-305 if you don't have it.)
- Harden Project 2 or 3: auth, logging, evals, deployed on Azure.

### Months 5–6 — Portfolio, brand, job search (overlap with applications)
- Polish 2–3 projects on GitHub with excellent READMEs and architecture diagrams.
- Write 3–4 LinkedIn posts / short articles: "Building RAG for financial documents — what I learned," etc. Recruiters find you this way.
- Retitle yourself: **"Solution Architect — .NET | Capital Markets | GenAI (RAG, Agents, Azure AI)"**
- Practice system-design interviews with AI components ("design a compliance document Q&A system for a broker-dealer" — you can ace this).
- Apply: GCC career pages directly (Nomura, MS, JPMC, Mastercard, Fidelity), Instahyre, Naukri (architect band), LinkedIn, referrals from ex-Capgemini/Fidelity colleagues.

### Weekly rhythm
~2 hrs/day: 1 hr build, 30 min read/learn, 30 min notes/LinkedIn. Consistency beats intensity.

---

## 3. Robotics — honest assessment

Skip it as a career move, given your stated objective (good salary + stable job, Mumbai/remote):
- It needs mechatronics/control-systems/embedded background you'd take 2–3 years to build.
- The Indian robotics job market is small, Bangalore/Pune-centric, hardware-bound (no remote), and pays *less* than what you can get above.
- The AI path gets you to higher pay in 6 months, not 3 years.

If robotics genuinely excites you, keep it as a hobby (ROS2 + simulation, or a Raspberry Pi project) — and note that the AI/agents skills above are the software layer of robotics anyway, so nothing is wasted.

---

## 4. 30-day action list

1. Update resume + LinkedIn with capital-markets keywords (order management, trading platforms, Kafka streaming, FIX if applicable).
2. Start Month 1 of the roadmap this week.
3. Reconnect with 10 ex-colleagues (Capgemini/Fidelity/LPL side) — referrals are the highest-conversion channel at your seniority.
4. Register on Instahyre + set Naukri/LinkedIn alerts for "Solution Architect .NET" in Navi Mumbai/Thane/remote.
5. Book AI-102 exam for ~Month 4 as a forcing function.
