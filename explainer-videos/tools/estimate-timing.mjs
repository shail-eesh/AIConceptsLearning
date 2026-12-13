// Write an ESTIMATED src/episodes/<ep>/timing.json from narration length, for episodes
// whose audio hasn't been recorded yet (e.g. in cloud sessions without the TTS connector).
// Adam (AI Awaaz v2, speed 1.0) speaks ~15.6 characters per second.
// After real narration is recorded, `node tools/measure.mjs <ep>` overwrites this file.
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
const ep = process.argv[2];
const script = JSON.parse(readFileSync(`episodes/${ep}/script.json`, 'utf8'));
const timing = {};
for (const s of script.scenes) for (const b of s.beats) timing[b.id] = Math.round((b.text.length / 15.6 + 0.4) * 100) / 100;
mkdirSync(`src/episodes/${ep}`, {recursive: true});
writeFileSync(`src/episodes/${ep}/timing.json`, JSON.stringify(timing, null, 2) + '\n');
const total = Object.values(timing).reduce((a, b) => a + b, 0);
console.log(`ESTIMATED ${Object.keys(timing).length} beats, ~${(total / 60).toFixed(1)} min of narration`);
