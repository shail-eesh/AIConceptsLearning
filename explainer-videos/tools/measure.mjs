// Measure every narration clip of an episode and write src/episodes/<ep>/timing.json.
// The video's scene and beat timing is derived from these real durations, so
// re-recording one line automatically re-times the whole episode.
import {execFileSync} from 'node:child_process';
import {readFileSync, writeFileSync, existsSync} from 'node:fs';

const ep = process.argv[2];
const script = JSON.parse(readFileSync(`episodes/${ep}/script.json`, 'utf8'));
const timing = {};
const missing = [];
for (const scene of script.scenes) {
  for (const beat of scene.beats) {
    const file = `public/${ep}/audio/${beat.id}.mp3`;
    if (!existsSync(file)) { missing.push(beat.id); continue; }
    const out = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', file]).toString().trim();
    timing[beat.id] = Number(out);
  }
}
if (missing.length) { console.error('Missing audio:', missing.join(', ')); process.exit(1); }
writeFileSync(`src/episodes/${ep}/timing.json`, JSON.stringify(timing, null, 2) + '\n');
const total = Object.values(timing).reduce((a, b) => a + b, 0);
console.log(`${Object.keys(timing).length} clips, ${(total / 60).toFixed(1)} min of narration`);
