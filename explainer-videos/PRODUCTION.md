# Production guide — how to make an episode

Read this, `README.md` and `EPISODES.md`, then **study EP01 as the reference**:
`episodes/ep01/script.json`, `src/episodes/ep01/scenes.tsx`, `episodes/ep01/youtube.md`,
`episodes/ep01/quiz-answers.md`. Match its quality, tone and structure.

The Remotion agent skill is installed in `.claude/skills/` (start at `remotion-best-practices`).

## Deliverables per episode (`NN` = two digits)

| File | What |
|---|---|
| `episodes/epNN/script.json` | narration, split into scenes → beats (same schema as EP01) |
| `src/episodes/epNN/scenes.tsx` | one React component per scene, keyed by scene id |
| `src/episodes/epNN/index.tsx` | `export const episode: EpisodeEntry` (copy EP01's; id `EPNN-ShortName`) |
| `src/episodes/epNN/timing.json` | `node tools/estimate-timing.mjs epNN` (laptop replaces with real durations) |
| `episodes/epNN/youtube.md` | title, alternates, description with chapters (`node tools/chapters.mjs epNN`), tags, pinned quiz comment |
| `episodes/epNN/quiz-answers.md` | full answers to the 3 quiz questions + interview angle + file pointers |

Do **not** create audio, MP4s or `audio-manifest.tsv`; the laptop does that (needs the AI Awaaz connector).
Do **not** edit anything in `src/lib/`, `src/Root.tsx`, `tools/` or another episode's folder. If you need a
reusable component, put it in your own episode folder (e.g. `src/episodes/epNN/parts.tsx`). Episodes are
auto-discovered, so you never touch a shared file.

## Teaching standard (non-negotiable)

Every episode is a deep, hand-holding lesson that teaches the *general* concept, not just this repo:
1. **Hook** (≤ 40 s): a concrete failure or question that makes the concept matter.
2. **The concept from first principles**: what it is and the problem it solves, assuming a smart
   developer who has never met it. Use analogies.
3. **Diagram(s)** built up step by step, synced to narration.
4. **The real code** from this repo (copy actual snippets; trim with `…`, never invent APIs). Walk
   through it with line focus. Mention file paths.
5. **Every decision:** why this approach → what we gained → the trade-off we accepted → each
   rejected alternative and *why it lost*. Use the ADRs and the concept doc's alternatives and
   interview Q&A sections. This is the most important part.
6. **Pitfalls / how it breaks in production**, when relevant.
7. **Recap** (3–5 points) → **"Pause & test yourself"** with exactly **3 quiz questions** → **teaser** for the next episode (from EPISODES.md).

Facts must be verifiable in the repo (code, ADRs, `docs/`). Don't claim measurements the repo doesn't contain.
Synthetic data only; never present anything as investment advice.

## Script rules (`script.json`)

- Schema: `{episode, id: "epNN", title, subtitle, voice: "AIA-AZKQ-CTDF-22GR", scenes: [{id, chapter, beats: [{id, text}]}]}`.
  Scene ids are short slugs; beat ids are `<sceneId>-<n>`; chapters are short (they become YouTube chapters and the on-screen tag).
- Length: **15–22 minutes**, i.e. ~14,000–20,000 narration characters (Adam speaks ~15.6 chars/s). Typically 12–16 scenes, 60–90 beats.
- One beat = one idea = one visual change. Beats are **80–350 characters**. Split longer thoughts.
- Write for the ear, in a warm, precise professor's voice: short sentences, signposting ("Here's the key idea."), no bullet-speak.
- Spell out anything a TTS engine could misread: "P and L", "dot NET", "ADR zero zero eight",
  "two point five", "pgvector" is fine, "JSON" is fine, "e.g." becomes "for example", no symbols like `→ ≥ ×`, no code in narration.
- Rupee amounts: "two thousand four hundred and fifty rupees". Percentages: "seventeen point nine eight percent".

## Scene rules (`scenes.tsx`)

- Use the kit: `useBeat`, `useBeatIndex`, `useEnter`, `Reveal` (`at`/`frac`), `Phase` (`from`/`to` beat windows),
  `Node` + `Arrow` (diagrams), `Code` (with `focus` per beat), `Panel`, `Chip`, `Stamp`, `Typed`, `Title`, `Body`.
- Colour carries meaning, consistently: amber = LLM / probabilistic, green = deterministic code / chosen,
  purple = retrieval / RAG, teal = async / events, blue = infrastructure / flow, red = danger / rejected, pink = user-facing.
- Something must change on screen at least every ~8 seconds. Animate *what the narration is saying right now*.
- 1920×1080 safe area: content between y = 120 and y = 1000, x = 100 to 1820. Headline ≥ 60 px, body ≥ 28 px, code ≥ 22 px.
- A nested `Phase` is absolutely positioned. Give its parent `position: 'relative'` and an explicit height (EP01 bug #1).
- No CSS transitions or animations: everything is driven by the frame (`interpolate` / kit helpers).
- Hooks must not be called conditionally.

## Quality gate (run before you commit)

```bash
npm ci
node tools/estimate-timing.mjs epNN
npx tsc --noEmit
npx remotion bundle --out-dir /tmp/bundle
node tools/frames.mjs epNN <beatId>@0.9 …      # pick one late beat per scene
npx remotion still /tmp/bundle EPNN-Name /tmp/sNNNN.jpg --frame=NNNN --scale=0.5
```

Render **one still per scene** and **look at every one**. Fix any overlap, overflow, clipped text, empty
half-screens or unreadable code before committing. (EP01 needed two rounds of exactly this.)

## Handoff

Commit only your episode folders (plus the EPISODES.md status cell for your episodes: 📝) on your
own branch `episodes/<batch>-epNN-epMM`, push it, and report the branch name and per-episode
estimated durations. The laptop merges, records narration, measures real timing, regenerates the
chapter timestamps in `youtube.md`, renders, and marks the episode ✅.
