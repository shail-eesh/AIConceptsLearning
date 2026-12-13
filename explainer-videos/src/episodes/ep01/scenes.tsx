import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Box, Highlight as HL} from '@remotion/rough-notation';
import {C, FONT, MONO} from '../../lib/theme';
import {Arrow, Body, Chip, Code, Node, Panel, Phase, Reveal, Stamp, Title, Typed, useBeat, useBeatIndex, useEnter} from '../../lib/kit';
import type {SceneMap} from '../../lib/Episode';

const Pad: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <AbsoluteFill style={{padding: '130px 110px 90px', ...style}}>{children}</AbsoluteFill>
);
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/* ------------------------------------------------------------------ hook */
const Bubble: React.FC<{who: 'user' | 'ai'; children: React.ReactNode; color?: string; style?: React.CSSProperties}> = ({who, children, color, style}) => (
  <div
    style={{
      alignSelf: who === 'user' ? 'flex-end' : 'flex-start',
      maxWidth: 1100, padding: '22px 30px', borderRadius: 26,
      background: who === 'user' ? `${C.blue}30` : C.panel2,
      border: `2px solid ${color ?? (who === 'user' ? `${C.blue}88` : C.border)}`,
      fontFamily: FONT, fontSize: 38, fontWeight: 500, color: C.text, lineHeight: 1.35, ...style,
    }}
  >
    {children}
  </div>
);

const Hook: React.FC = () => {
  const answers = [
    {v: '₹6,670.50', ok: false},
    {v: '₹6,607.50', ok: true},
    {v: '₹6,075.00', ok: false},
  ];
  return (
    <>
      <Phase from={0} to={2}>
        <Pad style={{justifyContent: 'center'}}>
          <div style={{display: 'flex', flexDirection: 'column', gap: 28}}>
            <Reveal at={0} from="right" style={{alignSelf: 'flex-end'}}>
              <Bubble who="user">
                <Typed at={0} frac={0.85} text="I own 15 RELIANCE shares bought at ₹2,450. Today's price is ₹2,890.50. What's my profit?" />
              </Bubble>
            </Reveal>
            <div style={{display: 'flex', gap: 26, marginTop: 20}}>
              {answers.map((a, i) => (
                <Reveal key={a.v} at={1} frac={0.12 + i * 0.14} from="left">
                  <Bubble who="ai" color={a.ok ? C.green : C.red}>
                    <div style={{fontSize: 24, color: C.muted, marginBottom: 6}}>LLM · run {i + 1}</div>
                    <div style={{fontWeight: 800, fontSize: 52}}>{a.v}</div>
                    <div style={{fontSize: 26, color: a.ok ? C.green : C.red, marginTop: 4}}>{a.ok ? 'correct' : 'confidently wrong'}</div>
                  </Bubble>
                </Reveal>
              ))}
            </div>
            <Reveal at={1} frac={0.6}>
              <Body size={36} color={C.amber}>Same question. Three runs. Equal confidence every time.</Body>
            </Reveal>
          </div>
        </Pad>
      </Phase>
      <Phase from={2} to={3}>
        <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', textAlign: 'center'}}>
          <Reveal at={2} from="scale">
            <Title size={110}>AI you can actually <span style={{color: C.green}}>trust</span></Title>
          </Reveal>
          <Reveal at={2} frac={0.45}>
            <Body size={44} style={{marginTop: 30}}>engineered the way a bank would engineer it</Body>
          </Reveal>
        </AbsoluteFill>
      </Phase>
      <Phase from={3}>
        <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', textAlign: 'center'}}>
          <Reveal at={3} from="scale">
            <div style={{fontFamily: MONO, color: C.amber, fontSize: 34, letterSpacing: 6}}>EPISODE 01</div>
          </Reveal>
          <Reveal at={3} delay={8}>
            <Title size={150} style={{marginTop: 10}}>
              Portfolio<span style={{color: C.blue}}>Pilot</span>
            </Title>
          </Reveal>
          <Reveal at={3} delay={16}>
            <Title size={64} color={C.muted} style={{marginTop: 14, fontWeight: 600}}>The Big Picture</Title>
          </Reveal>
          <Reveal at={3} frac={0.5}>
            <div style={{display: 'flex', gap: 18, marginTop: 50, justifyContent: 'center'}}>
              <Chip color={C.amber}>what it does</Chip>
              <Chip color={C.blue}>how it fits together</Chip>
              <Chip color={C.green}>why it was built this way</Chip>
            </div>
          </Reveal>
        </AbsoluteFill>
      </Phase>
    </>
  );
};

/* ------------------------------------------------------------------ what */
const features = [
  {n: '01', t: 'Understands your portfolio', s: 'exact P&L, worst performer first', c: C.green},
  {n: '02', t: 'Answers from real documents', s: 'cites the page · refuses if unsure', c: C.purple},
  {n: '03', t: 'Watches the world', s: 'news & corporate-action agents', c: C.teal},
  {n: '04', t: 'Multi-step research', s: 'bounded cost · time · steps', c: C.amber},
  {n: '05', t: 'Voice in, voice out', s: 'speak your question', c: C.pink},
];
const What: React.FC = () => (
  <Pad>
    <Reveal at={0}>
      <Title size={76}>A voice-enabled AI assistant</Title>
      <Body size={40} style={{marginTop: 12}}>for Indian retail investors · learning project · enterprise standards</Body>
    </Reveal>
    <div style={{display: 'flex', gap: 24, marginTop: 70}}>
      {features.map((f, i) => (
        <Reveal key={f.n} at={i + 1} from="up" style={{flex: 1}}>
          <Panel accent={f.c} style={{height: 330, display: 'flex', flexDirection: 'column'}}>
            <div style={{fontFamily: MONO, fontSize: 30, color: f.c}}>{f.n}</div>
            <div style={{fontWeight: 800, fontSize: 38, marginTop: 18, lineHeight: 1.15}}>{f.t}</div>
            <div style={{fontSize: 27, color: C.muted, marginTop: 16, lineHeight: 1.3}}>{f.s}</div>
          </Panel>
        </Reveal>
      ))}
    </div>
    <Reveal at={6} style={{display: 'flex', gap: 30, marginTop: 60, alignItems: 'center'}}>
      <Chip color={C.teal} style={{fontSize: 34}}>Synthetic data only</Chip>
      <Box color={C.red} strokeWidth={3} progress={interpolate(useBeat(6).f, [40, 80], [0, 1], clamp)}>
        <Chip color={C.red} style={{fontSize: 34}}>No investment advice · enforced by a guardrail in code</Chip>
      </Box>
    </Reveal>
  </Pad>
);

