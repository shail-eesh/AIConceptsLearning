// Generic episode shell: animated background, scene sequencing with transitions,
// per-beat narration audio, and the persistent chrome (chapter tag + progress bar).
import React from 'react';
import {AbsoluteFill, Sequence, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {Audio} from '@remotion/media';
import {TransitionSeries, linearTiming} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {slide} from '@remotion/transitions/slide';
import {C, FONT, MONO} from './theme';
import {BeatProvider} from './kit';
import {TRANSITION, type Script, buildTimeline} from './timeline';

export type SceneMap = Record<string, React.FC>;

const Background: React.FC = () => {
  const frame = useCurrentFrame();
  const drift = (frame / 6) % 80;
  return (
    <AbsoluteFill style={{background: `radial-gradient(1400px 900px at 20% 10%, ${C.bg2} 0%, ${C.bg} 60%)`}}>
      <AbsoluteFill
        style={{
          backgroundImage: `linear-gradient(${C.border}22 1px, transparent 1px), linear-gradient(90deg, ${C.border}22 1px, transparent 1px)`,
          backgroundSize: '80px 80px',
          backgroundPosition: `${drift}px ${drift}px`,
          maskImage: 'radial-gradient(ellipse at center, black 30%, transparent 80%)',
        }}
      />
    </AbsoluteFill>
  );
};

const Chrome: React.FC<{chapters: {chapter: string; start: number}[]; total: number; episode: number}> = ({chapters, total, episode}) => {
  const frame = useCurrentFrame();
  let current = chapters[0];
  for (const c of chapters) if (frame >= c.start + TRANSITION) current = c;
  const tagIn = interpolate(frame - current.start - TRANSITION, [0, 15], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <div style={{position: 'absolute', top: 40, left: 80, display: 'flex', alignItems: 'center', gap: 16, opacity: tagIn}}>
        <div style={{width: 10, height: 34, borderRadius: 5, background: C.amber}} />
        <div style={{fontFamily: FONT, fontWeight: 700, fontSize: 28, color: C.text, letterSpacing: 0.5}}>{current.chapter}</div>
      </div>
      <div style={{position: 'absolute', top: 44, right: 80, fontFamily: MONO, fontSize: 24, color: C.muted}}>
        PortfolioPilot · EP {String(episode).padStart(2, '0')}
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, bottom: 0, height: 8, background: `${C.border}66`}}>
        <div style={{height: '100%', width: `${(frame / total) * 100}%`, background: `linear-gradient(90deg, ${C.blue}, ${C.teal})`}} />
        {chapters.slice(1).map((c) => (
          <div key={c.start} style={{position: 'absolute', top: 0, bottom: 0, left: `${(c.start / total) * 100}%`, width: 3, background: C.bg}} />
        ))}
      </div>
    </AbsoluteFill>
  );
};

export const Episode: React.FC<{script: Script; timing: Record<string, number>; scenes: SceneMap}> = ({script, timing, scenes}) => {
  const {scenes: timed, total} = buildTimeline(script, timing);
  const presentations = [fade(), slide({direction: 'from-right'}), fade(), slide({direction: 'from-bottom'})];
  return (
    <AbsoluteFill style={{background: C.bg}}>
      <Background />
      <TransitionSeries>
        {timed.flatMap((s, i) => {
          const SceneComp = scenes[s.id];
          const seq = (
            <TransitionSeries.Sequence key={s.id} name={s.id} durationInFrames={s.duration}>
              <BeatProvider value={s.beats}>
                <AbsoluteFill>{SceneComp ? <SceneComp /> : null}</AbsoluteFill>
              </BeatProvider>
              {s.beats.map((b) => (
                <Sequence key={b.id} name={b.id} from={b.start} durationInFrames={b.dur + 2} layout="none">
                  <Audio src={staticFile(`${script.id}/audio/${b.id}.mp3`)} />
                </Sequence>
              ))}
            </TransitionSeries.Sequence>
          );
          if (i === timed.length - 1) return [seq];
          return [
            seq,
            <TransitionSeries.Transition
              key={`${s.id}-t`}
              presentation={presentations[i % presentations.length]}
              timing={linearTiming({durationInFrames: TRANSITION})}
            />,
          ];
        })}
      </TransitionSeries>
      <Chrome chapters={timed.map((s) => ({chapter: s.chapter, start: s.start}))} total={total} episode={script.episode} />
    </AbsoluteFill>
  );
};

export const episodeDuration = (script: Script, timing: Record<string, number>) => buildTimeline(script, timing).total;
