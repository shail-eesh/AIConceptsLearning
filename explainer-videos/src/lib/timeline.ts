// Turns script.json + measured audio durations into frame-accurate timing.
// Every scene: a lead-in (covers the incoming transition), its beats back to back
// with a small breathing gap, then a tail (covers the outgoing transition).
import {FPS} from './theme';

export type Beat = {id: string; text: string};
export type SceneDef = {id: string; chapter: string; beats: Beat[]};
export type Script = {id: string; episode: number; title: string; subtitle: string; scenes: SceneDef[]};

export const TRANSITION = 15; // frames
const LEAD = TRANSITION + 6;
const GAP = 9;
const TAIL = 30;

export type TimedBeat = Beat & {start: number; dur: number};
export type TimedScene = {id: string; chapter: string; beats: TimedBeat[]; duration: number; start: number};

export const buildTimeline = (script: Script, timing: Record<string, number>) => {
  let globalStart = 0;
  const scenes: TimedScene[] = script.scenes.map((s) => {
    let t = LEAD;
    const beats = s.beats.map((b) => {
      const dur = Math.ceil((timing[b.id] ?? 3) * FPS);
      const tb = {...b, start: t, dur};
      t += dur + GAP;
      return tb;
    });
    const duration = t - GAP + TAIL;
    const scene = {id: s.id, chapter: s.chapter, beats, duration, start: globalStart};
    globalStart += duration - TRANSITION;
    return scene;
  });
  const total = globalStart + TRANSITION;
  return {scenes, total};
};