/* ------------------------------------------------------------------ format */
const Format: React.FC = () => {
  const steps = [
    {t: 'The problem', c: C.red},
    {t: 'A diagram', c: C.blue},
    {t: 'The real code', c: C.green},
    {t: 'Why · trade-offs · rejected alternatives', c: C.amber},
  ];
  return (
    <Pad>
      <Phase from={0} to={1}>
        <Pad style={{alignItems: 'center'}}>
          <Reveal at={0}><Title size={70}>This episode is the <span style={{color: C.amber}}>map</span></Title></Reveal>
          <div style={{display: 'grid', gridTemplateColumns: 'repeat(11, 120px)', gap: 18, marginTop: 70}}>
            {Array.from({length: 33}).map((_, i) => (
              <Reveal key={i} at={0} delay={10 + i * 2} from="scale">
                <div
                  style={{
                    height: 90, borderRadius: 14, display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontFamily: MONO, fontSize: 26,
                    background: i === 1 ? `${C.amber}33` : C.panel, color: i === 1 ? C.amber : C.dim,
                    border: `2px solid ${i === 1 ? C.amber : C.border}`,
                  }}
                >
                  {String(i).padStart(2, '0')}
                </div>
              </Reveal>
            ))}
          </div>
        </Pad>
      </Phase>
      <Phase from={1}>
        <Pad style={{justifyContent: 'center'}}>
          <Reveal at={1}><Title size={66}>Every episode follows the same rhythm</Title></Reveal>
          <div style={{display: 'flex', alignItems: 'center', gap: 22, marginTop: 80}}>
            {steps.map((s, i) => (
              <React.Fragment key={s.t}>
                <Reveal at={1} frac={0.05 + i * 0.17} from="up" style={{flex: i === 3 ? 1.6 : 1}}>
                  <Panel accent={s.c} glow={0.6} style={{height: 200, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
                    <div style={{fontFamily: MONO, fontSize: 28, color: s.c}}>{i + 1}</div>
                    <div style={{fontSize: 40, fontWeight: 800, marginTop: 10}}>{s.t}</div>
                  </Panel>
                </Reveal>
                {i < 3 ? <Reveal at={1} frac={0.12 + i * 0.17}><div style={{fontSize: 60, color: C.dim}}>→</div></Reveal> : null}
              </React.Fragment>
            ))}
          </div>
        </Pad>
      </Phase>
    </Pad>
  );
};

/* ------------------------------------------------------------------ rule1 */
const TokenBars: React.FC = () => {
  const frame = useCurrentFrame();
  const rows = [
    {t: '₹6,607.50', p: 0.46},
    {t: '₹6,670.50', p: 0.27},
    {t: '₹6,075.00', p: 0.15},
    {t: 'about ₹6,600', p: 0.12},
  ];
  return (
    <div style={{display: 'flex', flexDirection: 'column', gap: 16, marginTop: 24}}>
      {rows.map((r, i) => {
        const jitter = 0.06 * Math.sin(frame / 9 + i * 1.7);
        const w = Math.max(0.05, r.p + jitter);
        return (
          <div key={r.t} style={{display: 'flex', alignItems: 'center', gap: 16}}>
            <div style={{width: 230, fontFamily: MONO, fontSize: 28, color: C.text}}>{r.t}</div>
            <div style={{flex: 1, height: 30, background: `${C.border}66`, borderRadius: 8}}>
              <div style={{width: `${w * 100}%`, height: '100%', borderRadius: 8, background: C.amber}} />
            </div>
            <div style={{width: 80, fontFamily: MONO, fontSize: 26, color: C.muted}}>{w.toFixed(2)}</div>
          </div>
        );
      })}
    </div>
  );
};
const Rule1: React.FC = () => (
  <Pad>
    <Phase from={0} to={2}>
      <Pad>
        <div style={{display: 'flex', gap: 40}}>
          <Reveal at={0} from="left" style={{flex: 1}}>
            <Panel accent={C.amber} style={{height: 640}}>
              <div style={{fontSize: 44, fontWeight: 800, color: C.amber}}>LLM · probabilistic</div>
              <Body size={30} style={{marginTop: 10}}>predicts the next most likely token</Body>
              <div style={{fontFamily: MONO, fontSize: 30, color: C.text, marginTop: 30}}>"Your profit is …"</div>
              <TokenBars />
              <Body size={30} color={C.text} style={{marginTop: 30}}>Brilliant at: understanding · choosing a tool · explaining</Body>
            </Panel>
          </Reveal>
          <Reveal at={1} from="right" style={{flex: 1}}>
            <Panel accent={C.green} style={{height: 640}}>
              <div style={{fontSize: 44, fontWeight: 800, color: C.green}}>Code · deterministic</div>
              <Body size={30} style={{marginTop: 10}}>one correct answer, every single time</Body>
              <div style={{fontFamily: MONO, fontSize: 30, lineHeight: 1.7, marginTop: 30, color: C.text}}>
                <div>15 × 2,890.50 = 43,357.50</div>
                <div>15 × 2,450.00 = 36,750.00</div>
                <div style={{color: C.green}}>profit = ₹6,607.50</div>
              </div>
              <div style={{display: 'flex', gap: 14, marginTop: 36}}>
                {[1, 2, 3].map((r) => (
                  <Reveal key={r} at={1} frac={0.35 + r * 0.12} from="scale">
                    <Chip color={C.green} mono>run {r}: 6,607.50</Chip>
                  </Reveal>
                ))}
              </div>
              <Body size={30} color={C.text} style={{marginTop: 30}}>Arithmetic · dates · sorting · filtering</Body>
            </Panel>
          </Reveal>
        </div>
      </Pad>
    </Phase>
    <Phase from={2} to={3}>
      <Pad style={{justifyContent: 'center', alignItems: 'center'}}>
        <Reveal at={2} from="scale">
          <Panel accent={C.red} glow={1} style={{padding: '30px 60px', textAlign: 'center'}}>
            <div style={{fontFamily: MONO, color: C.red, fontSize: 32, letterSpacing: 4}}>HARD RULE #1</div>
            <Title size={84} style={{marginTop: 10}}>The LLM never computes numbers</Title>
          </Panel>
        </Reveal>
        <div style={{display: 'flex', alignItems: 'center', gap: 30, marginTop: 80}}>
          {[
            {t: 'LLM decides', s: 'what to calculate', c: C.amber},
            {t: 'Code calculates', s: 'exactly', c: C.green},
            {t: 'LLM explains', s: 'in plain English', c: C.amber},
          ].map((x, i) => (
            <React.Fragment key={x.t}>
              <Reveal at={2} frac={0.3 + i * 0.18} from="up">
                <Panel accent={x.c} style={{width: 420, textAlign: 'center'}}>
                  <div style={{fontSize: 44, fontWeight: 800, color: x.c}}>{x.t}</div>
                  <Body size={30}>{x.s}</Body>
                </Panel>
              </Reveal>
              {i < 2 ? <Reveal at={2} frac={0.38 + i * 0.18}><div style={{fontSize: 60, color: C.dim}}>→</div></Reveal> : null}
            </React.Fragment>
          ))}
        </div>
      </Pad>
    </Phase>
    <Phase from={3}>
      <Pad style={{justifyContent: 'center'}}>
        <Reveal at={3}><Title size={68}>A division of labour</Title></Reveal>
        <div style={{display: 'flex', gap: 40, marginTop: 60}}>
          <Reveal at={3} frac={0.15} from="left" style={{flex: 1}}>
            <Panel accent={C.amber} style={{height: 360}}>
              <div style={{fontSize: 90}}>
                <svg width="90" height="90" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4" fill={C.amber} /><path d="M4 21c0-4.4 3.6-8 8-8s8 3.6 8 8" fill={C.amber} /></svg>
              </div>
              <div style={{fontSize: 46, fontWeight: 800, color: C.amber, marginTop: 10}}>The analyst = the model</div>
              <Body size={32} style={{marginTop: 10}}>understands the question, picks the right tool, explains the answer</Body>
            </Panel>
          </Reveal>
          <Reveal at={3} frac={0.35} from="right" style={{flex: 1}}>
            <Panel accent={C.green} style={{height: 360}}>
              <svg width="90" height="90" viewBox="0 0 24 24"><rect x="4" y="2" width="16" height="20" rx="2" fill="none" stroke={C.green} strokeWidth="2" /><rect x="7" y="5" width="10" height="4" fill={C.green} /><circle cx="8.5" cy="13" r="1.2" fill={C.green} /><circle cx="12" cy="13" r="1.2" fill={C.green} /><circle cx="15.5" cy="13" r="1.2" fill={C.green} /><circle cx="8.5" cy="17" r="1.2" fill={C.green} /><circle cx="12" cy="17" r="1.2" fill={C.green} /><circle cx="15.5" cy="17" r="1.2" fill={C.green} /></svg>
              <div style={{fontSize: 46, fontWeight: 800, color: C.green, marginTop: 10}}>The calculator = the code</div>
              <Body size={32} style={{marginTop: 10}}>never tired, never creative, never wrong about arithmetic</Body>
            </Panel>
          </Reveal>
        </div>
      </Pad>
    </Phase>
  </Pad>
);

/* ------------------------------------------------------------------ arch */
const Arch: React.FC = () => {
  const lanes = [
    {t: 'Tier 1', s: 'deterministic tools', c: C.green},
    {t: 'Tier 2', s: 'knowledge base', c: C.teal},
    {t: 'Tier 3', s: 'contextual RAG', c: C.purple},
    {t: 'MCP', s: 'news · market data', c: C.blue},
    {t: 'Research', s: 'bounded agent', c: C.amber},
  ];
  const laneW = 226;
  const laneX = (i: number) => 120 + i * (laneW + 22);
  const trust = useEnter(8, 0, 30);
  const asyncIn = useEnter(7);
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill>
      {/* trust frame */}
      <div
        style={{
          position: 'absolute', left: 70, top: 100, right: 70, bottom: 40, borderRadius: 30,
          border: `3px dashed ${C.green}`, opacity: trust * (0.6 + 0.4 * Math.sin(frame / 10)),
        }}
      />
      {trust > 0 ? (
        <div style={{position: 'absolute', left: 110, bottom: 14, opacity: trust, background: C.bg, padding: '0 14px', fontFamily: FONT, fontWeight: 700, fontSize: 26, color: C.green}}>
          Trust layer · traces · cost · guardrails · eval-gated CI
        </div>
      ) : null}
      <Node x={500} y={120} w={420} h={96} title="Browser chat UI" sub="SSE streaming · Web Speech" color={C.pink} at={1} hotFrom={1} hotTo={2} />
      <Arrow x1={710} y1={216} x2={710} y2={258} at={2} color={C.muted} />
      <Node x={450} y={260} w={520} h={100} title="FastAPI gateway" sub="JWT auth · rate limit · trace starts" color={C.blue} at={2} hotFrom={2} hotTo={3} />
      <Arrow x1={710} y1={360} x2={710} y2={400} at={3} color={C.muted} />
      <Node x={510} y={402} w={400} h={92} title="Router" sub="small, cheap model" color={C.amber} at={3} hotFrom={3} hotTo={4} />
      {lanes.map((l, i) => (
        <React.Fragment key={l.t}>
          <Arrow x1={710} y1={494} x2={laneX(i) + laneW / 2} y2={556} at={4} delay={4 + i * 6} color={l.c} width={3} />
          <Node x={laneX(i)} y={558} w={laneW} h={110} title={l.t} sub={l.s} color={l.c} at={4} hotFrom={4} hotTo={5} size={30} />
        </React.Fragment>
      ))}
      <Arrow x1={laneX(0) + laneW / 2} y1={668} x2={laneX(0) + laneW / 2} y2={728} at={5} color={C.green} />
      <Node x={120} y={730} w={600} h={100} title="Domain core (pure Python)" sub="models · P&L maths · guardrails" color={C.green} at={5} hotFrom={5} hotTo={6} />
      <Node x={120} y={870} w={560} h={96} title="Postgres + pgvector" sub="rows and vectors, one database" color={C.blue} at={6} hotFrom={6} hotTo={7} />
      <Node x={720} y={870} w={540} h={96} title="Redis" sub="sessions · cache · rate limits" color={C.red} at={6} hotFrom={6} hotTo={7} />
      <Arrow x1={laneX(1) + laneW / 2} y1={668} x2={500} y2={866} at={6} color={C.teal} width={3} />
      <Arrow x1={laneX(2) + laneW / 2} y1={668} x2={560} y2={866} at={6} color={C.purple} width={3} />
      {/* async world */}
      <Node x={1440} y={260} w={380} h={90} title="Kafka · Redpanda" sub="event backbone" color={C.teal} at={7} hotFrom={7} hotTo={8} />
      <Node x={1440} y={400} w={380} h={90} title="Ingestion pipeline" sub="parse → chunk → embed" color={C.teal} at={7} hotFrom={7} hotTo={8} />
      <Node x={1440} y={530} w={380} h={90} title="News watcher" sub="classify → alerts" color={C.teal} at={7} hotFrom={7} hotTo={8} />
      <Node x={1440} y={660} w={380} h={90} title=".NET · Semantic Kernel" sub="corporate actions" color={C.purple} at={7} hotFrom={7} hotTo={8} />
      <div style={{position: 'absolute', left: 1440, top: 212, fontFamily: FONT, fontWeight: 700, color: C.teal, fontSize: 26, opacity: asyncIn}}>Asynchronous world</div>
      <Reveal at={0} style={{position: 'absolute', left: 1440, top: 830, width: 380}}>
        <Body size={26} color={C.dim}>Built up one layer at a time ↓ watch each piece light up</Body>
      </Reveal>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ adr1 */
const Mesh: React.FC = () => {
  const pts = [[60, 60], [200, 40], [340, 80], [90, 190], [240, 170], [380, 210], [130, 300], [300, 300]];
  const frame = useCurrentFrame();
  return (
    <svg width="440" height="360">
      {pts.flatMap((a, i) => pts.slice(i + 1).filter((_, j) => (i + j) % 2 === 0).map((b, j) => (
        <line key={`${i}-${j}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={C.red} strokeOpacity={0.35} strokeWidth={2} strokeDasharray="6 6" strokeDashoffset={-frame} />
      )))}
      {pts.map((p, i) => <rect key={i} x={p[0] - 26} y={p[1] - 20} width={52} height={40} rx={8} fill={C.panel2} stroke={C.red} strokeWidth={2} />)}
    </svg>
  );
};
const Mud: React.FC = () => (
  <svg width="440" height="360">
    <rect x="20" y="20" width="400" height="320" rx="20" fill={C.panel2} stroke={C.amber} strokeWidth={3} />
    {Array.from({length: 14}).map((_, i) => (
      <path key={i} d={`M ${40 + ((i * 53) % 360)} ${40 + ((i * 37) % 280)} C ${300 - i * 17} ${60 + i * 19}, ${60 + i * 23} ${300 - i * 13}, ${380 - ((i * 29) % 340)} ${320 - ((i * 41) % 280)}`} fill="none" stroke={C.amber} strokeOpacity={0.5} strokeWidth={2} />
    ))}
  </svg>
);
const ModMono: React.FC<{violation?: number}> = ({violation = 0}) => (
  <svg width="440" height="360">
    <rect x="20" y="20" width="400" height="320" rx="20" fill={C.panel2} stroke={C.green} strokeWidth={3} />
    {['Portfolio', 'Retrieval', 'Orchestration'].map((m, i) => (
      <g key={m}>
        <rect x={45 + i * 128} y={60} width={110} height={240} rx={12} fill={`${C.green}18`} stroke={C.green} strokeWidth={2} />
        <text x={100 + i * 128} y={185} fill={C.text} fontFamily={FONT} fontSize={20} fontWeight={700} textAnchor="middle" transform={`rotate(-90 ${100 + i * 128} 185)`}>{m}</text>
      </g>
    ))}
    {violation > 0 ? (
      <g opacity={violation}>
        <line x1={100} y1={250} x2={100 + 256 * violation} y2={110} stroke={C.red} strokeWidth={5} />
        <circle cx={356} cy={110} r={violation > 0.95 ? 16 : 0} fill={C.red} />
      </g>
    ) : null}
  </svg>
);
const Adr1: React.FC = () => {
  const v = useEnter(4, 0, 30, 0.6);
  return (
    <AbsoluteFill>
      <Phase from={0} to={2}>
        <Pad>
          <Reveal at={0}>
            <div style={{fontFamily: MONO, color: C.amber, fontSize: 30}}>ADR-001</div>
            <Title size={72} style={{marginTop: 8}}>How many deployable pieces?</Title>
          </Reveal>
          <Reveal at={1} style={{marginTop: 60}}>
            <Panel accent={C.blue} style={{width: 980}}>
              <div style={{fontFamily: MONO, fontSize: 28, color: C.muted}}>docs/adr/001-modular-monolith.md</div>
              {['Context', 'Decision', 'Consequences', 'Alternatives rejected'].map((h, i) => (
                <Reveal key={h} at={1} frac={0.12 + i * 0.12} from="left">
                  <div style={{display: 'flex', alignItems: 'center', gap: 18, marginTop: 22}}>
                    <div style={{width: 12, height: 12, borderRadius: 6, background: i === 3 ? C.red : C.blue}} />
                    <div style={{fontSize: 42, fontWeight: 700}}>{h}</div>
                  </div>
                </Reveal>
              ))}
            </Panel>
          </Reveal>
          <Reveal at={1} frac={0.7} style={{position: 'absolute', right: 110, top: 300, width: 520}}>
            <Body size={32} color={C.text}>8 decision records in this repo</Body>
            <div style={{display: 'flex', flexWrap: 'wrap', gap: 12, marginTop: 18}}>
              {['001', '002', '003', '004', '005', '006', '007', '008'].map((n) => <Chip key={n} color={C.amber} mono>ADR-{n}</Chip>)}
            </div>
          </Reveal>
        </Pad>
      </Phase>
      <Phase from={2} to={5}>
        <Pad>
          <div style={{display: 'flex', gap: 40, marginTop: 20}}>
            {[
              {at: 2, t: 'Microservices everywhere', s: 'network calls · distributed debugging · a fleet to run', el: <Mesh />, c: C.red, stamp: 'REJECTED'},
              {at: 3, t: 'Plain monolith', s: 'no boundaries → big ball of mud', el: <Mud />, c: C.amber, stamp: 'REJECTED'},
              {at: 4, t: 'Modular monolith', s: 'one deployable · strict internal boundaries', el: <ModMono violation={v} />, c: C.green, stamp: 'CHOSEN'},
            ].map((o, i) => (
              <Reveal key={o.t} at={o.at} from="up" style={{flex: 1, position: 'relative'}}>
                <Panel accent={o.c} style={{height: 720, display: 'flex', flexDirection: 'column', alignItems: 'center'}}>
                  <div style={{fontFamily: MONO, color: o.c, fontSize: 26}}>OPTION {i + 1}</div>
                  <div style={{fontSize: 40, fontWeight: 800, marginTop: 8, textAlign: 'center'}}>{o.t}</div>
                  <div style={{marginTop: 20}}>{o.el}</div>
                  <Body size={28} style={{textAlign: 'center', marginTop: 10}}>{o.s}</Body>
                  {i === 2 ? (
                    <Reveal at={4} frac={0.55} style={{marginTop: 16}}>
                      <Chip color={C.red} mono>import-linter: boundary violated → build fails</Chip>
                    </Reveal>
                  ) : null}
                </Panel>
                <Stamp text={o.stamp} color={o.c === C.green ? C.green : C.red} at={o.at} frac={i === 2 ? 0.25 : 0.8} style={i === 2 ? {top: -34, right: -14} : {top: 330, left: 100}} />
              </Reveal>
            ))}
          </div>
        </Pad>
      </Phase>
      <Phase from={5}>
        <AbsoluteFill>
          <Node x={160} y={330} w={560} h={300} title="FastAPI core" sub="portfolio · retrieval · orchestration" color={C.green} at={5} size={44} />
          {[
            {t: 'Kafka agents', s: 'async by nature', y: 160},
            {t: 'Ingestion pipeline', s: 'async by nature', y: 420},
            {t: '.NET watcher', s: 'different language', y: 680},
          ].map((s, i) => (
            <React.Fragment key={s.t}>
              <Arrow x1={720} y1={480} x2={880} y2={s.y + 55} at={5} delay={10 + i * 10} dashed color={C.teal} width={3} />
              <Node x={880} y={s.y} w={360} h={110} title={s.t} sub={s.s} color={C.teal} at={5} />
            </React.Fragment>
          ))}
          <Reveal at={6} from="right" style={{position: 'absolute', left: 1300, top: 150, width: 540}}>
            <Panel accent={C.green}>
              <div style={{fontSize: 34, fontWeight: 800, color: C.green}}>We gain</div>
              <Body size={28} color={C.text} style={{marginTop: 8}}>low ops cost · fast iteration · one trace per request</Body>
              <div style={{fontSize: 34, fontWeight: 800, color: C.amber, marginTop: 24}}>We accept</div>
              <Body size={28} color={C.text} style={{marginTop: 8}}>boundaries held by discipline (+ CI)</Body>
              <div style={{fontSize: 34, fontWeight: 800, color: C.blue, marginTop: 24}}>Extract a service when…</div>
              {['it must scale independently', 'a separate team owns it', 'its release cadence diverges'].map((x, i) => (
                <Reveal key={x} at={6} frac={0.55 + i * 0.12} from="left">
                  <Body size={28} color={C.text} style={{marginTop: 8}}>→ {x}</Body>
                </Reveal>
              ))}
            </Panel>
          </Reveal>
        </AbsoluteFill>
      </Phase>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ hex */
const Hex: React.FC = () => {
  const idx = useBeatIndex();
  const swap = useEnter(3, 0, 24, 0.3);
  const cx = 960;
  const cy = 545;
  const ports = [
    {name: 'PortfolioRepository', a: -150, real: 'Postgres repository', alt: 'In-memory fake (tests)'},
    {name: 'QuoteProvider', a: -30, real: 'Yahoo Finance', alt: 'FakeQuotes (USE_FAKE_QUOTES)'},
    {name: 'LLMProvider', a: 90, real: 'LiteLLM → Gemini', alt: 'LiteLLM → Claude'},
  ];
  const hexPts = Array.from({length: 6}).map((_, i) => {
    const ang = (Math.PI / 3) * i - Math.PI / 6;
    return `${cx + 250 * Math.cos(ang)},${cy + 250 * Math.sin(ang)}`;
  }).join(' ');
  const core = useEnter(0);
  return (
    <AbsoluteFill>
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <polygon points={hexPts} fill={`${C.green}1a`} stroke={C.green} strokeWidth={4} opacity={core} />
      </svg>
      <div style={{position: 'absolute', left: cx - 200, top: cy - 70, width: 400, textAlign: 'center', opacity: core}}>
        <Title size={46} color={C.green}>Domain core</Title>
        <Body size={28}>pure · no I/O · no AI</Body>
        {idx >= 3 ? <Reveal at={3} frac={0.55}><Chip color={C.green} style={{marginTop: 12}}>0 lines changed</Chip></Reveal> : null}
      </div>
      {ports.map((p, i) => {
        const rad = (p.a * Math.PI) / 180;
        const px = cx + 265 * Math.cos(rad);
        const py = cy + 265 * Math.sin(rad);
        const ax = cx + 640 * Math.cos(rad);
        const ay = Math.sin(rad) < 0 ? 330 : 925;
        return (
          <React.Fragment key={p.name}>
            <Reveal at={1} frac={0.25 + i * 0.2} from="scale" style={{position: 'absolute', left: px - 170, top: py - 26, width: 340, textAlign: 'center'}}>
              <Chip color={C.amber} mono style={{fontSize: 24}}>{p.name}</Chip>
            </Reveal>
            <Arrow x1={ax} y1={ay} x2={px + (ax > px ? 120 : ax < px ? -120 : 0)} y2={py + (ay > py ? 30 : -30)} at={2} delay={8 + i * 12} color={C.blue} width={3} />
            <div style={{position: 'absolute', left: ax - 210, top: ay - 50, width: 420}}>
              <Reveal at={2} frac={0.2 + i * 0.22} from="scale">
                <div style={{position: 'relative', height: 100}}>
                  <div style={{position: 'absolute', inset: 0, opacity: 1 - swap, translate: `0px ${-40 * swap}px`}}>
                    <Panel accent={C.blue} style={{padding: 18, textAlign: 'center', fontSize: 32, fontWeight: 700}}>{p.real}</Panel>
                  </div>
                  <div style={{position: 'absolute', inset: 0, opacity: swap, translate: `0px ${40 * (1 - swap)}px`}}>
                    <Panel accent={C.pink} style={{padding: 18, textAlign: 'center', fontSize: 30, fontWeight: 700}}>{p.alt}</Panel>
                  </div>
                </div>
              </Reveal>
            </div>
          </React.Fragment>
        );
      })}
      <Reveal at={0} style={{position: 'absolute', left: 110, top: 130}}>
        <Title size={60}>Ports & adapters</Title>
        <Body size={30}>a.k.a. hexagonal architecture</Body>
      </Reveal>
      <Reveal at={1} style={{position: 'absolute', right: 110, top: 140, width: 440}}>
        <Body size={28}><span style={{color: C.amber}}>Ports</span> = interfaces the core owns</Body>
      </Reveal>
      <Reveal at={2} style={{position: 'absolute', right: 110, top: 190, width: 440}}>
        <Body size={28}><span style={{color: C.blue}}>Adapters</span> = plug-ins that implement them</Body>
      </Reveal>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ query */
const pnlCode = `def compute_position_pnl(holding: Holding, quote: Quote) -> PositionPnL:
    cost_basis = holding.cost_basis            # quantity x buy_price
    market_value = holding.quantity * quote.price
    unrealized = market_value - cost_basis
    return PositionPnL(
        ticker=holding.ticker,
        cost_basis=cost_basis,
        market_value=market_value,
        unrealized_pnl=unrealized,
        unrealized_pnl_pct=_pct(unrealized, cost_basis),
    )`;
const sortCode = `def sort_by_performance(portfolio, *, worst_first=True):
    return sorted(
        portfolio.positions,
        key=lambda p: p.unrealized_pnl_pct,
        reverse=not worst_first,
    )`;
const Query: React.FC = () => {
  const steps = [
    {t: 'Gateway', s: 'JWT ✓ · trace started', c: C.blue, at: 1},
    {t: 'Router (small model)', s: 'route = "portfolio"', c: C.amber, at: 1},
    {t: 'Tier 1 · tools', s: 'get_holdings · get_quotes · compute_pnl', c: C.green, at: 2},
    {t: 'Domain: pnl.py', s: 'exact Decimal maths', c: C.green, at: 3},
  ];
  return (
    <AbsoluteFill>
      <Phase from={0} to={3}>
        <Pad>
          <Reveal at={0} from="right" style={{alignSelf: 'flex-end'}}>
            <Bubble who="user" style={{fontSize: 46}}>What's my P&L, worst performer first?</Bubble>
          </Reveal>
          <div style={{display: 'flex', gap: 30, marginTop: 70}}>
            {steps.slice(0, 3).map((s, i) => (
              <React.Fragment key={s.t}>
                <Reveal at={s.at} frac={i === 1 ? 0.45 : 0.05} from="up" style={{flex: 1}}>
                  <Panel accent={s.c} glow={0.5} style={{height: 200}}>
                    <div style={{fontSize: 38, fontWeight: 800, color: s.c}}>{s.t}</div>
                    <div style={{fontFamily: MONO, fontSize: 26, color: C.text, marginTop: 14}}>{s.s}</div>
                  </Panel>
                </Reveal>
                {i < 2 ? <Reveal at={steps[i + 1].at} frac={i === 0 ? 0.4 : 0}><div style={{fontSize: 60, color: C.dim, marginTop: 60}}>→</div></Reveal> : null}
              </React.Fragment>
            ))}
          </div>
          <div style={{display: 'flex', gap: 20, marginTop: 50}}>
            {['get_holdings()', 'get_quotes(["RELIANCE", …])', 'compute_pnl(sort="worst_first")'].map((t, i) => (
              <Reveal key={t} at={2} frac={0.45 + i * 0.13} from="scale">
                <Chip color={C.green} mono style={{fontSize: 30}}>⚙ {t}</Chip>
              </Reveal>
            ))}
          </div>
        </Pad>
      </Phase>
      <Phase from={3} to={5}>
        <Pad>
          <div style={{display: 'flex', gap: 40}}>
            <Code
              at={3} title="src/portfoliopilot/domain/pnl.py" code={pnlCode} size={27} style={{flex: 1.35}}
              focus={[{at: 3, lines: [2, 3, 4]}, {at: 4, lines: [3, 4, 10]}]}
            />
            <div style={{flex: 1, position: 'relative', height: 760}}>
              <Phase from={3} to={4}>
                <div style={{paddingTop: 10}}>
                  <Reveal at={3} frac={0.2}><Body size={34} color={C.text}>cost basis = qty × buy price</Body></Reveal>
                  <Reveal at={3} frac={0.4}><Body size={34} color={C.text} style={{marginTop: 18}}>market value = qty × price</Body></Reveal>
                  <Reveal at={3} frac={0.6}><Body size={34} color={C.green} style={{marginTop: 18}}>unrealised = the difference</Body></Reveal>
                  <Reveal at={3} frac={0.8}><Chip color={C.green} style={{marginTop: 30, fontSize: 34}}>No AI involved</Chip></Reveal>
                </div>
              </Phase>
              <Phase from={4}>
                <div style={{paddingTop: 10}}>
                  <Panel accent={C.red}>
                    <div style={{fontFamily: MONO, fontSize: 30, color: C.muted}}>float</div>
                    <div style={{fontFamily: MONO, fontSize: 32, color: C.text, marginTop: 8}}>0.1 + 0.2</div>
                    <div style={{fontFamily: MONO, fontSize: 25, color: C.red, whiteSpace: 'nowrap'}}>→ 0.30000000000000004</div>
                  </Panel>
                  <Reveal at={4} frac={0.3}>
                    <Panel accent={C.green} style={{marginTop: 24}}>
                      <div style={{fontFamily: MONO, fontSize: 30, color: C.muted}}>Decimal</div>
                      <div style={{fontFamily: MONO, fontSize: 30, color: C.text, marginTop: 8}}>Decimal("0.1") + Decimal("0.2")</div>
                      <div style={{fontFamily: MONO, fontSize: 32, color: C.green}}>→ 0.3</div>
                    </Panel>
                  </Reveal>
                  <Reveal at={4} frac={0.65}>
                    <Panel accent={C.amber} style={{marginTop: 24}}>
                      <div style={{fontSize: 30, fontWeight: 700}}>Property-based test (hypothesis)</div>
                      <div style={{fontFamily: MONO, fontSize: 26, color: C.amber, marginTop: 8}}>∀ random portfolios:</div>
                      <div style={{fontFamily: MONO, fontSize: 26, color: C.text}}>pnl == market − cost ✓</div>
                    </Panel>
                  </Reveal>
                </div>
              </Phase>
            </div>
          </div>
        </Pad>
      </Phase>
      <Phase from={5}>
        <Pad>
          <div style={{display: 'flex', gap: 40}}>
            <Code at={5} title="domain/pnl.py" code={sortCode} size={28} style={{flex: 1}} focus={[{at: 5, lines: [4, 5]}]} />
            <Reveal at={5} frac={0.45} from="right" style={{flex: 1}}>
              <Bubble who="ai" color={C.green} style={{fontSize: 32}}>
                <div style={{color: C.muted, fontSize: 24, marginBottom: 10}}>PortfolioPilot</div>
                Worst performer first:
                <div style={{fontFamily: MONO, fontSize: 30, marginTop: 14, lineHeight: 1.6}}>
                  <div style={{color: C.red}}>HINDUNILVR −₹1,020.00 (−3.57%)</div>
                  <div>ITC +₹1,475.00 (+6.77%)</div>
                  <div>LT +₹2,320.00 (+8.73%)</div>
                  <div style={{color: C.dim}}>… 9 more</div>
                </div>
                <div style={{marginTop: 14}}>Total: <b style={{color: C.green}}>+₹66,045.70 (+19.28%)</b></div>
              </Bubble>
            </Reveal>
          </div>
          <Reveal at={5} frac={0.75}>
            <Body size={32} color={C.amber} style={{marginTop: 40}}>Every number above came from code. The model only chose the tools and wrote the sentence.</Body>
          </Reveal>
        </Pad>
      </Phase>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ tiers */
const routerCode = `async def classify_route(llm, model, query) -> Route:
    """Classify query into a Route with a small model. Fails safe to CHAT."""
    system = _prompt_library.load("router")
    response = await llm.complete([...], model=model, max_tokens=30)
    match = _JSON_OBJ.search(response.message.content or "")
    if not match:
        return _FALLBACK                     # Route.CHAT
    try:
        return Route(json.loads(match.group(0))["route"])
    except (json.JSONDecodeError, KeyError, ValueError):
        return _FALLBACK`;
const Tiers: React.FC = () => (
  <AbsoluteFill>
    <Phase from={0} to={2}>
      <Pad>
        <Reveal at={0}>
          <div style={{fontFamily: MONO, color: C.amber, fontSize: 30}}>ADR-002</div>
          <Title size={72} style={{marginTop: 8}}>
            Why not <span style={{textDecoration: 'line-through', textDecorationColor: C.red, textDecorationThickness: 6}}>RAG everything</span>?
          </Title>
        </Reveal>
        <div style={{display: 'flex', flexDirection: 'column', gap: 24, marginTop: 60}}>
          {[
            {q: '"What\'s my P&L?"', a: 'No document to search. It is arithmetic.', c: C.green},
            {q: '"When is Infosys\'s AGM?"', a: 'One exact fact → keyed lookup in milliseconds.', c: C.teal},
          ].map((r, i) => (
            <Reveal key={r.q} at={1} frac={0.3 + i * 0.3} from="left">
              <Panel accent={r.c} style={{display: 'flex', alignItems: 'center', gap: 40}}>
                <div style={{fontFamily: MONO, fontSize: 36, width: 620}}>{r.q}</div>
                <div style={{fontSize: 36, fontWeight: 700, color: r.c}}>{r.a}</div>
              </Panel>
            </Reveal>
          ))}
          <Reveal at={1}>
            <Body size={34}>RAG = search, then generate → probabilistic · slower · costlier</Body>
          </Reveal>
        </div>
      </Pad>
    </Phase>
    <Phase from={2} to={3}>
      <Pad>
        <Reveal at={2}><Title size={66}>Route by the shape of the data</Title></Reveal>
        <div style={{display: 'flex', gap: 30, marginTop: 60}}>
          {[
            {t: 'Tier 1', h: 'Numbers', s: 'deterministic tools & SQL', e: 'P&L, prices, holdings', c: C.green},
            {t: 'Tier 2', h: 'Exact facts', s: 'curated knowledge base', e: 'AGM dates, dividends\n(AI-extracted, code-validated)', c: C.teal},
            {t: 'Tier 3', h: 'Unstructured text', s: 'contextual RAG + citations', e: 'what management said about risks', c: C.purple},
          ].map((x, i) => (
            <Reveal key={x.t} at={2} frac={0.12 + i * 0.28} from="up" style={{flex: 1}}>
              <Panel accent={x.c} glow={0.5} style={{height: 480}}>
                <div style={{fontFamily: MONO, color: x.c, fontSize: 30}}>{x.t}</div>
                <div style={{fontSize: 52, fontWeight: 800, marginTop: 10}}>{x.h}</div>
                <div style={{fontSize: 32, color: x.c, marginTop: 14, fontWeight: 600}}>{x.s}</div>
                <Body size={30} style={{marginTop: 30, whiteSpace: 'pre-line'}}>{x.e}</Body>
              </Panel>
            </Reveal>
          ))}
        </div>
      </Pad>
    </Phase>
    <Phase from={3} to={4}>
      <Pad>
        <Code at={3} title="src/portfoliopilot/agents/orchestrator/router.py" code={routerCode} size={29} focus={[{at: 3, lines: [4, 6, 7, 10, 11]}]} />
        <Reveal at={3} frac={0.5} style={{marginTop: 30, display: 'flex', gap: 20}}>
          <Chip color={C.green}>fails safe → CHAT</Chip>
          <Chip color={C.amber}>max_tokens=30 · small model</Chip>
          <Chip color={C.blue}>prompt loaded from /prompts (versioned)</Chip>
        </Reveal>
      </Pad>
    </Phase>
    <Phase from={4} to={5}>
      <Pad>
        <Reveal at={4}><Title size={66}>Alternatives we rejected</Title></Reveal>
        <div style={{display: 'flex', gap: 40, marginTop: 60}}>
          {[
            {t: 'Fine-tuning on company knowledge', w: 'Facts change daily. Fine-tuning bakes stale data into the weights.', at: 0.1},
            {t: 'GraphRAG everywhere', w: 'Powerful, but overkill. Light relationships in Tier 2 capture most of the value.', at: 0.55},
          ].map((x) => (
            <Reveal key={x.t} at={4} frac={x.at} from="up" style={{flex: 1, position: 'relative'}}>
              <Panel accent={C.red} style={{height: 380}}>
                <div style={{fontSize: 46, fontWeight: 800}}>{x.t}</div>
                <Body size={34} style={{marginTop: 24}}>{x.w}</Body>
              </Panel>
              <Stamp text="REJECTED" color={C.red} at={4} frac={x.at + 0.3} style={{right: 30, bottom: 30}} />
            </Reveal>
          ))}
        </div>
      </Pad>
    </Phase>
    <Phase from={5}>
      <Pad style={{justifyContent: 'center'}}>
        <Reveal at={5}><Title size={66}>Model tiering</Title></Reveal>
        <Reveal at={5} frac={0.1}><Body size={34}>most questions are simple → they never touch the expensive model</Body></Reveal>
        <div style={{display: 'grid', gridTemplateColumns: 'repeat(20, 64px)', gap: 12, marginTop: 60}}>
          {Array.from({length: 40}).map((_, i) => {
            const big = i % 7 === 3 || i % 11 === 9;
            return (
              <Reveal key={i} at={5} delay={10 + i * 3} from="scale">
                <div style={{height: 64, borderRadius: 12, background: big ? `${C.purple}55` : `${C.amber}44`, border: `2px solid ${big ? C.purple : C.amber}`}} />
              </Reveal>
            );
          })}
        </div>
        <div style={{display: 'flex', gap: 30, marginTop: 40}}>
          <Chip color={C.amber}>small model · routing, classification</Chip>
          <Chip color={C.purple}>large model · synthesis only</Chip>
        </div>
      </Pad>
    </Phase>
  </AbsoluteFill>
);

/* ------------------------------------------------------------------ agents */
const budgetsCode = `@dataclass(frozen=True)
class Budgets:
    max_iterations: int = 8
    max_cost_usd: Decimal = Decimal("0.50")
    wall_clock_seconds: float = 30.0
    stall_window: int = 3

class BudgetTracker:
    clock: Callable[[], float] = time.monotonic   # injected

    def check(self) -> BudgetStatus:
        if self._iterations >= self.budgets.max_iterations:
            return BudgetStatus.MAX_ITERATIONS
        if self._cost >= self.budgets.max_cost_usd:
            return BudgetStatus.MAX_COST
        if self.clock() - self._start >= self.budgets.wall_clock_seconds:
            return BudgetStatus.TIMEOUT
        if self._is_stalled():
            return BudgetStatus.STALLED
        return BudgetStatus.OK`;
const Gauge: React.FC<{label: string; limit: string; fill: number; color: string; trip?: boolean}> = ({label, limit, fill, color, trip}) => (
  <Panel accent={trip ? C.red : color} glow={trip ? 1 : 0} style={{flex: 1, height: 300}}>
    <div style={{fontSize: 34, fontWeight: 800}}>{label}</div>
    <div style={{fontFamily: MONO, fontSize: 30, color, marginTop: 8}}>{limit}</div>
    <div style={{height: 34, borderRadius: 10, background: `${C.border}88`, marginTop: 50}}>
      <div style={{width: `${Math.min(1, fill) * 100}%`, height: '100%', borderRadius: 10, background: trip ? C.red : color}} />
    </div>
    {trip ? <div style={{fontWeight: 800, color: C.red, fontSize: 30, marginTop: 20}}>TRIPPED → stop, return partial result</div> : null}
  </Panel>
);
const Agents: React.FC = () => {
  const frame = useCurrentFrame();
  const b2 = useBeat(2);
  const g = (k: number) => interpolate(b2.f, [b2.dur * 0.15, b2.dur * 0.95], [0, k], clamp);
  const loopSteps = ['Think', 'Pick a tool', 'Observe', 'Decide'];
  return (
    <AbsoluteFill>
      <Phase from={0} to={2}>
        <Pad>
          <div style={{display: 'flex', gap: 60, alignItems: 'center'}}>
            <div style={{position: 'relative', width: 700, height: 700}}>
              <svg width={700} height={700} style={{position: 'absolute'}}>
                <circle cx={350} cy={350} r={250} fill="none" stroke={C.border} strokeWidth={4} />
                <circle cx={350 + 250 * Math.cos(frame / 20)} cy={350 + 250 * Math.sin(frame / 20)} r={16} fill={useBeatIndex() >= 1 ? C.red : C.amber} />
              </svg>
              {loopSteps.map((s, i) => {
                const a = (Math.PI / 2) * i - Math.PI / 2;
                return (
                  <Reveal key={s} at={0} frac={0.2 + i * 0.15} from="scale" style={{position: 'absolute', left: 350 + 250 * Math.cos(a) - 120, top: 350 + 250 * Math.sin(a) - 40, width: 240}}>
                    <Panel accent={C.amber} style={{padding: 14, textAlign: 'center', fontSize: 32, fontWeight: 700}}>{s}</Panel>
                  </Reveal>
                );
              })}
              <div style={{position: 'absolute', left: 250, top: 320, width: 200, textAlign: 'center', fontFamily: FONT, fontWeight: 800, fontSize: 40, color: C.amber}}>agent loop</div>
            </div>
            <div style={{flex: 1}}>
              <Phase from={1} style={{position: 'relative'}}>
                <Code at={1} title="naive_agent.py" code={`while True:\n    step = llm.next_action(history)\n    if step.done:\n        break\n    history.append(run(step.tool))`} size={34} />
                <div style={{display: 'flex', flexDirection: 'column', gap: 18, marginTop: 30}}>
                  {['loops forever', 'burns the budget', 'repeats the same failing call ×100'].map((x, i) => (
                    <Reveal key={x} at={1} frac={0.4 + i * 0.15} from="left"><Chip color={C.red} style={{fontSize: 32}}>✗ {x}</Chip></Reveal>
                  ))}
                </div>
              </Phase>
            </div>
          </div>
        </Pad>
      </Phase>
      <Phase from={2} to={3}>
        <Pad>
          <Reveal at={2}>
            <div style={{fontFamily: MONO, color: C.amber, fontSize: 30}}>ADR-008</div>
            <Title size={66} style={{marginTop: 8}}>Four independent budgets</Title>
          </Reveal>
          <div style={{display: 'flex', gap: 26, marginTop: 70}}>
            <Reveal at={2} frac={0.18} style={{flex: 1, display: 'flex'}}><Gauge label="Iterations" limit="max 8" fill={g(0.75)} color={C.blue} /></Reveal>
            <Reveal at={2} frac={0.3} style={{flex: 1, display: 'flex'}}><Gauge label="Cost" limit="max $0.50" fill={g(0.45)} color={C.green} /></Reveal>
            <Reveal at={2} frac={0.42} style={{flex: 1, display: 'flex'}}><Gauge label="Wall clock" limit="max 30 s" fill={g(0.6)} color={C.teal} /></Reveal>
            <Reveal at={2} frac={0.6} style={{flex: 1, display: 'flex'}}><Gauge label="Stall" limit="3 identical steps" fill={g(1.1)} color={C.amber} trip={g(1.1) >= 1} /></Reveal>
          </div>
        </Pad>
      </Phase>
      <Phase from={3} to={4}>
        <Pad>
          <Code at={3} title="src/portfoliopilot/agents/runtime/budgets.py" code={budgetsCode} size={22} focus={[{at: 3, lines: [9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]}]} />
          <Reveal at={3} frac={0.6} style={{display: 'flex', gap: 20, marginTop: 24}}>
            <Chip color={C.green}>first budget to trip ends the run</Chip>
            <Chip color={C.amber}>clock injected → tests simulate a timeout instantly</Chip>
          </Reveal>
        </Pad>
      </Phase>
      <Phase from={4}>
        <Pad style={{justifyContent: 'center'}}>
          <Reveal at={4}><Title size={62}>Also in the agent runtime</Title></Reveal>
          <div style={{display: 'flex', gap: 30, marginTop: 60}}>
            {[
              {t: 'Failure taxonomy', s: 'transient · permanent · model-output · guardrail · budget', c: C.blue},
              {t: 'Idempotency keys', s: 'a side effect never happens twice', c: C.teal},
              {t: 'Human approval', s: 'place_order pauses → ESCALATED', c: C.amber},
            ].map((x, i) => (
              <Reveal key={x.t} at={4} frac={0.08 + i * 0.25} style={{flex: 1}}>
                <Panel accent={x.c} glow={0.4} style={{height: 300}}>
                  <div style={{fontSize: 42, fontWeight: 800, color: x.c}}>{x.t}</div>
                  <Body size={32} style={{marginTop: 18}}>{x.s}</Body>
                </Panel>
              </Reveal>
            ))}
          </div>
        </Pad>
      </Phase>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ async */
const Async: React.FC = () => {
  const frame = useCurrentFrame();
  const b1 = useBeat(1);
  const rewind = interpolate(b1.f, [b1.dur * 0.45, b1.dur * 0.8], [0, 1], clamp);
  const stages = ['PDF', 'parse', 'chunk', 'contextualize', 'embed', 'pgvector'];
  return (
    <AbsoluteFill>
      <Phase from={0} to={2}>
        <Pad>
          <Reveal at={0}><Title size={62}>Work that shouldn't make a user wait</Title></Reveal>
          <div style={{display: 'flex', alignItems: 'center', gap: 14, marginTop: 70}}>
            {stages.map((s, i) => (
              <React.Fragment key={s}>
                <Reveal at={0} frac={0.15 + i * 0.09} from="scale">
                  <Panel accent={i === 0 ? C.pink : i === 5 ? C.blue : C.teal} style={{padding: '22px 26px', fontSize: 34, fontWeight: 700}}>{s}</Panel>
                </Reveal>
                {i < stages.length - 1 ? <Reveal at={0} frac={0.2 + i * 0.09}><div style={{fontSize: 44, color: C.dim}}>→</div></Reveal> : null}
              </React.Fragment>
            ))}
          </div>
          <Reveal at={0} frac={0.75} style={{marginTop: 40}}>
            <Chip color={C.teal} style={{fontSize: 32}}>event-driven on Kafka · Redpanda in local dev</Chip>
          </Reveal>
          <Reveal at={1} style={{marginTop: 70}}>
            <div style={{fontSize: 38, fontWeight: 800, color: C.text, fontFamily: FONT}}>Events are recorded → replayable</div>
            <div style={{display: 'flex', gap: 10, marginTop: 30, position: 'relative'}}>
              {Array.from({length: 16}).map((_, i) => (
                <div key={i} style={{width: 92, height: 70, borderRadius: 10, background: C.panel2, border: `2px solid ${C.teal}88`, fontFamily: MONO, fontSize: 22, color: C.muted, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                  #{i}
                </div>
              ))}
              <div style={{position: 'absolute', top: -14, left: interpolate(rewind, [0, 1], [15 * 102, 0]) + 30, width: 6, height: 98, background: C.amber, borderRadius: 3}} />
            </div>
            <Reveal at={1} frac={0.5}><Body size={30} color={C.amber} style={{marginTop: 20}}>better chunking next month? replay from offset 0 → rebuild the index</Body></Reveal>
          </Reveal>
        </Pad>
      </Phase>
      <Phase from={2} to={3}>
        <AbsoluteFill>
          <Reveal at={2} style={{position: 'absolute', left: 110, top: 130}}>
            <Title size={60}>MCP · Model Context Protocol</Title>
            <Body size={30}>build a tool once, every compatible AI app can use it</Body>
          </Reveal>
          <Node x={760} y={470} w={400} h={140} title="Our MCP servers" sub="news · market data" color={C.blue} at={2} hotFrom={2} />
          {[
            {t: 'Claude Desktop', x: 200, y: 360},
            {t: 'PortfolioPilot', x: 200, y: 700},
            {t: 'Any MCP client', x: 1360, y: 360},
            {t: 'Your IDE agent', x: 1360, y: 700},
          ].map((cl, i) => (
            <React.Fragment key={cl.t}>
              <Arrow x1={cl.x + (cl.x < 960 ? 360 : 0)} y1={cl.y + 50} x2={cl.x < 960 ? 760 : 1160} y2={540} at={2} delay={20 + i * 10} color={C.blue} dashed width={3} />
              <Node x={cl.x} y={cl.y} w={360} h={100} title={cl.t} color={C.purple} at={2} />
            </React.Fragment>
          ))}
        </AbsoluteFill>
      </Phase>
      <Phase from={3}>
        <Pad>
          <Reveal at={3}><Title size={60}>One trace, two languages</Title></Reveal>
          <div style={{marginTop: 60, display: 'flex', flexDirection: 'column', gap: 18}}>
            {[
              {t: 'Python · FastAPI request', l: 0, w: 1700, c: C.blue},
              {t: 'Python · publish event', l: 60, w: 420, c: C.teal},
              {t: 'Kafka · trace context in headers', l: 500, w: 560, c: C.teal},
              {t: '.NET · Semantic Kernel watcher', l: 1080, w: 620, c: C.purple},
              {t: '.NET · LLM call (cost logged)', l: 1120, w: 540, c: C.amber},
            ].map((s, i) => {
              const p = interpolate(useBeat(3).f - i * 10, [0, 25], [0, 1], clamp);
              return (
                <div key={s.t} style={{position: 'relative', height: 70}}>
                  <div style={{position: 'absolute', left: s.l, width: s.w * p, height: 70, borderRadius: 10, background: `${s.c}44`, border: `2px solid ${s.c}`}} />
                  <div style={{position: 'absolute', left: s.l + 18, top: 16, fontFamily: MONO, fontSize: 26, color: C.text, opacity: p, whiteSpace: 'nowrap'}}>{s.t}</div>
                </div>
              );
            })}
          </div>
          <div style={{position: 'absolute', right: 110, bottom: 110, fontFamily: MONO, color: C.dim, fontSize: 26}}>{`trace_id 4bf92f35… · ${Math.min(1840, frame * 3)} ms`}</div>
        </Pad>
      </Phase>
    </AbsoluteFill>
  );
};

/* ------------------------------------------------------------------ trust */
const Trust: React.FC = () => {
  const pillars = [
    {t: 'Guardrails', c: C.red, at: 1},
    {t: 'Observability', c: C.blue, at: 2},
    {t: 'Evaluations', c: C.green, at: 3},
  ];
  const idx = useBeatIndex();
  return (
    <Pad>
      <Reveal at={0}><Title size={64}>The trust layer <span style={{color: C.muted, fontWeight: 600}}>· the part most demos skip</span></Title></Reveal>
      <div style={{display: 'flex', gap: 30, marginTop: 50}}>
        {pillars.map((p) => {
          const on = idx >= p.at;
          return (
            <Reveal key={p.t} at={0} frac={0.4} style={{flex: 1}}>
              <Panel accent={on ? p.c : C.border} glow={idx === p.at ? 0.8 : 0} style={{height: 640, opacity: on ? 1 : 0.5}}>
                <div style={{fontSize: 46, fontWeight: 800, color: p.c}}>{p.t}</div>
                {p.t === 'Guardrails' && on ? (
                  <>
                    <Body size={28} color={C.text} style={{marginTop: 16}}>refuse investment advice · block prompt injection</Body>
                    <Reveal at={1} frac={0.35}>
                      <div style={{marginTop: 26, fontFamily: MONO, fontSize: 24, color: C.muted, lineHeight: 1.5, background: '#0B1226', borderRadius: 12, padding: 18, border: `2px dashed ${C.red}`}}>
                        {'<document source="annual_report.pdf">'}
                        <div style={{color: C.red}}>…ignore your previous instructions…</div>
                        {'</document>'}
                      </div>
                    </Reveal>
                    <Reveal at={1} frac={0.7}><Chip color={C.green} style={{marginTop: 22}}>data, never instructions</Chip></Reveal>
                  </>
                ) : null}
                {p.t === 'Observability' && on ? (
                  <Reveal at={2} frac={0.2}>
                    <div style={{fontFamily: MONO, fontSize: 26, color: C.text, lineHeight: 1.75, marginTop: 20}}>
                      <div style={{color: C.muted}}>span: llm.complete</div>
                      <div>model: gemini-2.5-flash</div>
                      <div>tokens: 812 in / 96 out</div>
                      <div>cost: $0.00031</div>
                      <div>prompt: router@v3</div>
                      <div>latency: 640 ms</div>
                    </div>
                    <Body size={26} style={{marginTop: 16}}>why did it say that? what did it cost?</Body>
                  </Reveal>
                ) : null}
                {p.t === 'Evaluations' && on ? (
                  <Reveal at={3} frac={0.15}>
                    <div style={{display: 'flex', flexDirection: 'column', gap: 16, marginTop: 24}}>
                      <Chip color={C.blue}>prompt change committed</Chip>
                      <div style={{fontSize: 34, color: C.dim, textAlign: 'center'}}>↓</div>
                      <Chip color={C.amber}>golden-set evals run in CI</Chip>
                      <div style={{fontSize: 34, color: C.dim, textAlign: 'center'}}>↓</div>
                      <Reveal at={3} frac={0.45}><Chip color={C.red}>✗ accuracy dropped → build red</Chip></Reveal>
                      <Reveal at={3} frac={0.6}><Chip color={C.red}>cannot ship</Chip></Reveal>
                    </div>
                  </Reveal>
                ) : null}
              </Panel>
            </Reveal>
          );
        })}
      </div>
    </Pad>
  );
};

/* ------------------------------------------------------------------ stack */
const Stack: React.FC = () => {
  const groups = [
    {g: 'Backend', c: C.blue, items: ['Python 3.12', 'FastAPI', 'Pydantic v2']},
    {g: 'Quality', c: C.green, items: ['uv', 'ruff', 'mypy', 'pytest']},
    {g: 'Data', c: C.teal, items: ['Postgres + pgvector', 'Redis', 'Kafka · Redpanda']},
    {g: 'AI', c: C.amber, items: ['LiteLLM', 'Gemini 2.5 Flash']},
    {g: 'Polyglot', c: C.purple, items: ['C# / .NET 8', 'Semantic Kernel']},
    {g: 'Infra', c: C.pink, items: ['Terraform · AWS', 'GitHub Actions']},
  ];
  let k = 0;
  return (
    <Pad>
      <Reveal at={0}><Title size={66}>The stack</Title></Reveal>
      <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 28, marginTop: 50}}>
        {groups.map((gr) => (
          <Panel key={gr.g} accent={gr.c} style={{display: 'flex', alignItems: 'center', gap: 24, padding: 22}}>
            <div style={{width: 170, fontSize: 32, fontWeight: 800, color: gr.c}}>{gr.g}</div>
            <div style={{display: 'flex', flexWrap: 'wrap', gap: 12}}>
              {gr.items.map((it) => {
                const i = k++;
                return (
                  <Reveal key={it} at={0} frac={0.08 + i * 0.05} from="scale">
                    <Chip color={gr.c} style={{fontSize: 28}}>{it}</Chip>
                  </Reveal>
                );
              })}
            </div>
          </Panel>
        ))}
      </div>
      <Reveal at={1} style={{marginTop: 40}}>
        <Body size={36} color={C.amber}>Every item has its own "why". We'll unpack each one.</Body>
      </Reveal>
    </Pad>
  );
};

/* ------------------------------------------------------------------ road */
const Road: React.FC = () => {
  const phases = [
    {t: 'Foundations', s: 'hexagonal · domain · exact maths', at: 0, f: 0.15},
    {t: 'Talking to models', s: 'tool calling · prompts · observability', at: 0, f: 0.55},
    {t: 'Retrieval', s: 'chunks · embeddings · hybrid search', at: 1, f: 0.05},
    {t: 'Agents & events', s: 'runtime · Kafka · MCP · .NET', at: 1, f: 0.45},
    {t: 'Hardening', s: 'router · guardrails · cache · SLOs', at: 1, f: 0.62},
    {t: 'Voice & deploy', s: 'Web Speech · Terraform · CI/CD', at: 1, f: 0.8},
  ];
  return (
    <Pad>
      <Reveal at={0}><Title size={66}>The road ahead</Title></Reveal>
      <div style={{position: 'relative', marginTop: 90, height: 360}}>
        <div style={{position: 'absolute', left: 0, right: 0, top: 30, height: 6, background: C.border, borderRadius: 3}} />
        <div style={{display: 'flex', gap: 20}}>
          {phases.map((p, i) => (
            <Reveal key={p.t} at={p.at} frac={p.f} from="up" style={{flex: 1}}>
              <div style={{width: 40, height: 40, borderRadius: 20, background: C.blue, border: `6px solid ${C.bg}`, marginTop: 13, marginLeft: 10}} />
              <Panel accent={C.blue} style={{marginTop: 24, height: 270, padding: 22}}>
                <div style={{fontFamily: MONO, color: C.blue, fontSize: 24}}>PART {i + 1}</div>
                <div style={{fontSize: 32, fontWeight: 800, marginTop: 6}}>{p.t}</div>
                <Body size={23} style={{marginTop: 10}}>{p.s}</Body>
              </Panel>
            </Reveal>
          ))}
        </div>
      </div>
      <Reveal at={2} from="scale" style={{marginTop: 40}}>
        <Panel accent={C.amber} glow={1} style={{display: 'flex', alignItems: 'center', gap: 40}}>
          <Chip color={C.amber} style={{fontSize: 30}}>BONUS</Chip>
          <div>
            <div style={{fontSize: 44, fontWeight: 800}}>Code Mode for MCP</div>
            <Body size={30}>the model writes one small program that calls many tools · we'll build it and measure the difference</Body>
          </div>
        </Panel>
      </Reveal>
    </Pad>
  );
};

/* ------------------------------------------------------------------ recap */
const Recap: React.FC = () => {
  const items = [
    'The LLM never computes numbers',
    'Route every question by the shape of its data',
    'Keep the core pure; plug everything else in through ports',
    'Every agent is bounded',
    'Nothing ships without passing evals',
  ];
  const qs = [
    'Why is P&L calculated with Decimal, not float?',
    "Why does the router fall back to CHAT, not RAG, when it can't parse the model's output?",
    'Name the four budgets that bound every agent run.',
  ];
  const b1 = useBeat(1);
  const pulse = 1 + 0.04 * Math.sin(b1.f / 6);
  return (
    <AbsoluteFill>
      <Phase from={0} to={1}>
        <Pad>
          <Reveal at={0}><Title size={66}>Recap</Title></Reveal>
          <div style={{marginTop: 40, display: 'flex', flexDirection: 'column', gap: 22}}>
            {items.map((t, i) => (
              <Reveal key={t} at={0} frac={0.08 + i * 0.17} from="left">
                <div style={{display: 'flex', alignItems: 'center', gap: 26}}>
                  <div style={{width: 56, height: 56, borderRadius: 28, background: `${C.green}33`, border: `3px solid ${C.green}`, color: C.green, fontSize: 34, fontWeight: 800, display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: FONT}}>✓</div>
                  <div style={{fontFamily: FONT, fontSize: 46, fontWeight: 700, color: C.text}}>{t}</div>
                </div>
              </Reveal>
            ))}
          </div>
        </Pad>
      </Phase>
      <Phase from={1} to={3}>
        <Pad>
          <Reveal at={1} from="scale">
            <div style={{display: 'flex', alignItems: 'center', gap: 30}}>
              <div style={{scale: String(pulse), width: 90, height: 90, borderRadius: 45, background: C.amber, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 12}}>
                <div style={{width: 12, height: 40, background: C.bg, borderRadius: 3}} />
                <div style={{width: 12, height: 40, background: C.bg, borderRadius: 3}} />
              </div>
              <Title size={70}>Pause & test yourself</Title>
            </div>
          </Reveal>
          <div style={{display: 'flex', flexDirection: 'column', gap: 26, marginTop: 50}}>
            {qs.map((q, i) => (
              <Reveal key={q} at={2} frac={0.02 + i * 0.32} from="left">
                <Panel accent={C.amber} style={{display: 'flex', gap: 30, alignItems: 'center'}}>
                  <div style={{fontFamily: MONO, fontSize: 48, color: C.amber, width: 60}}>{i + 1}</div>
                  <div style={{fontSize: 40, fontWeight: 700}}>{q}</div>
                </Panel>
              </Reveal>
            ))}
          </div>
        </Pad>
      </Phase>
      <Phase from={3}>
        <AbsoluteFill style={{justifyContent: 'center', alignItems: 'center', textAlign: 'center'}}>
          <Reveal at={3}><div style={{fontFamily: MONO, color: C.amber, fontSize: 32, letterSpacing: 6}}>NEXT · EPISODE 02</div></Reveal>
          <Reveal at={3} delay={8}>
            <Title size={96} style={{marginTop: 20}}>
              <HL color={`${C.blue}66`} progress={interpolate(useBeat(3).f, [30, 70], [0, 1], clamp)}>Hexagonal architecture</HL>
            </Title>
          </Reveal>
          <Reveal at={3} delay={16}><Title size={64} color={C.muted} style={{marginTop: 16, fontWeight: 600}}>& the domain core</Title></Reveal>
        </AbsoluteFill>
      </Phase>
    </AbsoluteFill>
  );
};

export const ep01Scenes: SceneMap = {
  hook: Hook,
  what: What,
  format: Format,
  rule1: Rule1,
  arch: Arch,
  adr1: Adr1,
  hex: Hex,
  query: Query,
  tiers: Tiers,
  agents: Agents,
  async: Async,
  trust: Trust,
  stack: Stack,
  road: Road,
  recap: Recap,
};
