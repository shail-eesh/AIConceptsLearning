// PortfolioPilot teaching UI — vanilla JS, no build step.
//
// How it works: the server streams one SSE `step` event per pipeline stage (see
// agents/orchestrator/turn.py). We queue those events and play them back at a readable pace,
// lighting up the matching node of the flow diagram and appending a plain-language log card.
// All page text is set with textContent (never innerHTML with model or document text), the
// same output-handling rule the backend follows (ADR-004).

"use strict";

const $ = (sel) => document.querySelector(sel);

/** Create an element. Children may be nodes or strings (strings become text nodes). */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return node;
}

/** Replace a node's children. Flattens arrays and drops null/false (replaceChildren does neither). */
function setKids(node, ...children) {
  node.replaceChildren(...children.flat(Infinity).filter((c) => c != null && c !== false && c !== ""));
}

const inr = (v) => "₹" + Number(v).toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const pct = (v) => (Number(v) >= 0 ? "+" : "") + Number(v).toFixed(2) + "%";

// ---------------------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------------------
const state = {
  catalog: null,
  speed: 450, // ms per step; 0 = instant
  queue: [],
  playing: false,
  current: null, // { events: [], bubble, replay }
  stepCount: 0,
  lastNode: null,
  filter: "all",
  sid: localStorage.getItem("pp_sid") || newSession(),
};

function newSession() {
  const id = crypto.randomUUID();
  localStorage.setItem("pp_sid", id);
  return id;
}

