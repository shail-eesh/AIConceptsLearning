// Print YouTube chapter timestamps for an episode, from its script + timing.json.
// Paste the output into the "Chapters" block of episodes/<ep>/youtube.md.
import {readFileSync} from 'node:fs';
const ep = process.argv[2];
const script = JSON.parse(readFileSync(`episodes/${ep}/script.json`, 'utf8'));
const timing = JSON.parse(readFileSync(`src/episodes/${ep}/timing.json`, 'utf8'));
const T = 15, LEAD = T + 6, GAP = 9, TAIL = 30, FPS = 30;
let g = 0;
const fmt = (f) => { const s = Math.floor(f / FPS); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
script.scenes.forEach((s, i) => {
  console.log(`${i === 0 ? '0:00' : fmt(g + T)} ${s.chapter}`);
  let t = LEAD;
  for (const b of s.beats) t += Math.ceil(timing[b.id] * FPS) + GAP;
  g += t - GAP + TAIL - T;
});
