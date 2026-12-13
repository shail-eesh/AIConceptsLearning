// Reusable building blocks for every episode: beat-synced reveals, panels,
// diagram boxes and arrows, code blocks, chips. Scenes compose these.
import React, {createContext, useContext} from 'react';
import {AbsoluteFill, Easing, interpolate, useCurrentFrame} from 'remotion';
import {Highlight, themes} from 'prism-react-renderer';
import {C, FONT, MONO} from './theme';
import type {TimedBeat} from './timeline';

// ---------- beat context ----------
const BeatCtx = createContext<TimedBeat[]>([]);
export const BeatProvider = BeatCtx.Provider;

/** Frames since beat `i` started (negative before it starts) and the beat's length. */
export const useBeat = (i: number) => {
  const beats = useContext(BeatCtx);
  const frame = useCurrentFrame();
  const b = beats[Math.min(i, beats.length - 1)];
  return {f: frame - b.start, dur: b.dur, active: frame >= b.start};
};

/** Index of the beat currently being narrated (or the last one started). */
export const useBeatIndex = () => {
  const beats = useContext(BeatCtx);
  const frame = useCurrentFrame();
  let idx = 0;
  beats.forEach((b, i) => {
    if (frame >= b.start - 6) idx = i;
  });
  return idx;
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const ease = Easing.bezier(0.16, 1, 0.3, 1);

/** 0→1 entrance progress, `delay` frames after beat `at` starts. Fraction delays: pass `frac`. */
export const useEnter = (at: number, delay = 0, dur = 18, frac?: number) => {
  const b = useBeat(at);
  const d = frac !== undefined ? Math.round(b.dur * frac) : delay;
  return interpolate(b.f - d, [0, dur], [0, 1], {...clamp, easing: ease});
};

export const Reveal: React.FC<{
  at: number;
  delay?: number;
  frac?: number;
  from?: 'up' | 'down' | 'left' | 'right' | 'scale' | 'none';
  style?: React.CSSProperties;
  children: React.ReactNode;
  until?: number; // fade out when this beat starts
}> = ({at, delay = 0, frac, from = 'up', style, children, until}) => {
  const p = useEnter(at, delay, 18, frac);
  const out = useEnterOrZero(until);
  const dist = 40 * (1 - p);
  const translate =
    from === 'up' ? `0px ${dist}px` : from === 'down' ? `0px ${-dist}px` : from === 'left' ? `${-dist}px 0px` : from === 'right' ? `${dist}px 0px` : '0px 0px';
  return (
    <div
      style={{
        opacity: p * (1 - out),
        translate,
        scale: from === 'scale' ? String(0.85 + 0.15 * p) : undefined,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

const useEnterOrZero = (at?: number) => {
  const beats = useContext(BeatCtx);
  const frame = useCurrentFrame();
  if (at === undefined) return 0;
  const b = beats[Math.min(at, beats.length - 1)];
  return interpolate(frame - b.start, [0, 12], [0, 1], clamp);
};

/** Visible from beat `from` up to (not including) beat `to`; crossfades. */
export const Phase: React.FC<{from: number; to?: number; children: React.ReactNode; style?: React.CSSProperties}> = ({from, to, children, style}) => {
  const pin = useEnter(from, 0, 14);
  const pout = useEnterOrZero(to);
  const o = pin * (1 - pout);
  if (o <= 0.001) return null;
  return <AbsoluteFill style={{opacity: o, ...style}}>{children}</AbsoluteFill>;
};

// ---------- layout atoms ----------
export const Title: React.FC<{children: React.ReactNode; size?: number; color?: string; style?: React.CSSProperties}> = ({children, size = 72, color = C.text, style}) => (
  <div style={{fontFamily: FONT, fontWeight: 800, fontSize: size, color, letterSpacing: -1.5, lineHeight: 1.08, ...style}}>{children}</div>
);

export const Body: React.FC<{children: React.ReactNode; size?: number; color?: string; style?: React.CSSProperties}> = ({children, size = 40, color = C.muted, style}) => (
  <div style={{fontFamily: FONT, fontWeight: 500, fontSize: size, color, lineHeight: 1.35, ...style}}>{children}</div>
);

export const Panel: React.FC<{children: React.ReactNode; style?: React.CSSProperties; accent?: string; glow?: number}> = ({children, style, accent = C.border, glow = 0}) => (
  <div
    style={{
      background: `linear-gradient(180deg, ${C.panel2} 0%, ${C.panel} 100%)`,
      border: `2px solid ${accent}`,
      borderRadius: 22,
      padding: 28,
      boxShadow: glow > 0 ? `0 0 ${40 * glow}px ${accent}66, 0 10px 40px #0008` : '0 10px 40px #0008',
      fontFamily: FONT,
      color: C.text,
      ...style,
    }}
  >
    {children}
  </div>
);

export const Chip: React.FC<{children: React.ReactNode; color?: string; style?: React.CSSProperties; mono?: boolean}> = ({children, color = C.blue, style, mono}) => (
  <span
    style={{
      display: 'inline-block',
      padding: '8px 18px',
      borderRadius: 999,
      background: `${color}22`,
      border: `2px solid ${color}88`,
      color,
      fontFamily: mono ? MONO : FONT,
      fontWeight: 600,
      fontSize: 28,
      ...style,
    }}
  >
    {children}
  </span>
);

/** A diagram node, absolutely positioned. `on` = has appeared, `hot` = currently discussed. */
export const Node: React.FC<{
  x: number; y: number; w: number; h: number;
  title: string; sub?: string; color?: string;
  at: number; hotFrom?: number; hotTo?: number; size?: number;
}> = ({x, y, w, h, title, sub, color = C.blue, at, hotFrom, hotTo, size = 30}) => {
  const p = useEnter(at);
  const idx = useBeatIndex();
  const hot = hotFrom !== undefined && idx >= hotFrom && (hotTo === undefined || idx < hotTo);
  const frame = useCurrentFrame();
  const pulse = hot ? 0.6 + 0.4 * Math.sin(frame / 8) : 0;
  return (
    <div
      style={{
        position: 'absolute', left: x, top: y, width: w, height: h,
        opacity: p, scale: String(0.9 + 0.1 * p),
        background: `linear-gradient(180deg, ${color}26, ${color}10)`,
        border: `2.5px solid ${hot ? color : `${color}99`}`,
        borderRadius: 18,
        boxShadow: hot ? `0 0 ${30 + 25 * pulse}px ${color}88` : '0 8px 30px #0007',
        display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center',
        textAlign: 'center', fontFamily: FONT, padding: 10, boxSizing: 'border-box',
      }}
    >
      <div style={{fontWeight: 700, fontSize: size, color: C.text, lineHeight: 1.1}}>{title}</div>
      {sub ? <div style={{fontWeight: 500, fontSize: size * 0.62, color: C.muted, marginTop: 6, lineHeight: 1.2}}>{sub}</div> : null}
    </div>
  );
};

/** Animated arrow that draws itself from (x1,y1) to (x2,y2) starting at beat `at`. */
export const Arrow: React.FC<{x1: number; y1: number; x2: number; y2: number; at: number; delay?: number; color?: string; dashed?: boolean; width?: number}> = ({
  x1, y1, x2, y2, at, delay = 6, color = C.muted, dashed, width = 4,
}) => {
  const p = useEnter(at, delay, 20);
  const frame = useCurrentFrame();
  const len = Math.hypot(x2 - x1, y2 - y1);
  const ang = Math.atan2(y2 - y1, x2 - x1);
  const hx = x1 + (x2 - x1) * p;
  const hy = y1 + (y2 - y1) * p;
  const head = 16;
  if (p <= 0) return null;
  return (
    <svg style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', pointerEvents: 'none'}} width={1} height={1}>
      <line
        x1={x1} y1={y1} x2={hx} y2={hy} stroke={color} strokeWidth={width} strokeLinecap="round"
        strokeDasharray={dashed ? '10 10' : undefined}
        strokeDashoffset={dashed ? -frame : undefined}
      />
      {p > 0.95 && len > 30 ? (
        <polygon
          points={`${x2},${y2} ${x2 - head * Math.cos(ang - 0.45)},${y2 - head * Math.sin(ang - 0.45)} ${x2 - head * Math.cos(ang + 0.45)},${y2 - head * Math.sin(ang + 0.45)}`}
          fill={color}
        />
      ) : null}
    </svg>
  );
};

// ---------- code ----------
/** Syntax-highlighted code; lines in `focus` (1-based) stay bright, others dim, once `focusAt` starts. */
export const Code: React.FC<{
  code: string; at: number; language?: string; size?: number;
  focus?: {at: number; lines: number[]}[]; title?: string; style?: React.CSSProperties;
}> = ({code, at, language = 'python', size = 28, focus = [], title, style}) => {
  const p = useEnter(at);
  const idx = useBeatIndex();
  const current = [...focus].reverse().find((f) => idx >= f.at);
  const lines = code.replace(/\n$/, '').split('\n');
  const typed = useEnter(at, 4, 40);
  const shown = Math.ceil(lines.length * typed);
  return (
    <div style={{opacity: p, translate: `0px ${30 * (1 - p)}px`, ...style}}>
      <div style={{background: '#0B1226', border: `2px solid ${C.border}`, borderRadius: 18, overflow: 'hidden', boxShadow: '0 20px 60px #000a'}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 10, padding: '14px 20px', background: '#0E1730', borderBottom: `2px solid ${C.border}`}}>
          {[C.red, C.amber, C.green].map((c) => (
            <div key={c} style={{width: 14, height: 14, borderRadius: 7, background: c, opacity: 0.8}} />
          ))}
          <div style={{fontFamily: MONO, color: C.muted, fontSize: 22, marginLeft: 12}}>{title}</div>
        </div>
        <Highlight theme={themes.nightOwl} code={lines.join('\n')} language={language}>
          {({tokens, getLineProps, getTokenProps}) => (
            <pre style={{margin: 0, padding: '18px 0', fontFamily: MONO, fontSize: size, lineHeight: 1.5, background: 'transparent'}}>
              {tokens.map((line, i) => {
                const n = i + 1;
                const on = !current || current.lines.includes(n);
                const lp = getLineProps({line});
                return (
                  <div
                    key={i}
                    {...lp}
                    style={{
                      ...lp.style,
                      display: 'flex',
                      padding: '0 24px',
                      opacity: i < shown ? (on ? 1 : 0.28) : 0,
                      background: current && on ? `${C.amber}14` : 'transparent',
                      borderLeft: `4px solid ${current && on ? C.amber : 'transparent'}`,
                    }}
                  >
                    <span style={{width: 44, color: C.dim, userSelect: 'none', flexShrink: 0}}>{n}</span>
                    <span style={{whiteSpace: 'pre'}}>
                      {line.map((token, key) => (
                        <span key={key} {...getTokenProps({token})} />
                      ))}
                    </span>
                  </div>
                );
              })}
            </pre>
          )}
        </Highlight>
      </div>
    </div>
  );
};

/** Typewriter text driven by the beat. */
export const Typed: React.FC<{text: string; at: number; frac?: number; dur?: number; style?: React.CSSProperties}> = ({text, at, frac = 0.75, dur, style}) => {
  const b = useBeat(at);
  const total = dur ?? Math.max(10, Math.round(b.dur * frac));
  const n = Math.round(interpolate(b.f, [0, total], [0, text.length], clamp));
  return <span style={style}>{text.slice(0, n)}</span>;
};

/** Big stamp: REJECTED / CHOSEN etc. */
export const Stamp: React.FC<{text: string; color: string; at: number; frac?: number; style?: React.CSSProperties}> = ({text, color, at, frac = 0.85, style}) => {
  const p = useEnter(at, 0, 10, frac);
  if (p <= 0) return null;
  return (
    <div
      style={{
        position: 'absolute', fontFamily: FONT, fontWeight: 800, fontSize: 40, letterSpacing: 4,
        color, border: `5px solid ${color}`, borderRadius: 12, padding: '6px 22px',
        rotate: '-8deg', scale: String(1.6 - 0.6 * p), opacity: p, background: `${C.bg}cc`, ...style,
      }}
    >
      {text}
    </div>
  );
};