// ---------------------------------------------------------------------------------------
// Flow diagram
// ---------------------------------------------------------------------------------------
// Node ids match the backend's `Node` enum (agents/orchestrator/trace.py) plus you/answer.
const W = 460;
const NODES = {
  you:       { x: 230, y: 22,  w: 120, label: "Your question" },
  guard_in:  { x: 230, y: 74,  w: 170, label: "Input guardrail", sub: "keyword rules" },
  router:    { x: 230, y: 126, w: 170, label: "Router (picks the path)", sub: "small LLM" },
  cache:     { x: 230, y: 178, w: 150, label: "Semantic cache", sub: "seen it before?" },
  planner:   { x: 52,  y: 236, w: 96,  label: "LLM picks tools", sub: "large LLM" },
  tools:     { x: 40,  y: 300, w: 70,  label: "Tools", sub: "Tier-1" },
  kb:        { x: 116, y: 300, w: 70,  label: "KB fact", sub: "Tier-2" },
  rag:       { x: 192, y: 300, w: 70,  label: "RAG", sub: "Tier-3" },
  news:      { x: 268, y: 300, w: 70,  label: "MCP news", sub: "MCP" },
  research:  { x: 344, y: 300, w: 70,  label: "Agent", sub: "loop" },
  chat:      { x: 420, y: 300, w: 70,  label: "Chat", sub: "reply" },
  llm:       { x: 230, y: 366, w: 170, label: "Write the answer", sub: "LLM or template" },
  guard_out: { x: 230, y: 418, w: 170, label: "Output guardrail", sub: "sanitize" },
  answer:    { x: 160, y: 470, w: 120, label: "Answer" },
  memory:    { x: 320, y: 470, w: 130, label: "Memory", sub: "for follow-ups" },
};
const BRANCHES = ["tools", "kb", "rag", "news", "research", "chat"];
const EDGES = [
  ["you", "guard_in"], ["guard_in", "router"], ["router", "cache"],
  ["cache", "planner"], // money questions: a model chooses the tools first
  ...BRANCHES.filter((b) => b !== "tools").map((b) => ["cache", b]),
  ["planner", "tools"], ["tools", "planner"], // the tool loop: call → result → decide again
  ["planner", "llm"], // live: the same model writes the answer from the results
  ...BRANCHES.map((b) => [b, "llm"]), // offline: a template writes it
  ["kb", "rag"], // tier fallback: no exact fact → search documents
  ["cache", "answer"], // cache hit shortcut
  ["guard_in", "answer"], // blocked
  ["llm", "guard_out"], ["guard_out", "answer"], ["answer", "memory"],
];
const FLOW_H = 494;
const H = 30;
const svgNS = "http://www.w3.org/2000/svg";
const svgEl = (tag, attrs) => {
  const n = document.createElementNS(svgNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
};

function drawFlow() {
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${FLOW_H}`, role: "img" });
  svg.appendChild(svgEl("title", {})).textContent =
    "Pipeline: question, input guardrail, router, cache, one of six paths (tools are chosen by an LLM in a loop), answer writer, output guardrail, answer, memory";
  const edgeLayer = svgEl("g", {});
  svg.appendChild(edgeLayer);
  for (const [a, b] of EDGES) {
    const A = NODES[a], B = NODES[b];
    let d;
    if (a === "kb" && b === "rag") d = `M ${A.x + A.w / 2} ${A.y} L ${B.x - B.w / 2} ${B.y}`;
    else if (a === "planner" && b === "tools") d = `M ${A.x - 14} ${A.y + H / 2} L ${B.x - 14} ${B.y - H / 2}`;
    else if (a === "tools" && b === "planner") d = `M ${B.x + 8} ${A.y - H / 2} L ${B.x + 8} ${B.y + H / 2}`;
    else if (a === "planner" && b === "llm") d = `M ${A.x + A.w / 2} ${A.y} C ${A.x + 150} ${A.y}, ${B.x - 120} ${B.y}, ${B.x - B.w / 2} ${B.y}`;
    else if ((a === "cache" || a === "guard_in") && b === "answer")
      d = `M ${A.x - A.w / 2} ${A.y} C ${-20} ${A.y}, ${-20} ${B.y}, ${B.x - B.w / 2} ${B.y}`;
    else if (a === "answer" && b === "memory") d = `M ${A.x + A.w / 2} ${A.y} L ${B.x - B.w / 2} ${B.y}`;
    else d = `M ${A.x} ${A.y + H / 2} C ${A.x} ${(A.y + B.y) / 2}, ${B.x} ${(A.y + B.y) / 2}, ${B.x} ${B.y - H / 2}`;
    edgeLayer.appendChild(svgEl("path", { d, class: "edge", "data-edge": `${a}>${b}` }));
  }
  for (const [id, n] of Object.entries(NODES)) {
    const g = svgEl("g", { class: "node", "data-node": id, tabindex: "0" });
    g.appendChild(svgEl("rect", { x: n.x - n.w / 2, y: n.y - H / 2, width: n.w, height: H }));
    const label = svgEl("text", { x: n.x, y: n.sub ? n.y - 5 : n.y });
    label.textContent = n.label;
    g.appendChild(label);
    if (n.sub) {
      const sub = svgEl("text", { x: n.x, y: n.y + 8, class: "sub", "data-sub": id });
      sub.textContent = n.sub;
      g.appendChild(sub);
    }
    const tip = svgEl("title", {});
    tip.textContent = nodeHelp(id);
    g.appendChild(tip);
    g.addEventListener("click", () => focusNode(id));
    svg.appendChild(g);
  }
  setKids($("#flow"), svg);
}

function nodeHelp(id) {
  const help = {
    you: "Your question enters the pipeline here.",
    guard_in: "Layered: free keyword rules first, then (live) a classifier model for rephrased advice requests.",
    router: "A small, cheap LLM picks the PATH (tools, KB, RAG, news, agent, chat). It does not pick tools.",
    planner: "On the tools path a larger LLM reads the tool descriptions, picks a tool and its arguments, reads the result, and repeats until it can answer.",
    cache: "Reuses a recent answer to a near-identical question (only for non-personal routes).",
    tools: "Tier-1: Python functions the LLM asked for. Python computes every number.",
    kb: "Tier-2: exact facts looked up by key in Postgres.",
    rag: "Tier-3: embed, hybrid search, rerank, answer with citations.",
    news: "News from an MCP server: the same protocol Claude Desktop uses.",
    research: "A bounded agent loop: the model plans several tool calls itself.",
    chat: "General conversation.",
    llm: "Phrases the answer from the gathered data: an LLM in live mode, a template offline.",
    guard_out: "Strips HTML; in live mode a classifier also checks the answer doesn't recommend a trade.",
    answer: "What you see in the chat.",
    memory: "Keeps the question and answer for follow-up questions.",
  };
  return help[id] || id;
}

function resetFlow() {
  document.querySelectorAll(".flow .node").forEach((n) => n.setAttribute("class", "node"));
  document.querySelectorAll(".flow .edge").forEach((e) => e.setAttribute("class", "edge"));
  for (const [id, n] of Object.entries(NODES)) {
    const sub = document.querySelector(`[data-sub="${id}"]`);
    if (sub) sub.textContent = n.sub;
  }
  state.lastNode = null;
}

function setNode(id, status) {
  const g = document.querySelector(`.flow .node[data-node="${id}"]`);
  if (!g) return;
  const wasLit = isLit(id);
  g.setAttribute("class", `node ${status}`);
  // The input guardrail's classifier runs in parallel with the router and finishes later:
  // updating it must not move the "current position" back up the diagram.
  if (id === "guard_in" && wasLit) {
    if (status === "blocked") state.lastNode = id; // the answer now comes from the guardrail
    return;
  }
  if (state.lastNode && state.lastNode !== id) {
    document.querySelectorAll(".flow .edge.lit").forEach((e) => e.setAttribute("class", "edge used"));
    const edge = document.querySelector(`.flow .edge[data-edge="${state.lastNode}>${id}"]`);
    if (edge) edge.setAttribute("class", "edge lit");
  }
  state.lastNode = id;
}

function setSub(id, text) {
  const sub = document.querySelector(`[data-sub="${id}"]`);
  if (sub && text) sub.textContent = text.length > 30 ? text.slice(0, 29) + "…" : text;
}

/** "gemini/gemini-3.5-flash-lite" → "3.5-flash-lite" (fits a diagram box). */
const shortModel = (m) => String(m || "").split("/").pop().replace(/^gemini-/, "");

/** Put the configured model on every box that uses one, so lite vs flash is visible. */
function labelModels(c) {
  if (c.mode !== "live") {
    Object.assign(NODES.guard_in, { sub: "keyword rules only" });
    Object.assign(NODES.router, { sub: "keyword rules (offline)" });
    Object.assign(NODES.planner, { label: "Rules pick tools", sub: "offline stand-in" });
    Object.assign(NODES.research, { sub: "fixed plan" });
    Object.assign(NODES.llm, { sub: "template (offline)" });
    return;
  }
  const small = shortModel(c.models.small), large = shortModel(c.models.large);
  NODES.guard_in.sub = c.guardrail === "gemini_decisions" ? "rules + decision model"
    : c.guardrail === "llm" ? `rules + ${small}` : "keyword rules";
  NODES.router.sub = small;
  NODES.planner.sub = large;
  NODES.research.sub = `loop · ${large}`;
  NODES.llm.sub = `${large} (news: ${small})`;
  NODES.guard_out.sub = c.guardrail !== "none" ? "sanitize + advice check" : "sanitize";
}

function isLit(id) {
  const g = document.querySelector(`.flow .node[data-node="${id}"]`);
  return g && /running|done|hit|blocked|error/.test(g.getAttribute("class"));
}

function focusNode(id) {
  const card = [...document.querySelectorAll(".step")].reverse().find((s) => s.dataset.node === id);
  if (card) {
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.classList.add("flash");
    setTimeout(() => card.classList.remove("flash"), 900);
  }
}

// ---------------------------------------------------------------------------------------
// Playback queue — makes fast offline runs watchable, keeps live runs in order
// ---------------------------------------------------------------------------------------
function enqueue(type, data) {
  state.queue.push({ type, data });
  if (!state.playing) play();
}

async function play() {
  state.playing = true;
  while (state.queue.length) {
    const ev = state.queue.shift();
    apply(ev);
    const pause = ev.type !== "step" ? 0 : ev.data.status === "running" ? state.speed * 0.5 : state.speed;
    if (pause) await new Promise((r) => setTimeout(r, pause));
  }
  state.playing = false;
}

function apply({ type, data }) {
  if (type === "start") return startTurnView();
  if (type === "step") return renderStep(data);
  if (type === "final") return renderFinal(data);
}

function startTurnView() {
  resetFlow();
  state.stepCount = 0;
  setKids($("#steps"), );
  $("#route-banner").textContent = "Running…";
  setNode("you", "done");
}

const ROUTE_TEXT = {
  portfolio: ["Tools (Tier-1)", "your own numbers come from deterministic tools, never from documents"],
  kb_fact: ["Knowledge base (Tier-2)", "an exact fact is looked up by key"],
  rag: ["RAG (Tier-3)", "the answer comes from searching the filings"],
  news: ["MCP news", "headlines come from an MCP server"],
  research: ["Agent loop", "several sources had to be combined"],
  chat: ["Chat", "nothing specific to look up"],
  blocked: ["Blocked by guardrail", "investment-advice requests are refused before any model runs"],
};

function renderStep(s) {
  // Some answers are written inside the tool loop; light the writer node so the path is whole.
  if (s.node === "guard_out" && !isLit("llm")) setNode("llm", "done");
  // The planner's tool results go back to it (the loop), not straight on.
  if (s.node === "planner" && state.lastNode === "tools") {
    const e = document.querySelector('.flow .edge[data-edge="tools>planner"]');
    if (e) e.setAttribute("class", "edge lit");
  }
  setNode(s.node, s.status);
  if (s.node === "router" && s.data && s.data.route) {
    setSub("router", `${s.model ? shortModel(s.model) : "rules"} → ${s.data.route}`);
    const [name, why] = ROUTE_TEXT[s.data.route] || [s.data.route, ""];
    setKids($("#route-banner"), "Path chosen: ", el("b", {}, name), ` — ${why}.`);
  }
  if (s.node === "llm" && s.system) setSub("llm", s.model ? shortModel(s.model) : "template");
  if (s.node === "planner" && s.model) setSub("planner", shortModel(s.model));
  if (s.node === "cache" && s.status === "hit") setSub("cache", "hit!");

  let card = document.getElementById(`step-${s.id}`);
  if (!card) {
    state.stepCount += 1;
    card = el("li", { id: `step-${s.id}`, class: "step", "data-node": s.node });
    card.dataset.n = state.stepCount;
    $("#steps").appendChild(card);
  }
  card.className = `step s-${s.status}`;
  const head = el("div", { class: "step-head" },
    el("span", { class: "step-n" }, `${card.dataset.n}.`),
    el("span", { class: "step-title" }, s.title),
    el("span", { class: `status ${s.status}` }, s.status),
    s.status !== "running" ? el("span", { class: "ms" }, `${s.duration_ms} ms`) : null,
  );
  const logs = el("ul", { class: "logs" },
    s.logs.map((l) => el("li", { class: l.startsWith("SELECT") ? "code" : "" }, l)));
  const concepts = el("div", { class: "concepts" },
    s.concepts.map((c) => el("button", {
      type: "button", class: "concept", title: c.summary, onclick: () => openConcept(c),
    }, c.title)));
  setKids(card, head, s.system ? el("div", { class: "system" }, s.system) : null, logs,
    s.concepts.length ? concepts : null, renderStepData(s));
  const box = $("#steps");
  box.scrollTop = box.scrollHeight; // follow the newest step (direct set: smooth scrolls cancel each other)
}

function renderStepData(s) {
  const d = s.data || {};
  const blocks = [];
  if (d.bm25 || d.fused) {
    const col = (title, rows) => el("div", {}, el("h4", {}, title),
      rows.length ? rows.slice(0, 5).map((r, i) => el("div", { class: "rank", title: r.snippet },
        el("span", { class: "r" }, `#${i + 1}`), el("span", { class: "s" }, String(r.score)),
        r.citation)) : el("div", { class: "rank" }, "no matches"));
    blocks.push(el("details", { open: true },
      el("summary", {}, "Compare the rankings (hover a row for its text)"),
      el("div", { class: "rank-grid" },
        col("Keyword (BM25)", d.bm25), col("Vector (meaning)", d.vector), col("Fused (RRF)", d.fused))));
  }
  if (d.top) {
    blocks.push(el("details", {}, el("summary", {}, `Passages kept after rerank (${d.top.length})`),
      el("div", { class: "rank-grid", style: "grid-template-columns:1fr" },
        d.top.map((r, i) => el("div", { class: "rank" }, el("span", { class: "r" }, `#${i + 1}`),
          el("span", { class: "s" }, String(r.score)), el("b", {}, r.citation), el("br"), r.snippet)))));
  }
  if (d.result) blocks.push(jsonBlock("Raw tool result (what the answer is built from)", d.result));
  if (d.facts) blocks.push(jsonBlock("Fact rows returned", d.facts));
  if (d.headlines) blocks.push(jsonBlock("Headlines from the MCP server", d.headlines));
  if (d.code) blocks.push(jsonBlock("Program the model wrote", d.code));
  if (d.llm_calls) {
    blocks.push(el("details", {}, el("summary", {}, `LLM calls (${d.llm_calls.length})`),
      el("table", { class: "mini" },
        el("tr", {}, el("th", {}, "model"), el("th", {}, "in"), el("th", { title: "input tokens served from the prompt cache" }, "cached"), el("th", {}, "out"), el("th", {}, "cost"), el("th", {}, "ms")),
        d.llm_calls.map((c) => el("tr", {}, el("td", {}, c.model), el("td", { class: "num" }, String(c.input_tokens)),
          el("td", { class: "num" }, String(c.cached_tokens || 0)),
          el("td", { class: "num" }, String(c.output_tokens)), el("td", { class: "num" }, "$" + Number(c.cost_usd).toFixed(5)),
          el("td", { class: "num" }, String(c.ms)))))));
  }
  return blocks.length ? el("div", {}, blocks) : null;
}

