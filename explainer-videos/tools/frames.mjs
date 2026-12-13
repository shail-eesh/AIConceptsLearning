// Print the global frame at a fraction through a given beat, for spot-check stills.
import {readFileSync} from 'node:fs';
const [ep, ...picks] = process.argv.slice(2);
const script = JSON.parse(readFileSync(`episodes/${ep}/script.json`, 'utf8'));
const timing = JSON.parse(readFileSync(`src/episodes/${ep}/timing.json`, 'utf8'));
const T = 15, LEAD = T + 6, GAP = 9, TAIL = 30, FPS = 30;
let g = 0; const at = {};
for (const s of script.scenes) {
  let t = LEAD;
  for (const b of s.beats) { const d = Math.ceil(timing[b.id] * FPS); at[b.id] = {start: g + t, dur: d}; t += d + GAP; }
  g += t - GAP + TAIL - T;
}
console.log('total', g + T, 'frames =', ((g + T) / FPS / 60).toFixed(2), 'min');
for (const p of picks) { const [id, f] = p.split('@'); const b = at[id]; console.log(id, Math.round(b.start + b.dur * Number(f ?? 0.9))); }
