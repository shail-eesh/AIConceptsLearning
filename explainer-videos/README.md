# PortfolioPilot — explainer video series

Animated, narrated explainer episodes for this repository, built with
[Remotion](https://www.remotion.dev) (videos as React code). Narration voice:
AI Awaaz **"Adam – Articulate engineering professor"** (`AIA-AZKQ-CTDF-22GR`, model v2, en-US).

## How an episode is made

```
episodes/epNN/script.json      ← source of truth: scenes → beats (one narration line each)
        │  (TTS per beat, AI Awaaz)
        ▼
episodes/epNN/audio-ids.tsv        beat id · AI Awaaz history id (committed)
episodes/epNN/audio-manifest.tsv   + signed download URL (local only, gitignored)
public/epNN/audio/<beat>.mp3       (gitignored; tools/fetch-audio.sh epNN downloads them)
        │  node tools/measure.mjs epNN
        ▼
src/episodes/epNN/timing.json  real clip durations → frame-accurate scene/beat timing
src/episodes/epNN/scenes.tsx   one React component per scene; visuals keyed to beat indexes
        │  npx remotion render EPNN-… episodes/epNN/EPNN-Title.mp4
        ▼
episodes/epNN/   ← everything for one video lives here:
   script.json · audio-manifest.tsv · youtube.md · quiz-answers.md · EPNN-Title.mp4 (gitignored)
```

See **EPISODES.md** for the full episode plan and **PRODUCTION.md** for the authoring rules.

Why one audio clip per beat: animations start exactly when Adam starts the
sentence that introduces them, and any single line can be re-recorded without
touching the rest — `measure.mjs` re-times the whole episode automatically.

## Split of work (hybrid)

| Step | Where |
|---|---|
| `script.json` + `scenes.tsx` (research, writing, diagrams, code snippets) | anywhere, incl. cloud sessions |
| TTS (needs the AI Awaaz connector) + `measure.mjs` + render | this laptop |

## Shared building blocks (`src/lib`)

- `timeline.ts` — script + durations → frames (lead-in, beat gaps, tail, transitions)
- `Episode.tsx` — background, transitions, per-beat `<Audio>`, chapter tag + progress bar
- `kit.tsx` — `useBeat`, `Reveal`, `Phase`, `Node`, `Arrow`, `Code` (line focus), `Chip`, `Stamp`, `Typed`
- `theme.ts` — palette with fixed meaning (amber = LLM, green = deterministic code, purple = RAG, teal = async, red = rejected/danger)

## Commands

```bash
npm i
npx remotion studio                       # live preview
node tools/measure.mjs ep01               # after (re)recording narration
node tools/frames.mjs ep01 arch-9@0.9     # global frame for a beat (for stills)
npx remotion render EP01-BigPicture episodes/ep01/EP01-The-Big-Picture.mp4
node tools/estimate-timing.mjs ep02          # timing before narration exists
node tools/chapters.mjs ep01                  # YouTube chapter timestamps
```

Remotion is free for individuals and companies of up to 3 people; larger
companies need a license (https://www.remotion.dev/docs/license).