function jsonBlock(title, value) {
  let text = value;
  if (typeof value === "string") {
    try { text = JSON.stringify(JSON.parse(value), null, 2); } catch { text = value; }
  } else {
    text = JSON.stringify(value, null, 2);
  }
  return el("details", {}, el("summary", {}, title), el("pre", { class: "json" }, text));
}

// ---------------------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------------------
function bubble(cls, ...children) {
  const node = el("div", { class: `msg ${cls}` }, ...children);
  $("#log").appendChild(node);
  $("#log").scrollTop = $("#log").scrollHeight;
  return node;
}

function ask(question) {
  question = question.trim();
  if (!question) return;
  bubble("user", question);
  const thinking = bubble("bot thinking", "Working… watch the right-hand panel.");
  const turn = { events: [], bubble: thinking };
  state.current = turn;
  enqueue("start", {});
  const url = `/chat/stream?session=${encodeURIComponent(state.sid)}&message=${encodeURIComponent(question)}`;
  const es = new EventSource(url);
  const record = (type) => (e) => {
    const data = JSON.parse(e.data);
    turn.events.push({ type, data });
    enqueue(type, data);
  };
  es.addEventListener("step", record("step"));
  es.addEventListener("final", record("final"));
  es.addEventListener("done", () => es.close());
  es.onerror = () => {
    es.close();
    if (!turn.done) {
      thinking.className = "msg bot";
      thinking.textContent = "Something went wrong talking to the server. Is it still running?";
    }
  };
}

function renderFinal(d) {
  const turn = state.current;
  setNode("answer", d.route === "blocked" ? "blocked" : "done");
  if (!turn || turn.replay) return;
  turn.done = true;
  const [routeName] = ROUTE_TEXT[d.route] || [d.route];
  // LLM answers are markdown; offline templates are aligned plain-text columns.
  const isMarkdown = /(\*\*[^*]+\*\*|^#{1,3}\s|^\s*[-*]\s|^\s*\|)/m.test(d.text);
  const mono = !isMarkdown && /\n {2}\S/.test(d.text);
  const pills = [
    el("span", { class: "pill" }, `path: ${routeName}`),
    d.cached ? el("span", { class: "pill" }, "served from cache") : null,
    el("span", { class: "pill" }, `${d.llm_calls} LLM call${d.llm_calls === 1 ? "" : "s"}`),
    d.llm_calls ? el("span", { class: "pill" }, `${d.input_tokens + d.output_tokens} tokens${d.cached_tokens ? ` (${d.cached_tokens} cached)` : ""} · $${Number(d.cost_usd).toFixed(5)}`) : null,
    el("span", { class: "pill" }, `${d.duration_ms} ms on the server`),
    d.mode === "offline" ? el("span", { class: "pill" }, "offline mode") : null,
  ];
  const events = turn.events.slice();
  const show = el("button", { type: "button", class: "link", onclick: () => replay(events) }, "show these steps again");
  turn.bubble.className = `msg bot${mono ? " mono" : ""}`;
  setKids(turn.bubble, 
    isMarkdown ? mdBlock(d.text) : el("div", { class: "answer" }, d.text),
    d.citations && d.citations.length ? el("div", { class: "cites" }, "Sources: " + d.citations.join(" · ")) : null,
    el("div", { class: "meta" }, pills, show),
  );
  $("#log").scrollTop = $("#log").scrollHeight;
  if ($("#speak").checked && window.speechSynthesis) {
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(d.text.replace(/[*#|`_]/g, "")));
  }
}

function replay(events) {
  if (!events || !events.length) return;
  state.current = { events, replay: true };
  enqueue("start", {});
  events.forEach((e) => enqueue(e.type, e.data));
}

// ---------------------------------------------------------------------------------------
// Left panel: scenarios + data
// ---------------------------------------------------------------------------------------
function renderScenarios() {
  const { features, scenarios } = state.catalog;
  const byId = Object.fromEntries(features.map((f) => [f.id, f]));
  const chip = (id, label) => el("button", {
    type: "button", class: `chip${state.filter === id ? " on" : ""}`,
    onclick: () => { state.filter = id; renderScenarios(); },
  }, label);
  setKids($("#feature-filter"), chip("all", "All"), features.map((f) => chip(f.id, f.title)));
  const shown = scenarios.filter((s) => state.filter === "all" || s.feature === state.filter);
  const blurb = state.filter !== "all" ? el("p", { class: "hint" }, byId[state.filter].blurb) : null;
  setKids($("#scenarios"), blurb || "", ...shown.map((s) => el("button", {
    type: "button", class: "scenario", title: "What to watch: " + s.watch, onclick: () => ask(s.question),
  },
  el("span", { class: "q" }, el("span", { class: `badge f-${s.feature}` }, byId[s.feature].title), s.question),
  el("span", { class: "l" }, s.learn),
  s.repeat ? el("span", { class: "l" }, "↻ Click it twice to see the cache hit.") : null,
  s.live_note && state.catalog.mode === "offline" ? el("span", { class: "l live-note" }, "🔑 " + s.live_note) : null)));
}

function renderData() {
  const c = state.catalog;
  const p = c.portfolio;
  $("#sum-portfolio").textContent = `Portfolio · ${p.positions.length} holdings`;
  setKids($("#data-portfolio"), 
    el("p", {}, `Invested ${inr(p.total_cost_basis)} · now ${inr(p.total_market_value)} · `,
      el("span", { class: Number(p.total_unrealized_pnl) >= 0 ? "pos" : "neg" },
        `${inr(p.total_unrealized_pnl)} (${pct(p.total_unrealized_pnl_pct)})`)),
    el("table", { class: "mini" },
      el("tr", {}, el("th", {}, "Stock"), el("th", { class: "num" }, "Qty"), el("th", { class: "num" }, "P&L %")),
      p.positions.map((r) => el("tr", {},
        el("td", {}, r.ticker), el("td", { class: "num" }, String(Number(r.quantity))),
        el("td", { class: `num ${Number(r.unrealized_pnl_pct) >= 0 ? "pos" : "neg"}` }, pct(r.unrealized_pnl_pct))))),
    el("p", { class: "hint" }, `Prices: ${c.quotes}. Ask "What's my P&L?" to see how these numbers are computed.`),
  );
  const wl = c.watchlist;
  $("#sum-watchlist").textContent = `Watchlist · ${wl.tickers.length} stocks`;
  setKids($("#data-watchlist"), el("p", {}, `${wl.name}: ${wl.tickers.join(", ")}`),
    askLink("Any news on my watchlist?"));

  $("#sum-docs").textContent = `Documents (for RAG) · ${c.documents.length}`;
  setKids($("#data-docs"), 
    c.documents.length ? el("p", { class: "hint" }, "Split into chunks and indexed for keyword + vector search.")
      : el("p", { class: "hint" }, "No documents loaded yet. Run the setup script again."),
    ...c.documents.map((d) => el("div", { class: "doc" },
      el("div", { class: "t" }, d.title),
      el("div", { class: "m" }, `${d.ticker} · ${d.doc_type.replace(/_/g, " ")} · ${d.chunks} chunk${d.chunks === 1 ? "" : "s"}${d.contextualized ? " · contextualized" : ""}`),
      askLink(docQuestion(d)))));

  $("#sum-facts").textContent = `Knowledge-base facts · ${c.facts.length}`;
  setKids($("#data-facts"), 
    el("p", { class: "hint" }, c.mode === "live" ? "Extracted from the filings by an LLM, then validated by code."
      : "Curated facts (offline mode). With a key they are extracted from the filings by an LLM."),
    el("table", { class: "mini" }, c.facts.map((f) => el("tr", {},
      el("td", {}, f.ticker), el("td", {}, f.kind.replace(/_/g, " ")),
      el("td", {}, Object.values(f.attributes)[0] + ""), el("td", {}, askLink(factQuestion(f), "ask")))))
  );

  $("#sum-tools").textContent = `Tools the AI can call · ${c.tools.length}`;
  setKids($("#data-tools"), ...c.tools.map((t) => el("div", { class: `doc${t.chat_can_use ? "" : " locked"}` },
    el("div", { class: "t" }, `${t.chat_can_use ? "" : "🔒 "}${t.name}()`),
    el("div", { class: "m" }, `${t.system} · scope ${t.scope}`),
    el("div", { class: "m" }, t.chat_can_use ? t.description
      : "Not visible to chat: needs a write scope, and even then only queues an order for human approval."))));
}

function askLink(question, label) {
  return el("button", { type: "button", class: "link", onclick: () => ask(question) }, label || `Ask: "${question}"`);
}

function docQuestion(d) {
  const t = d.ticker;
  return {
    concall_transcript: `What did ${t} management say about guidance?`,
    agm_notice: `What is on the agenda of the ${t} AGM?`,
    voting_results: `What was decided at the ${t} AGM?`,
    annual_report: `What risks does ${t} mention?`,
  }[d.doc_type] || `What does the ${t} filing say?`;
}

function factQuestion(f) {
  return {
    agm_date: `When is the ${f.ticker} AGM?`,
    dividend: `What dividend did ${f.ticker} declare?`,
    record_date: `What is the record date for the ${f.ticker} dividend?`,
  }[f.kind] || `What is the ${f.kind.replace(/_/g, " ")} for ${f.ticker}?`;
}

function renderMode() {
  const c = state.catalog;
  const badge = $("#mode");
  if (c.mode === "live") {
    badge.className = "mode live";
    badge.textContent = `Live LLM · ${c.models.large.split("/").pop()}`;
    badge.title = `Router and summaries use ${c.models.small}; answers use ${c.models.large}.`;
  } else {
    badge.className = "mode offline";
    badge.textContent = "Offline mode · no API key";
    badge.title = "No LLM key is set, so each LLM step is replaced by a clearly labelled stand-in " +
      "(keyword router, templates, quoted passages). Everything else is real. Add GOOGLE_API_KEY " +
      "to .env and restart to go live.";
  }
  $("#tour-mode").textContent = c.mode === "live"
    ? "You're in live mode: real LLM calls, with tokens and cost shown on each step."
    : "You're in offline mode (no API key). Steps that would call an LLM use labelled stand-ins, " +
      "so you can still see every other system working. Add a free Gemini key to see the LLM steps.";
}

// ---------------------------------------------------------------------------------------
// Concept drawer: renders our own docs/concepts markdown (escaped first, then formatted)
// ---------------------------------------------------------------------------------------
async function openConcept(c) {
  $("#drawer-title").textContent = c.title;
  $("#drawer-summary").textContent = c.summary;
  $("#drawer-body").textContent = "Loading…";
  $("#drawer").hidden = false;
  try {
    const res = await fetch(`/v1/demo/concepts/${encodeURIComponent(c.doc)}`);
    $("#drawer-body").innerHTML = res.ok ? markdown(await res.text()) : "Doc not found.";
  } catch {
    $("#drawer-body").textContent = "Couldn't load the doc.";
  }
}

/** Render markdown safely: markdown() escapes all HTML before adding its own tags. */
function mdBlock(text) {
  const div = el("div", { class: "answer md" });
  div.innerHTML = markdown(text);
  return div;
}

function markdown(src) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?![*\w])/g, "$1<i>$2</i>")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
  const out = [];
  let list = null, table = null, fence = null;
  const close = () => {
    if (list) { out.push(`<${list.tag}>${list.items.join("")}</${list.tag}>`); list = null; }
    if (table) { out.push(`<table>${table.join("")}</table>`); table = null; }
  };
  for (const line of src.split("\n")) {
    if (fence !== null) {
      if (line.startsWith("```")) { out.push(`<pre>${esc(fence.join("\n"))}</pre>`); fence = null; }
      else fence.push(line);
      continue;
    }
    if (line.startsWith("```")) { close(); fence = []; continue; }
    const h = line.match(/^(#{1,3})\s+(.*)/);
    if (h) { close(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); continue; }
    if (/^\s*\|/.test(line)) {
      if (/^\s*\|[\s:|-]+\|\s*$/.test(line)) continue;
      if (list) close();
      table = table || [];
      const cells = line.trim().replace(/^\||\|$/g, "").split("|").map((c) => `<td>${inline(c.trim())}</td>`);
      table.push(`<tr>${cells.join("")}</tr>`);
      continue;
    }
    const li = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
    if (li) {
      if (table) close();
      const tag = /^\s*\d+\./.test(line) ? "ol" : "ul";
      if (!list || list.tag !== tag) { close(); list = { tag, items: [] }; }
      list.items.push(`<li>${inline(li[1])}</li>`);
      continue;
    }
    close();
    if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  close();
  if (fence) out.push(`<pre>${esc(fence.join("\n"))}</pre>`);
  return out.join("\n");
}

// ---------------------------------------------------------------------------------------
// Voice (F7): browser speech-to-text fills the box and asks
// ---------------------------------------------------------------------------------------
function startVoice() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { alert("Speech recognition isn't supported in this browser. Try Chrome or Edge."); return; }
  const rec = new SR();
  rec.lang = "en-IN";
  rec.interimResults = false;
  $("#mic").textContent = "🔴";
  rec.onresult = (ev) => ask(ev.results[0][0].transcript);
  rec.onend = () => { $("#mic").textContent = "🎤"; };
  rec.start();
}

// ---------------------------------------------------------------------------------------
// Wiring
// ---------------------------------------------------------------------------------------
async function init() {
  $("#ask").addEventListener("submit", (e) => { e.preventDefault(); ask($("#input").value); $("#input").value = ""; });
  $("#mic").addEventListener("click", startVoice);
  $("#replay").addEventListener("click", () => state.current && replay(state.current.events));
  document.querySelectorAll(".speed [data-speed]").forEach((b) => b.addEventListener("click", () => {
    state.speed = Number(b.dataset.speed);
    document.querySelectorAll(".speed [data-speed]").forEach((x) => x.classList.toggle("on", x === b));
  }));
  $("#drawer-close").addEventListener("click", () => { $("#drawer").hidden = true; });
  $("#drawer").addEventListener("click", (e) => { if (e.target.id === "drawer") $("#drawer").hidden = true; });
  $("#tour-btn").addEventListener("click", () => { $("#tour").hidden = false; });
  $("#tour-close").addEventListener("click", () => { $("#tour").hidden = true; localStorage.setItem("pp_toured", "1"); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { $("#drawer").hidden = true; $("#tour").hidden = true; } });
  $("#reset-btn").addEventListener("click", async () => {
    await fetch("/v1/demo/cache/clear", { method: "POST" });
    state.sid = newSession();
    location.reload();
  });

  try {
    const res = await fetch("/v1/demo/catalog");
    if (!res.ok) throw new Error(String(res.status));
    state.catalog = await res.json();
  } catch (err) {
    drawFlow();
    setKids($("#scenarios"), el("p", { class: "hint" },
      "Couldn't load the demo data. Is the database running? Try: docker compose up -d"));
    return;
  }
  labelModels(state.catalog);
  drawFlow();
  renderMode();
  renderScenarios();
  renderData();
  if (!localStorage.getItem("pp_toured")) $("#tour").hidden = false;
}

init();
