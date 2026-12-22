import React from 'react';
import { interpolate } from 'remotion';
import { BEAT_FRAMES } from './beat';

export type SceneProps = { frame: number; shot?: number };

const at = (frame: number, beat: number, dur = 14) =>
  interpolate(frame, [beat * BEAT_FRAMES, beat * BEAT_FRAMES + dur], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

/** 画布：1280×230。每个「视图」都是一套完整构图（不做裁切式取景） */
const S: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <svg width={1280} height={230} viewBox="0 0 1280 230" style={{ overflow: 'visible', display: 'block' }}>
    <defs>
      <linearGradient id="gGold" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#f0d693" /><stop offset="45%" stopColor="#c9a45c" /><stop offset="100%" stopColor="#8a6d34" />
      </linearGradient>
      <linearGradient id="gPaper" x1="0" y1="0" x2="0.2" y2="1">
        <stop offset="0%" stopColor="#f4e9cd" /><stop offset="60%" stopColor="#e6d9bd" /><stop offset="100%" stopColor="#cfbf9c" />
      </linearGradient>
      <linearGradient id="gScreen" x1="0" y1="0" x2="0.8" y2="1">
        <stop offset="0%" stopColor="#22314d" /><stop offset="55%" stopColor="#0e1728" /><stop offset="100%" stopColor="#070c16" />
      </linearGradient>
      <linearGradient id="gShell" x1="0" y1="0" x2="0.4" y2="1">
        <stop offset="0%" stopColor="#2a3549" /><stop offset="100%" stopColor="#161d2b" />
      </linearGradient>
      <radialGradient id="gGlow" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#ffd98a" stopOpacity="0.85" /><stop offset="45%" stopColor="#d4a84e" stopOpacity="0.3" /><stop offset="100%" stopColor="#d4a84e" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="gFlame" cx="50%" cy="70%" r="60%">
        <stop offset="0%" stopColor="#fff4cf" /><stop offset="45%" stopColor="#ffc860" /><stop offset="100%" stopColor="#e07b2a" stopOpacity="0.6" />
      </radialGradient>
      {/* 水：冷色（灾难场景不用暖金），带波光 */}
      <linearGradient id="gWater" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#7d93ad" stopOpacity="0.55" />
        <stop offset="45%" stopColor="#42536b" stopOpacity="0.5" />
        <stop offset="100%" stopColor="#1d2836" stopOpacity="0.6" />
      </linearGradient>
      <linearGradient id="gGreen" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#3fa87a" /><stop offset="100%" stopColor="#1c5c3e" />
      </linearGradient>
      <linearGradient id="gWax" x1="0" y1="0" x2="0.6" y2="1">
        <stop offset="0%" stopColor="#c8463a" /><stop offset="100%" stopColor="#8d2419" />
      </linearGradient>
      <radialGradient id="gLantern" cx="42%" cy="38%" r="62%">
        <stop offset="0%" stopColor="#e8735f" /><stop offset="55%" stopColor="#bd3327" /><stop offset="100%" stopColor="#7d1d15" />
      </radialGradient>
      <filter id="fBlurSm" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="3.2" /></filter>
    </defs>
    {children}
  </svg>
);

type P = { x?: number; y?: number; s?: number; o?: number };

const Glow: React.FC<{ x: number; y: number; r: number; o?: number }> = ({ x, y, r, o = 1 }) => (
  <circle cx={x} cy={y} r={r} fill="url(#gGlow)" opacity={o} />
);

/** 大屁股电视 */
const Tv: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={34} width={306} height={172} rx={20} fill="url(#gShell)" stroke="#3a4a66" strokeWidth={1.6} />
    <rect x={22} y={56} width={222} height={128} rx={28} fill="url(#gScreen)" stroke="#3a4a66" strokeWidth={1.4} />
    <path d="M40 178 L146 60 L172 60 L74 178 Z" fill="#9fc4ff" opacity={0.07} />
    <circle cx={268} cy={92} r={9} fill="#2b3648" stroke="#54637f" strokeWidth={1} />
    <circle cx={268} cy={122} r={9} fill="#2b3648" stroke="#54637f" strokeWidth={1} />
    <circle cx={268} cy={152} r={9} fill="#2b3648" stroke="#54637f" strokeWidth={1} />
    <line x1={92} y1={34} x2={52} y2={0} stroke="url(#gGold)" strokeWidth={3} />
    <line x1={122} y1={34} x2={162} y2={0} stroke="url(#gGold)" strokeWidth={3} />
    <circle cx={52} cy={-2} r={5} fill="#d4af5e" />
    <circle cx={162} cy={-2} r={5} fill="#d4af5e" />
  </g>
);

/** 纸质挂历 */
const Calendar: React.FC<P & { year?: string }> = ({ x = 0, y = 0, s = 1, o = 1, year = '1993' }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={3} y={6} width={200} height={192} rx={8} fill="#000" opacity={0.45} filter="url(#fBlurSm)" />
    <rect x={0} y={0} width={200} height={192} rx={8} fill="url(#gPaper)" stroke="#b9a37a" strokeWidth={1} />
    <rect x={0} y={0} width={200} height={46} rx={8} fill="#a03428" opacity={0.9} />
    <text x={100} y={32} textAnchor="middle" fill="#f7ecd2" fontSize={23} fontFamily="'Segoe UI',sans-serif">{year}</text>
    {Array.from({ length: 4 }).map((_, r) =>
      Array.from({ length: 4 }).map((_, c) => (
        <rect key={`${r}-${c}`} x={16 + c * 45} y={62 + r * 30} width={30} height={20} rx={3}
          fill={r === 1 && c === 2 ? '#c9a45c' : '#d9c9a5'} opacity={r === 1 && c === 2 ? 0.95 : 0.62} />
      ))
    )}
  </g>
);

/** 胶片条 */
const FilmStrip: React.FC<P & { n?: number }> = ({ x = 0, y = 0, s = 1, o = 1, n = 10 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    {Array.from({ length: n }).map((_, i) => (
      <g key={i}>
        <rect x={i * 23} y={0} width={18} height={34} rx={3} fill="#2a3446" stroke="#46536b" strokeWidth={1} />
        <rect x={i * 23 + 4} y={5} width={10} height={24} rx={2} fill="#8fa6c8" opacity={0.25} />
      </g>
    ))}
  </g>
);

/** 纸卡 */
const Paper: React.FC<P & { w: number; h: number; rx?: number; children?: React.ReactNode }> = ({ x = 0, y = 0, s = 1, o = 1, w, h, rx = 8, children }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={3} width={w} height={h} rx={rx} fill="#000" opacity={0.4} filter="url(#fBlurSm)" />
    <rect x={0} y={0} width={w} height={h} rx={rx} fill="url(#gPaper)" stroke="#b9a37a" strokeWidth={1} />
    <rect x={1.5} y={1.5} width={w - 3} height={h * 0.26} rx={rx} fill="#fff" opacity={0.2} />
    {children}
  </g>
);

/** 红灯笼（1997 举国同庆，替代电视元素以避开重复） */
const Lantern: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <Glow x={0} y={0} r={96} o={0.55} />
    <rect x={-16} y={-70} width={32} height={11} rx={3} fill="url(#gGold)" />
    <ellipse rx={46} ry={56} fill="url(#gLantern)" stroke="#e8b98f" strokeWidth={1.1} />
    {[-22, 0, 22].map((dx) => (
      <path key={dx} d={`M${dx} -50 q${dx * 0.28} 50 0 100`} fill="none" stroke="#e8b98f" strokeWidth={0.9} opacity={0.45} />
    ))}
    <rect x={-16} y={58} width={32} height={11} rx={3} fill="url(#gGold)" />
    {[-8, 0, 8].map((dx) => <line key={dx} x1={dx} y1={69} x2={dx} y2={96} stroke="#d8a24e" strokeWidth={1.6} />)}
    <text x={0} y={14} textAnchor="middle" fill="#ffe9c9" fontSize={26} fontFamily="'Microsoft YaHei',sans-serif" opacity={0.55}>庆</text>
  </g>
);

/** 翻牌数字（1999 千年虫，替代显示器） */
const FlipClock: React.FC<P & { flip: number }> = ({ x = 0, y = 0, s = 1, o = 1, flip }) => {
  const to2000 = flip > 0.5;
  const digits = to2000 ? ['2', '0', '0', '0'] : ['1', '9', '9', '9'];
  const f = Math.abs(flip - 0.5) * 2;              // 翻转过程的可视化
  return (
    <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
      {digits.map((d, i) => (
        <g key={i} transform={`translate(${i * 78},0)`}>
          <rect width={68} height={104} rx={8} fill="#141d2e" stroke="url(#gGold)" strokeWidth={1.6} />
          <line x1={0} y1={52} x2={68} y2={52} stroke="#2a3446" strokeWidth={1.4} />
          <text x={34} y={72} textAnchor="middle" fill="#f0d693" fontSize={56} fontFamily="'Segoe UI',sans-serif"
            transform={`translate(34,52) scale(1,${Math.max(0.15, f) * (to2000 ? 1 : -1)}) translate(-34,-52)`}>{d}</text>
        </g>
      ))}
    </g>
  );
};
/** 屏幕 */
const Panel: React.FC<P & { w: number; h: number; rx?: number }> = ({ x = 0, y = 0, s = 1, o = 1, w, h, rx = 6 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={w} height={h} rx={rx} fill="url(#gScreen)" stroke="#3a4a66" strokeWidth={1.4} />
    <path d={`M6 ${h - 4} L${w * 0.55} 4 L${w * 0.72} 4 L${w * 0.2} ${h - 4} Z`} fill="#9fc4ff" opacity={0.07} />
  </g>
);

const Seal: React.FC<P & { r?: number }> = ({ x = 0, y = 0, s = 1, o = 1, r = 17 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <circle r={r} fill="url(#gWax)" />
    <circle r={r * 0.72} fill="none" stroke="#f0c9b8" strokeWidth={0.8} opacity={0.35} />
  </g>
);

const Candle: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <Glow x={0} y={0} r={118} o={0.9} />
    <rect x={-24} y={-8} width={48} height={104} rx={7} fill="#f3ead6" />
    <rect x={-24} y={-8} width={20} height={104} rx={7} fill="#fff" opacity={0.35} />
    <rect x={-24} y={-8} width={48} height={16} rx={7} fill="#d8c9ac" opacity={0.7} />
    <line x1={0} y1={-8} x2={0} y2={-20} stroke="#4a4030" strokeWidth={2} />
    <ellipse cx={0} cy={-30} rx={9} ry={15} fill="url(#gFlame)" filter="url(#fBlurSm)" />
    <ellipse cx={0} cy={-28} rx={4.5} ry={9} fill="#fff6d8" />
  </g>
);

const Stopwatch: React.FC<P & { swing: number }> = ({ x = 0, y = 0, s = 1, o = 1, swing }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <circle r={60} fill="#1a2233" stroke="url(#gGold)" strokeWidth={3} />
    <circle r={50} fill="none" stroke="#3a4a66" strokeWidth={1} />
    {Array.from({ length: 12 }).map((_, i) => {
      const a = (i / 12) * Math.PI * 2;
      return <line key={i} x1={Math.cos(a) * 42} y1={Math.sin(a) * 42} x2={Math.cos(a) * 49} y2={Math.sin(a) * 49} stroke="#8d93a3" strokeWidth={1.4} />;
    })}
    <line x1={0} y1={0} x2={Math.cos(-1.2 + swing * 0.25) * 36} y2={Math.sin(-1.2 + swing * 0.25) * 36} stroke="#f0ead8" strokeWidth={2.6} />
    <circle r={4} fill="#d4af5e" />
    <rect x={-9} y={-72} width={18} height={12} rx={3} fill="url(#gGold)" />
  </g>
);

const Mask: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <path d="M0 46 q0 -46 74 -46 q74 0 74 46 v74 q-74 18 -148 0 z" fill="#eef2f7" opacity={0.92} />
    <path d="M0 46 q0 -46 74 -46 q74 0 74 46" fill="none" stroke="#b9c4d2" strokeWidth={1.4} />
    {[0, 1, 2].map((i) => (
      <path key={i} d={`M${14 + i * 6} ${66 + i * 22} q60 ${i % 2 ? 10 : -8} 120 0`} fill="none" stroke="#c6cfdb" strokeWidth={1.2} />
    ))}
    <path d="M-4 40 q-42 -8 -66 -20" fill="none" stroke="#cfd8e4" strokeWidth={2.4} />
    <path d="M152 40 q42 -8 66 -20" fill="none" stroke="#cfd8e4" strokeWidth={2.4} />
  </g>
);

const Thermometer: React.FC<P & { w: number }> = ({ x = 0, y = 0, s = 1, o = 1, w }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={32} height={158} rx={16} fill="#dfe7f2" opacity={0.16} stroke="#9fb0c8" strokeWidth={1.6} />
    <circle cx={16} cy={176} r={21} fill="#dfe7f2" opacity={0.16} stroke="#9fb0c8" strokeWidth={1.6} />
    <rect x={10} y={176 - 150 * w} width={12} height={150 * w} rx={6} fill="#c8463a" />
    <circle cx={16} cy={176} r={15} fill="#c8463a" />
    {[36, 38].map((v, i) => (
      <g key={v}>
        <line x1={32} y1={166 - i * 52} x2={46} y2={166 - i * 52} stroke="#8d93a3" strokeWidth={1.4} />
        <text x={52} y={171 - i * 52} fill="#8d93a3" fontSize={12} fontFamily="'Segoe UI',sans-serif">{v}</text>
      </g>
    ))}
  </g>
);

/* ═══════ 1993 ═══════ */
const Crt1993V0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={400} y={112} r={200} o={at(frame, 0) * 0.45} />
    <Tv x={250} y={20} o={at(frame, 0)} />
    <Calendar x={700} y={16} o={at(frame, 2)} />
    <FilmStrip x={40} y={168} o={at(frame, 3.5)} />
  </S>
);
const Crt1993V1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={250} o={0.55} />
    <Tv x={447} y={16} s={1.25} o={at(frame, 0)} />
  </S>
);
const Crt1993V2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={210} o={at(frame, 0.5) * 0.4} />
    <Calendar x={535} y={10} s={1.05} o={at(frame, 0.5)} />
    <FilmStrip x={150} y={188} o={at(frame, 2)} />
  </S>
);

/* ═══════ 1997 ═══════ */
const Levee: React.FC<{ w: number; x?: number }> = ({ w, x = 330 }) => (
  <g>
    <rect x={x} y={26} width={620} height={186} rx={10} fill="#0b1220" opacity={0.5} stroke="#2a3446" strokeWidth={1} />
    <rect x={x} y={212 - 170 * w} width={360} height={170 * w} fill="url(#gWater)" />
    <path d={`M${x} ${212 - 170 * w} h360`} stroke="#b9cbdd" strokeWidth={2.2} opacity={0.85} />
    {[0, 1, 2, 3].map((i) => (
      <path key={i} d={`M${x + 26 + i * 92} ${212 - 170 * w + 30 + (i % 2) * 16} h72`} stroke="#cfdcea" strokeWidth={1.3} opacity={0.4} />
    ))}
    {Array.from({ length: 12 }).map((_, i) => {
      const col = i % 4, row = Math.floor(i / 4);
      return <rect key={i} x={x + 376 + col * 62} y={180 - row * 26} width={54} height={24} rx={7} fill="#8b7a5c" stroke="#c0a978" strokeWidth={1.1} />;
    })}
  </g>
);
/* 1997：严格按情绪分画面 —— 回归（喜：灯笼 / 夜空烟花）与洪水（灾：堤坝 / 巷子积水）绝不同框 */
const Tv1997V0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Lantern x={400} y={112} s={1.05} o={at(frame, 0)} />
    <Lantern x={640} y={104} s={1.28} o={at(frame, 0.8)} />
    <Lantern x={880} y={112} s={1.05} o={at(frame, 1.6)} />
    {/* 街头人群剪影：举旗欢呼（呼应"大人们都很开心"） */}
    {[[250, 214, 0.9, 0], [520, 220, 1.05, 1], [760, 218, 0.98, 0], [1010, 213, 0.92, 1]].map((c, i) => {
      const swing = Math.sin(frame / 5.5 + i * 2.2);
      return (
        <g key={i} transform={'translate(' + c[0] + ',' + (c[1] + Math.sin(frame / 7.5 + i * 1.6) * 2.5) + ') scale(' + c[2] + ')'} opacity={at(frame, 1.4 + i * 0.3) * 0.95}>
          {i % 2 === 1 ? (
            <g transform={'translate(26,-30)'}>
              <line x1={0} y1={0} x2={0} y2={-46} stroke="#8a6d34" strokeWidth={2.6} />
              <path d={'M0 -44 q20 ' + (5 + Math.sin(frame / 5 + i) * 5) + ' 40 ' + (Math.sin(frame / 5 + i) * 3) + ' l0 28 q-20 -5 -40 0 z'} fill="#b0392e" opacity={0.9} />
            </g>
          ) : null}
          <circle cx={0} cy={-30} r={11} fill="#161e30" />
          <path d="M-20 2 q0 -24 20 -24 q20 0 20 24 z" fill="#161e30" />
          <g stroke="#161e30" strokeWidth={8} strokeLinecap="round">
            <line x1={-15} y1={-16} x2={-27 - swing * 4} y2={-44 - Math.abs(swing) * 9} />
            <line x1={15} y1={-16} x2={27 + swing * 4} y2={-44 - Math.abs(swing) * 9} />
          </g>
        </g>
      );
    })}
  </S>
);
const Tv1997V1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Lantern x={250} y={116} s={0.9} o={at(frame, 0)} />
    <Lantern x={400} y={108} s={1.02} o={at(frame, 0.6)} />
    <g opacity={at(frame, 1.2)}>
      {Array.from({ length: 26 }).map((_, i) => {
        const p = (frame * 1.1 + i * 27) % 180;
        return <circle key={i} cx={760 + (i % 6) * 62} cy={200 - p} r={2.6} fill="#efd08a" opacity={0.8 * (1 - p / 200)} />;
      })}
    </g>
  </S>
);
const Tv1997V2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Levee w={at(frame, 0.8)} />
  </S>
);
/** 洪水街景：巷子里涨起来的水（与灯笼完全分开的灾难画面） */
const Tv1997V3: React.FC<SceneProps> = ({ frame }) => {
  const w = at(frame, 0.6);
  return (
    <S>
      <g opacity={1}>
        {Array.from({ length: 5 }).map((_, i) => (
          <rect key={i} x={180 + i * 210} y={20} width={170} height={192} rx={4}
            fill="#141d2e" opacity={0.55} stroke="#2a3446" strokeWidth={1} />
        ))}
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <rect x={205 + i * 210} y={44} width={52} height={62} rx={3} fill="#1d2740" stroke="#3a4a66" strokeWidth={1} />
            <rect x={285 + i * 210} y={44} width={44} height={62} rx={3} fill="#1d2740" stroke="#3a4a66" strokeWidth={1} />
          </g>
        ))}
        <rect x={150} y={212 - 96 * w} width={980} height={96 * w} fill="url(#gWater)" />
        <path d={`M150 ${212 - 96 * w} h980`} stroke="#b9cbdd" strokeWidth={2.2} opacity={0.85} />
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <path key={i} d={`M${190 + i * 170} ${212 - 96 * w + 26 + (i % 2) * 12} h96`} stroke="#cfdcea" strokeWidth={1.3} opacity={0.38} />
        ))}
      </g>
    </S>
  );
};

/* ═══════ 1999 ═══════ */
const Crt999: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={310} height={192} rx={12} fill="url(#gShell)" stroke="#46536b" strokeWidth={1.6} />
    <Panel x={20} y={18} w={270} h={132} />
    <text x={155} y={104} textAnchor="middle" fill="url(#gGold)" fontSize={44} fontFamily="'Segoe UI',sans-serif">1999</text>
    <rect x={120} y={160} width={70} height={16} rx={5} fill="#2b3648" />
  </g>
);
const Y2KV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={500} y={112} r={200} o={at(frame, 0) * 0.4} />
    <FlipClock x={250} y={56} s={0.86} o={at(frame, 0)} flip={at(frame, 2.4)} />
    <g opacity={at(frame, 1.6)}>
      <text x={740} y={118} fill="#f0ead8" fontSize={42} fontFamily="'Segoe UI',sans-serif">→ 2000</text>
    </g>
    <g opacity={at(frame, 3)} transform="translate(250,116)">
      <ellipse rx={26} ry={16} fill="#5b6b52" stroke="#93a67f" strokeWidth={1.2} />
      <ellipse cx={-9} cy={-4} rx={11} ry={7} fill="#7c8f6d" opacity={0.85} />
      <circle cx={-22} cy={-9} r={4} fill="#a9bb92" />
    </g>
  </S>
);
const Y2KV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={240} o={0.4} />
    <FlipClock x={520} y={58} s={1.02} o={1} flip={at(frame, 0.8)} />
  </S>
);
const Y2KV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={126} r={140} o={at(frame, 0) * 0.32} />
    {Array.from({ length: 30 }).map((_, i) => {
      const p = (frame * 1.5 + i * 19) % 175;
      return <circle key={i} cx={200 + (i % 10) * 100} cy={200 - p} r={2.8} fill="#f0d693" opacity={0.85 * (1 - p / 200)} />;
    })}
    <g transform="translate(640,120)">
      <ellipse rx={40} ry={25} fill="#5b6b52" stroke="#93a67f" strokeWidth={1.6} opacity={at(frame, 1.2)} />
      <ellipse cx={-14} cy={-6} rx={17} ry={11} fill="#7c8f6d" opacity={0.85 * at(frame, 1.2)} />
      <circle cx={-34} cy={-14} r={6} fill="#a9bb92" opacity={at(frame, 1.2)} />
    </g>
  </S>
);

/* ═══════ 2001 ═══════ */
const Rings: React.FC<{ x: number; y: number; s?: number; o?: number }> = ({ x, y, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    {([[-58, 0], [-28, 24], [2, 0], [32, 24], [62, 0]] as [number, number][]).map(([dx, dy], i) => (
      <circle key={i} cx={dx} cy={dy} r={26} fill="none" stroke="url(#gGold)" strokeWidth={3.4} />
    ))}
  </g>
);
const BeijingPlate: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <Paper x={x} y={y} s={s} o={o} w={300} h={96} rx={10}>
    <text x={150} y={50} textAnchor="middle" fill="#5a4520" fontSize={26} fontFamily="'Segoe UI',sans-serif" letterSpacing={3}>BEIJING</text>
    <text x={150} y={78} textAnchor="middle" fill="#8a7450" fontSize={14} fontFamily="'Segoe UI',sans-serif">13 JULY 2001</text>
  </Paper>
);
const Sparkles: React.FC<{ frame: number; x: number; n: number; o: number }> = ({ frame, x, n, o }) => (
  <g opacity={o}>
    {Array.from({ length: n }).map((_, i) => {
      const p = (frame * 0.9 + i * 23) % 190;
      return <circle key={i} cx={x + (i % 6) * 40} cy={206 - p} r={2.4} fill="#e9c877" opacity={0.7 * (1 - p / 200)} />;
    })}
  </g>
);
const BidV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={420} y={112} r={200} o={at(frame, 0) * 0.55} />
    <Rings x={400} y={96} o={at(frame, 0)} />
    <BeijingPlate x={640} y={62} o={at(frame, 1.5)} />
    <Sparkles frame={frame} x={1000} n={22} o={at(frame, 3)} />
  </S>
);
const BidV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={260} o={0.6} />
    <Rings x={640} y={100} s={1.45} o={at(frame, 0)} />
  </S>
);
const BidV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <BeijingPlate x={490} y={34} o={at(frame, 0.4)} />
    <Sparkles frame={frame} x={860} n={16} o={at(frame, 2)} />
  </S>
);

/* ═══════ 2003 ═══════ */
const SarsV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={430} y={112} r={180} o={at(frame, 0) * 0.32} />
    <Thermometer x={400} y={0} w={at(frame, 1)} o={at(frame, 0)} />
    <Mask x={720} y={44} o={at(frame, 2.5)} />
  </S>
);
const SarsV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={200} o={0.35} />
    <Thermometer x={610} y={2} s={1.08} w={at(frame, 0.5)} o={1} />
  </S>
);
const SarsV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={200} o={0.3} />
    <Mask x={566} y={30} s={1.3} o={at(frame, 0.4)} />
  </S>
);

/* ═══════ 2004 ═══════ */
const Runway: React.FC<{ o: number }> = ({ o }) => (
  <g opacity={o}>
    <path d="M180 60 L1100 30 L1100 210 L180 180 Z" fill="#2a3446" opacity={0.32} />
    {[0, 1, 2, 3, 4].map((i) => (
      <path key={i} d={`M${190 + i * 6} ${72 + i * 22} L${1090} ${44 + i * 36}`} stroke="url(#gGold)" strokeWidth={1.1} opacity={0.4} />
    ))}
    {[0, 1, 2, 3, 4, 5, 6, 7].map((i) => (
      <rect key={i} x={320 + i * 96} y={40 + i * 9} width={16} height={150} fill="#c9a45c" opacity={0.05} />
    ))}
  </g>
);
const Hurdles: React.FC<{ o: number }> = ({ o }) => (
  <g opacity={o}>
    {[0, 1, 2].map((i) => (
      <g key={i} transform={`translate(${430 + i * 220},${86 + i * 18})`}>
        <rect x={0} y={0} width={4} height={46} fill="#9fb0c8" opacity={0.85} />
        <rect x={54} y={0} width={4} height={46} fill="#9fb0c8" opacity={0.85} />
        <rect x={-2} y={0} width={62} height={7} rx={2} fill="url(#gGold)" />
      </g>
    ))}
  </g>
);
/* 2004：把秒表与 12.88 收紧到画面中部，避免侧栏版式下左侧留空 / 数据被裁 */
const LiuV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={830} y={108} r={150} o={at(frame, 1.5) * 0.42} />
    <Runway o={at(frame, 0)} />
    <Hurdles o={at(frame, 1.2)} />
    <Stopwatch x={820} y={96} s={0.86} swing={Math.sin(frame / 7)} o={at(frame, 1.5)} />
    <text x={820} y={200} textAnchor="middle" fill="url(#gGold)" fontSize={28} fontFamily="'Segoe UI',sans-serif">12.88</text>
  </S>
);
const LiuV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={600} y={112} r={220} o={0.45} />
    <Stopwatch x={560} y={104} s={1.05} swing={Math.sin(frame / 7)} o={1} />
    <text x={780} y={96} fill="url(#gGold)" fontSize={40} fontFamily="'Segoe UI',sans-serif">12.88</text>
  </S>
);
const LiuV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Runway o={0.9} />
    <Hurdles o={1} />
  </S>
);

/* ═══════ 2008 ═══════ */
/* 2008：默哀（悲：蜡烛）与奥运（喜：鸟巢 / 脚印烟花）分成两组视图，绝不混用 */
const FireworksV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Candle x={640} y={112} s={1.15} o={at(frame, 0, 20)} />
  </S>
);
const FireworksV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Candle x={430} y={112} s={0.95} o={at(frame, 0, 20)} />
    <Candle x={640} y={104} s={1.2} o={at(frame, 0.7, 20)} />
    <Candle x={850} y={112} s={0.95} o={at(frame, 1.4, 20)} />
  </S>
);
/** 奥运夜：鸟巢轮廓 + 开幕时刻 20:08（喜庆，无任何哀悼元素） */
const FireworksV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={126} r={140} o={at(frame, 0) * 0.35} />
    <path d="M420 200 q220 -150 440 0" fill="none" stroke="url(#gGold)" strokeWidth={2.4} />
    <path d="M440 200 q200 -126 400 0" fill="none" stroke="url(#gGold)" strokeWidth={1.4} opacity={0.6} />
    {Array.from({ length: 26 }).map((_, i) => {
      const x = 430 + i * 17;
      const y = 200 - Math.sin(((x - 420) / 440) * Math.PI) * 132;
      return <line key={i} x1={x} y1={y} x2={x} y2={200} stroke="#c9a45c" strokeWidth={1} opacity={0.28} />;
    })}
    <text x={640} y={70} textAnchor="middle" fill="#f0d693" fontSize={44} fontFamily="'Segoe UI',sans-serif" letterSpacing={4}>20:08</text>
  </S>
);
const FireworksV3: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <path d="M140 196 Q640 40 1140 196" fill="none" stroke="#46536b" strokeWidth={1.2} opacity={0.55} />
    {Array.from({ length: 29 }).map((_, i) => {
      const p = i / 28;
      const cx = 140 + p * 1000, cy = 186 - Math.sin(p * Math.PI) * 112;
      return (
        <g key={i} opacity={at(frame, 0.4 + i * 0.3, 6)}>
          <circle cx={cx} cy={cy} r={22} fill="url(#gGlow)" opacity={0.5} />
          <ellipse cx={cx} cy={cy} rx={9} ry={5.4} fill="#f0d693" />
        </g>
      );
    })}
  </S>
);
const FireworksV4: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={140} r={150} o={0.3} />
    <path d="M260 200 q380 -190 760 0" fill="none" stroke="url(#gGold)" strokeWidth={2} opacity={0.7} />
    {Array.from({ length: 29 }).map((_, i) => {
      const p = i / 28;
      const cx = 300 + p * 680, cy = 176 - Math.sin(p * Math.PI) * 96;
      return (
        <g key={i} opacity={at(frame, 0.3 + i * 0.22, 5)}>
          <circle cx={cx} cy={cy} r={19} fill="url(#gGlow)" opacity={0.7} />
          <ellipse cx={cx} cy={cy} rx={8.5} ry={5.2} fill="#f8e8bb" />
        </g>
      );
    })}
  </S>
);

/* ═══════ 2009 ═══════ */
const FarmCard: React.FC<P & { pick: number }> = ({ x = 0, y = 0, s = 1, o = 1, pick }) => (
  <Paper x={x} y={y} s={s} o={o} w={340} h={200}>
    {Array.from({ length: 3 }).map((_, r) =>
      Array.from({ length: 4 }).map((_, c) => {
        const empty = (r * 4 + c) % 5 === pick;
        return (
          <g key={`${r}-${c}`}>
            <rect x={20 + c * 78} y={20 + r * 58} width={64} height={48} rx={6} fill="#b99f6d" opacity={empty ? 0.22 : 0.5} />
            {!empty && (
              <g transform={`translate(${52 + c * 78},${44 + r * 58})`}>
                <circle r={8} fill="#6f9a4e" /><circle cx={9} cy={-3} r={6} fill="#8dbb63" /><circle cx={-9} cy={-2} r={5.4} fill="#7fae57" />
              </g>
            )}
          </g>
        );
      })
    )}
    <rect x={300} y={-12} width={92} height={40} rx={6} fill="#f4e9cd" stroke="#b9a37a" />
    <text x={346} y={15} textAnchor="middle" fill="#8d2419" fontSize={19} fontFamily="'Microsoft YaHei',sans-serif">偷菜</text>
    <Seal x={42} y={186} />
  </Paper>
);
const QqFarmV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={520} y={112} r={190} o={at(frame, 0) * 0.3} />
    <FarmCard x={300} y={14} o={at(frame, 0)} pick={Math.floor(frame / 22) % 5} />
    <Paper x={690} y={40} w={230} h={74} rx={8} o={at(frame, 1.5)}>
      <circle cx={30} cy={37} r={20} fill="#3fa87a" opacity={0.85} />
      <text x={30} y={43} textAnchor="middle" fill="#eafaf0" fontSize={13} fontFamily="'Segoe UI',sans-serif">QQ</text>
    </Paper>
  </S>
);
const QqFarmV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={220} o={0.3} />
    <FarmCard x={470} y={14} s={1.05} o={1} pick={Math.floor(frame / 22) % 5} />
  </S>
);
const QqFarmV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Paper x={330} y={40} w={340} h={130} rx={8} o={at(frame, 0.4)}>
      <circle cx={60} cy={64} r={32} fill="#3fa87a" opacity={0.85} />
      <text x={60} y={72} textAnchor="middle" fill="#eafaf0" fontSize={18} fontFamily="'Segoe UI',sans-serif">QQ</text>
    </Paper>
    <Seal x={730} y={150} r={24} o={at(frame, 1.6)} />
  </S>
);

/* ═══════ 2010 ═══════ */
const Pavilion: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={330} height={180} rx={14} fill="#1a2233" stroke="#46536b" strokeWidth={1.4} />
    <path d="M20 152 Q165 -12 310 152" fill="none" stroke="url(#gGold)" strokeWidth={2.6} />
    <text x={165} y={44} textAnchor="middle" fill="#f0d693" fontSize={17} fontFamily="'Segoe UI',sans-serif" letterSpacing={5}>EXPO 2010</text>
  </g>
);
const Fence: React.FC<{ x: number; n: number; o: number }> = ({ x, n, o }) => (
  <g opacity={o}>
    {Array.from({ length: n }).map((_, i) => (
      <g key={i}>
        <rect x={x + i * 108} y={44} width={2.4} height={150} fill="#8d93a3" opacity={0.5} />
        <rect x={x + i * 108} y={44} width={108} height={2.4} fill="#8d93a3" opacity={0.4} />
      </g>
    ))}
  </g>
);
const ExpoV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={400} y={112} r={190} o={at(frame, 0) * 0.4} />
    <Pavilion x={250} y={30} o={at(frame, 0)} />
    <Fence x={640} n={6} o={at(frame, 1.5)} />
  </S>
);
const ExpoV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={240} o={0.42} />
    <Pavilion x={475} y={24} s={1.05} o={1} />
    <path d="M495 176 Q640 12 785 176" fill="none" stroke="url(#gGold)" strokeWidth={1.4} opacity={0.5} />
  </S>
);
const ExpoV2: React.FC<SceneProps> = ({ frame }) => {
  const scan = interpolate((frame % 70) / 70, [0, 1], [0, 1]);
  return (
    <S>
      <Fence x={340} n={6} o={1} />
      <rect x={340} y={196} width={648} height={3} fill="#2a3446" />
      <rect x={340} y={196} width={648 * scan} height={3} fill="url(#gGold)" />
    </S>
  );
};

/* ═══════ 2012 ═══════ */
const DecCalendar: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <Paper x={x} y={y} s={s} o={o} w={260} h={210}>
    <rect x={0} y={0} width={260} height={46} rx={8} fill="#a03428" opacity={0.9} />
    <text x={130} y={32} textAnchor="middle" fill="#f7ecd2" fontSize={20} fontFamily="'Segoe UI',sans-serif" letterSpacing={4}>DECEMBER</text>
    {Array.from({ length: 7 }).map((_, r) =>
      Array.from({ length: 3 }).map((_, c) => {
        const day = r * 3 + c + 1;
        const isX = day === 21;
        return (
          <g key={`${r}-${c}`}>
            <rect x={16 + c * 78} y={58 + r * 21} width={68} height={16} rx={3} fill="#d9c9a5" opacity={isX ? 0.95 : 0.45} />
            {isX && <text x={206} y={200} textAnchor="middle" fill="#8d2419" fontSize={13} fontFamily="'Segoe UI',sans-serif">21</text>}
          </g>
        );
      })
    )}
    {/* 右侧页边线（替代原来突兀的弧形卷页） */}
    <rect x={252} y={0} width={8} height={210} rx={4} fill="#b8a888" opacity={0.75} />
  </Paper>
);
const DoomV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={180} o={at(frame, 0) * 0.28} />
    <DecCalendar x={510} y={10} o={at(frame, 0)} />
    <circle cx={640} cy={112} r={3.4} fill="#f0d693" opacity={at(frame, 1.4) * 0.95}>
      <animate attributeName="opacity" values="0.95;0.35;0.95" dur="1.6s" repeatCount="indefinite" />
    </circle>
  </S>
);
const DoomV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={220} o={0.3} />
    <DecCalendar x={510} y={8} s={1.03} o={1} />
    {/* 圈出 12 月 21 日的格子：金色圈缓缓浮现（呼应文案） */}
    <g opacity={at(frame, 1.2)}>
      <circle cx={510 + 206 * 1.03} cy={8 + 192 * 1.03} r={19} fill="none" stroke="url(#gGold)" strokeWidth={2.6} />
      <circle cx={510 + 206 * 1.03} cy={8 + 192 * 1.03} r={19} fill="none" stroke="#f0d693" strokeWidth={1} opacity={0.45} />
    </g>
  </S>
);
const DoomV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    {/* 千年钟声 + 烟花：三簇烟花先后绽放（呼应"只有烟花和钟声"） */}
    <Glow x={640} y={112} r={200} o={0.22} />
    {[
      { cx: 380, cy: 100, t0: 0.4, n: 14 },
      { cx: 640, cy: 84, t0: 1.1, n: 18 },
      { cx: 920, cy: 108, t0: 1.8, n: 14 },
    ].map(({ cx, cy, t0, n }, w) => (
      <g key={w}>
        {Array.from({ length: n }).map((_, i) => {
          const ang = (i / n) * Math.PI * 2;
          const prog = Math.min(1, at(frame, t0 + i * 0.04, 3) * 1.4);
          const r = 10 + prog * (52 + (i % 4) * 9);
          const fade = 1 - prog * 0.55;
          return (
            <circle key={i} cx={cx + Math.cos(ang) * r} cy={cy + Math.sin(ang) * r * 0.82}
              r={2.6 - prog * 1.1} fill="#f0d693" opacity={0.9 * fade} />
          );
        })}
        <circle cx={cx} cy={cy} r={3} fill="#fff6d8" opacity={at(frame, t0) * 0.95} />
      </g>
    ))}
  </S>
);

/* ═══════ 2013 ═══════ */
const OldPhone: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={118} height={192} rx={16} fill="url(#gShell)" stroke="#54637f" strokeWidth={1.6} />
    <Panel x={14} y={14} w={90} h={70} rx={5} />
    {Array.from({ length: 12 }).map((_, i) => (
      <rect key={i} x={14 + (i % 3) * 31} y={96 + Math.floor(i / 3) * 24} width={26} height={18} rx={3} fill="#2b3648" stroke="#46536b" strokeWidth={0.8} />
    ))}
  </g>
);
const NewPhone: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={126} height={192} rx={20} fill="url(#gShell)" stroke="#54637f" strokeWidth={1.6} />
    <Panel x={12} y={14} w={102} h={146} rx={8} />
    <rect x={42} y={170} width={42} height={4} rx={2} fill="#54637f" />
    {[0, 1, 2, 3].map((i) => (
      <rect key={i} x={132} y={24 + i * 13} width={9} height={9} rx={2} fill="#d4af5e" opacity={0.35 + i * 0.18} />
    ))}
  </g>
);
const PhoneV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <OldPhone x={400} y={20} o={at(frame, 0)} />
    <g opacity={at(frame, 1)}>
      <path d="M540 116 h76" stroke="url(#gGold)" strokeWidth={2.6} />
      <path d="M616 116 l-14 -8 v16 z" fill="url(#gGold)" />
      <text x={578} y={100} textAnchor="middle" fill="#f0d693" fontSize={15} fontFamily="'Segoe UI',sans-serif">4G</text>
    </g>
    <NewPhone x={650} y={20} o={at(frame, 2)} />
  </S>
);
const PhoneV1: React.FC<SceneProps> = () => (
  <S>
    <Glow x={520} y={112} r={190} o={0.3} />
    <OldPhone x={460} y={14} s={1.06} o={1} />
  </S>
);
const PhoneV2: React.FC<SceneProps> = () => (
  <S>
    <Glow x={540} y={112} r={200} o={0.32} />
    <NewPhone x={420} y={14} s={1.06} o={1} />
  </S>
);

/* ═══════ 2016 ═══════ */
const LiveCard: React.FC<P & { pulse: number }> = ({ x = 0, y = 0, s = 1, o = 1, pulse }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={460} height={196} rx={14} fill="#1a2233" stroke="#46536b" strokeWidth={1.4} />
    <Panel x={20} y={18} w={300} h={128} rx={8} />
    <rect x={20} y={154} width={300} height={26} rx={6} fill="#0e1728" opacity={0.9} />
    <text x={32} y={172} fill="#e05a4a" fontSize={14} fontFamily="'Segoe UI',sans-serif">● LIVE</text>
    <text x={110} y={172} fill="#9fb0c8" fontSize={12} fontFamily="'Segoe UI',sans-serif">23:41</text>
    <circle cx={360} cy={46} r={22} fill="#2b3648" stroke="url(#gGold)" strokeWidth={1.4} />
    <path d="M360 38 q8 8 0 16 q-8 -8 0 -16 z" fill="#e0705f" />
    <rect x={336} y={88} width={48} height={26} rx={6} fill="#2b3648" stroke="#54637f" strokeWidth={1} />
    <text x={360} y={106} textAnchor="middle" fill="#9fb0c8" fontSize={12} fontFamily="'Segoe UI',sans-serif">gift</text>
    <circle cx={360} cy={152} r={16 * pulse} fill="none" stroke="url(#gGold)" strokeWidth={1.2} opacity={0.7} />
  </g>
);
const LiveV0: React.FC<SceneProps> = ({ frame }) => {
  const danmu = ['666', '老铁！', '再唱一个', '来了'];
  return (
    <S>
      <Glow x={560} y={108} r={180} o={at(frame, 0) * 0.3} />
      <LiveCard x={260} y={16} s={0.92} o={at(frame, 0)} pulse={1 + Math.sin(frame / 9) * 0.06} />
      <g opacity={at(frame, 1.2)}>
        <rect x={760} y={26} width={390} height={172} rx={10} fill="#0b1220" opacity={0.5} stroke="#2a3446" strokeWidth={1} />
        <clipPath id="dmClip"><rect x={770} y={26} width={370} height={172} /></clipPath>
        <g clipPath="url(#dmClip)">
          {danmu.map((d, i) => (
            <text key={i} x={1130 - ((frame * 1.5 + i * 96) % 390)} y={62 + i * 32} fill="#cfc9b8" fontSize={17} fontFamily="'Microsoft YaHei',sans-serif" opacity={0.9}>{d}</text>
          ))}
          {/* 上升的爱心 / 礼物 */}
          {Array.from({ length: 7 }).map((_, i) => {
            const hx = 790 + ((i * 97) % 340);
            const hy = 190 - ((frame * (1.4 + (i % 3) * 0.6) + i * 53) % 170);
            const k = i % 3;
            return k === 2
              ? <rect key={'g' + i} x={hx} y={hy} width={13} height={13} rx={2.5} fill="#d94f43" opacity={0.85} transform={'rotate(' + (frame + i * 30) + ' ' + hx + ' ' + hy + ')'} />
              : <path key={'h' + i} d={'M' + hx + ' ' + hy + ' c-7 -9 -17 -1 -10 8 l10 9 l10 -9 c7 -9 -3 -17 -10 -8 z'} fill={k === 0 ? '#d94f43' : '#f0d693'} opacity={0.8} />;
          })}
        </g>
      </g>
    </S>
  );
};
const LiveV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={230} o={0.32} />
    <LiveCard x={410} y={16} o={1} pulse={1 + Math.sin(frame / 9) * 0.06} />
  </S>
);
const LiveV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <rect x={310} y={30} width={660} height={170} rx={10} fill="#0b1220" opacity={0.5} stroke="#2a3446" strokeWidth={1} />
    <clipPath id="dmClip2"><rect x={320} y={30} width={640} height={170} /></clipPath>
    <g clipPath="url(#dmClip2)">
      {['666', '老铁！', '再唱一个', '来了', '关注了'].map((d, i) => (
        <text key={i} x={960 - ((frame * 1.8 + i * 130) % 660)} y={70 + i * 28} fill="#cfc9b8" fontSize={20} fontFamily="'Microsoft YaHei',sans-serif" opacity={0.9}>{d}</text>
      ))}
    </g>
  </S>
);

/* ═══════ 2020 ═══════ */
const HealthCode: React.FC<P & { scan: number }> = ({ x = 0, y = 0, s = 1, o = 1, scan }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={230} height={206} rx={16} fill="#12202a" stroke="#3fa87a" strokeWidth={2} />
    <rect x={24} y={24} width={182} height={104} rx={10} fill="url(#gGreen)" opacity={0.9} />
    <clipPath id="sgClip"><rect x={24} y={24} width={182} height={104} rx={10} /></clipPath>
    <text x={115} y={90} textAnchor="middle" fill="#eafaf0" fontSize={30} fontFamily="'Microsoft YaHei',sans-serif" letterSpacing={4}>绿码</text>
    <g clipPath="url(#sgClip)"><rect x={24} y={24 + 104 * scan} width={182} height={3} fill="#f0d693" opacity={0.85} /></g>
    <rect x={24} y={148} width={182} height={8} rx={4} fill="#2a3446" />
    <rect x={24} y={148} width={182 * scan} height={8} rx={4} fill="url(#gGold)" />
    <text x={115} y={188} textAnchor="middle" fill="#7fb79a" fontSize={12} fontFamily="'Segoe UI',sans-serif">HEALTH CODE</text>
  </g>
);
const MaskV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={470} y={108} r={190} o={at(frame, 0) * 0.36} />
    <HealthCode x={300} y={12} o={at(frame, 0)} scan={interpolate((frame % 56) / 56, [0, 1], [0, 1])} />
    <Mask x={700} y={48} o={at(frame, 1.5)} />
  </S>
);
const MaskV1: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={108} r={220} o={0.36} />
    <HealthCode x={525} y={10} s={1.04} o={1} scan={interpolate((frame % 56) / 56, [0, 1], [0, 1])} />
  </S>
);
const MaskV2: React.FC<SceneProps> = () => (
  <S>
    <Glow x={500} y={108} r={200} o={0.3} />
    <Mask x={400} y={28} s={1.25} o={1} />
  </S>
);

/* ═══════ 2024 ═══════ */
const ChatCard: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    <rect x={0} y={0} width={430} height={200} rx={16} fill="#141d2e" stroke="#3a4a66" strokeWidth={1.4} />
    <rect x={22} y={24} width={230} height={46} rx={12} fill="#2b3648" />
    <text x={38} y={53} fill="#cfc9b8" fontSize={18} fontFamily="'Microsoft YaHei',sans-serif">帮我写周报、剪片子</text>
    <rect x={122} y={84} width={288} height={92} rx={12} fill="#c9a45c" opacity={0.16} stroke="url(#gGold)" strokeWidth={1.2} />
    <text x={142} y={118} fill="#f0d693" fontSize={18} fontFamily="'Microsoft YaHei',sans-serif">好的，马上···</text>
  </g>
);
const AiV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={540} y={108} r={200} o={at(frame, 0) * 0.42} />
    <ChatCard x={300} y={14} s={0.95} o={at(frame, 0)} />
    <g opacity={at(frame, 1.5)}>
      <circle cx={800} cy={62} r={30} fill="#0e1728" stroke="url(#gGold)" strokeWidth={1.8} />
      <path d="M790 62 h20 M800 52 v20" stroke="url(#gGold)" strokeWidth={2.2} />
      <text x={800} y={112} textAnchor="middle" fill="#8d93a3" fontSize={13} fontFamily="'Segoe UI',sans-serif">AI</text>
    </g>
  </S>
);
const AiV1: React.FC<SceneProps> = () => (
  <S>
    <Glow x={640} y={108} r={230} o={0.45} />
    <ChatCard x={425} y={14} s={1.02} o={1} />
  </S>
);
const AiV2: React.FC<SceneProps> = () => (
  <S>
    <Glow x={600} y={108} r={240} o={0.5} />
    <circle cx={450} cy={112} r={44} fill="#0e1728" stroke="url(#gGold)" strokeWidth={2} />
    <path d="M434 112 h32 M450 96 v32" stroke="url(#gGold)" strokeWidth={2.6} />
  </S>
);

/* ═══════ 现在 ═══════ */
const CAlarm: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <Paper x={x} y={y} s={s} o={o} w={150} h={150} rx={12}>
    <circle cx={75} cy={62} r={44} fill="#f4e9cd" stroke="#b9a37a" strokeWidth={1.2} />
    <line x1={75} y1={62} x2={75} y2={38} stroke="#8d2419" strokeWidth={3} />
    <line x1={75} y1={62} x2={94} y2={74} stroke="#8d2419" strokeWidth={3} />
  </Paper>
);
const CBank: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <Paper x={x} y={y} s={s} o={o} w={170} h={130} rx={12}>
    <rect x={0} y={0} width={170} height={30} rx={12} fill="url(#gGold)" opacity={0.3} />
    <rect x={20} y={50} width={30} height={22} rx={4} fill="#e0c98a" stroke="#b9a37a" strokeWidth={0.8} />
    <text x={66} y={70} fill="#5a4520" fontSize={16} fontFamily="'Segoe UI',sans-serif">¥ 0,000,000</text>
  </Paper>
);
const CReport: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <Paper x={x} y={y} s={s} o={o} w={160} h={150} rx={12}>
    <rect x={20} y={24} width={120} height={6} rx={3} fill="#c8bd9d" />
    <rect x={20} y={46} width={120} height={6} rx={3} fill="#c8bd9d" />
    <rect x={20} y={68} width={120} height={8} rx={4} fill="#a03428" />
    <path d="M122 62 l12 12 l-12 4 z" fill="#a03428" />
  </Paper>
);
const NowV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={640} y={112} r={230} o={at(frame, 0) * 0.26} />
    <CAlarm x={380} y={34} o={at(frame, 0)} />
    <CBank x={570} y={44} o={at(frame, 1.2)} />
    <CReport x={790} y={34} o={at(frame, 2.4)} />
  </S>
);
const NowV1: React.FC<SceneProps> = () => (
  <S>
    <Glow x={640} y={112} r={200} o={0.28} />
    <CAlarm x={480} y={22} s={1.1} o={1} />
  </S>
);
const NowV2: React.FC<SceneProps> = () => (
  <S>
    <Glow x={640} y={112} r={220} o={0.26} />
    <CBank x={420} y={44} s={1.05} o={1} />
    <CReport x={670} y={34} s={1.05} o={1} />
  </S>
);

/* ═══════ 收尾 ═══════ */
const UmbrellaFigure: React.FC<P> = ({ x = 0, y = 0, s = 1, o = 1 }) => (
  <g opacity={o} transform={`translate(${x},${y}) scale(${s})`}>
    {/* 伞面：暖米色实心（避免深色一团），金色描边 + 两道伞骨 */}
    <path d="M-110 76 q36 -60 110 -60 q74 0 110 60 q-37 -15 -55 6 q-27 -26 -55 0 q-28 -26 -55 0 q-18 -21 -55 -6 z"
      fill="#e8dcc0" opacity={0.92} />
    <path d="M-110 76 q36 -60 110 -60 q74 0 110 60" fill="none" stroke="url(#gGold)" strokeWidth={2.6} />
    <path d="M0 16 v60 M-56 28 l-14 44 M56 28 l14 44" stroke="#c9a45c" strokeWidth={1} opacity={0.35} />
    <line x1={0} y1={76} x2={0} y2={170} stroke="url(#gGold)" strokeWidth={2.6} />
    <circle cx={0} cy={106} r={14} fill="#e8dcc0" opacity={0.95} />
    <path d="M0 120 q-26 6 -30 60 h60 q-4 -54 -30 -60 z" fill="#e8dcc0" opacity={0.95} />
  </g>
);
const Rain: React.FC<{ frame: number; x: number; w: number }> = ({ frame, x, w }) => (
  <g>
    {Array.from({ length: Math.round(w / 32) }).map((_, i) => {
      const y = 30 + ((frame * 3 + i * 26) % 150);
      return <line key={i} x1={x + i * 32} y1={y} x2={x + i * 32} y2={y + 22} stroke="#8d93a3" strokeWidth={1.2} opacity={0.3} />;
    })}
  </g>
);
const UmbrellaV0: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Candle x={330} y={124} s={0.95} o={at(frame, 0)} />
    <UmbrellaFigure x={880} y={16} o={at(frame, 1.2)} />
  </S>
);
const UmbrellaV1: React.FC<SceneProps> = () => (
  <S>
    <Candle x={640} y={116} s={1.15} o={1} />
  </S>
);
const UmbrellaV2: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <UmbrellaFigure x={640} y={10} s={1.1} o={1} />
    <Rain frame={frame} x={420} w={440} />
  </S>
);

/** 场景 → 视图组：每段 2–3 套独立构图，逐镜切换（不再用裁切式取景） */
/** 场景 → 视图组（每段多套独立构图） */

/* ═══ 真实感群像动画（2026-10-16 动效增强版）═══ */

/* 2001 街头欢呼人群：三层剪影 + 交替挥臂 + 彩带纸屑 + 双旗 + 灯串 */
const CHEER_INK = ['#2e3a55', '#232d44', '#161e30'];
const CrowdCheer2001: React.FC<SceneProps> = ({ frame }) => {
  const rows = [
    { y: 178, s: 0.72, c: CHEER_INK[0], n: 13, amp: 3 },
    { y: 196, s: 0.95, c: CHEER_INK[1], n: 10, amp: 5 },
    { y: 218, s: 1.22, c: CHEER_INK[2], n: 8, amp: 7 },
  ];
  return (
    <S>
      <Glow x={640} y={104} r={280} o={at(frame, 0) * 0.42} />
      {/* 远景灯串 */}
      {Array.from({ length: 24 }).map((_, i) => (
        <circle key={'l' + i} cx={70 + i * 50} cy={34 + (i % 3) * 14} r={2.4}
          fill="#f0d693" opacity={0.45 + 0.3 * Math.sin(frame / 9 + i * 1.7)} />
      ))}
      {/* 五星红旗（规范：红底 + 一大四小金星；整体轻摆不变形） */}
      {[{ x: 210, ph: 0 }, { x: 1040, ph: 2.1 }].map((f, fi) => (
        <g key={'f' + fi} transform={'translate(' + f.x + ',90)'}>
          <line x1={0} y1={0} x2={0} y2={112} stroke="#8a6d34" strokeWidth={3.4} />
          <g transform={'rotate(' + Math.sin(frame / 6 + f.ph) * 2.5 + ')'} opacity={at(frame, 0.8)}>
            <CNFlag sway={Math.sin(frame / 6 + f.ph)} />
          </g>
        </g>
      ))}
      {/* 三层人群剪影（远景先画，近景后画压在上面） */}
      {rows.map((r, ri) => Array.from({ length: r.n }).map((_, i) => {
        const x = 70 + i * (1140 / r.n) + (ri % 2) * 26;
        const bob = Math.sin(frame / 7.5 + i * 1.3 + ri * 2.1) * r.amp;
        const swing = Math.sin(frame / 5.5 + i * 2.1 + ri * 1.7);
        return (
          <g key={ri + '-' + i} transform={'translate(' + x + ',' + (r.y + bob * 0.35) + ') scale(' + r.s + ')'}>
            <circle cx={0} cy={-36} r={13} fill={r.c} />
            <path d="M-24 2 q0 -27 24 -27 q24 0 24 27 z" fill={r.c} />
            {i % 2 === 0 ? (
              <g stroke={r.c} strokeWidth={9} strokeLinecap="round">
                <line x1={-17} y1={-18} x2={-31 - swing * 5} y2={-50 - Math.abs(swing) * 11} />
                <line x1={17} y1={-18} x2={31 + swing * 5} y2={-50 - Math.abs(swing) * 11} />
              </g>
            ) : (
              <g stroke={r.c} strokeWidth={9} strokeLinecap="round">
                <line x1={17} y1={-18} x2={31 + swing * 4} y2={-42 - Math.abs(swing) * 9} />
              </g>
            )}
          </g>
        );
      }))}
      {/* 彩带纸屑（下落 + 旋转） */}
      {Array.from({ length: 22 }).map((_, i) => {
        const px = 70 + ((i * 149) % 1140);
        const py = -12 + ((frame * (1.1 + (i % 4) * 0.55) + i * 41) % 262);
        const rot = frame * (2 + (i % 3)) + i * 3;
        return <rect key={'c' + i} x={px} y={py} width={7.5} height={4.2} rx={1.2}
          fill={['#f0d693', '#d94f43', '#f7f1e2'][i % 3]} opacity={0.85}
          transform={'rotate(' + rot + ' ' + px + ' ' + py + ')'} />;
      })}
    </S>
  );
};

/* 2004 全校看直播：电视直播刘翔冲线 + 观众剪影（一人跳起欢呼）+ 欢呼气泡 */
const WatchTV2004: React.FC<SceneProps> = ({ frame }) => {
  const flicker = 0.72 + 0.28 * Math.abs(Math.sin(frame / 2.3) * Math.sin(frame / 3.7));
  const runX = 34 + ((frame * 2.4) % 150);
  const cheer = [
    { x: 700, y: 150, s: 1.0, jump: 0, bang: false },
    { x: 790, y: 142, s: 1.08, jump: 3, bang: false },
    { x: 885, y: 128, s: 1.16, jump: 1, bang: true },
    { x: 980, y: 146, s: 1.02, jump: 0, bang: false },
    { x: 1075, y: 122, s: 1.2, jump: 2, bang: true },
  ];
  return (
    <S>
      <Glow x={470} y={108} r={220} o={0.16 + 0.3 * flicker} />
      {/* 电视机：屏幕直播跑道 + 冲线奔跑者 + 计时 */}
      <g transform={'translate(350,22)'}>
        <rect x={-12} y={-12} width={264} height={192} rx={12} fill="#0b1120" />
        <rect x={0} y={0} width={240} height={168} rx={7} fill="#10263f" />
        {[0, 1, 2].map((i) => (
          <rect key={i} x={12} y={44 + i * 38} width={216} height={26} rx={4}
            fill={i === 1 ? '#b0392e' : '#7e2a22'} opacity={0.88} />
        ))}
        <line x1={12} y1={57} x2={228} y2={57} stroke="#f7f1e2" strokeWidth={2} opacity={0.5} />
        {/* 冲线奔跑者（摆臂跑动） */}
        <g transform={'translate(' + runX + ',50)'}>
          <circle cx={0} cy={-12} r={8} fill="#f7f1e2" />
          <path d="M-2 -4 q6 -2 10 4 l6 14" stroke="#f7f1e2" strokeWidth={6} strokeLinecap="round" fill="none" />
          <path d="M-4 0 q-10 4 -12 16" stroke="#f7f1e2" strokeWidth={5} strokeLinecap="round" fill="none" />
          <line x1={4} y1={12} x2={-4 + Math.sin(frame / 2) * 10} y2={30} stroke="#f7f1e2" strokeWidth={5} strokeLinecap="round" />
          <line x1={4} y1={12} x2={4 - Math.sin(frame / 2) * 10} y2={30} stroke="#f7f1e2" strokeWidth={5} strokeLinecap="round" />
        </g>
        <text x={150} y={26} textAnchor="middle" fill="#f0d693" fontSize={17} fontFamily="'Segoe UI',sans-serif">12.88</text>
        <rect x={0} y={0} width={240} height={168} rx={7} fill="#9fc4ff" opacity={0.1 * flicker} />
        {/* 电视脚架 */}
        <line x1={40} y1={168} x2={30} y2={196} stroke="#0b1120" strokeWidth={6} />
        <line x1={200} y1={168} x2={210} y2={196} stroke="#0b1120" strokeWidth={6} />
      </g>
      {/* 观众剪影：坐/站 + 一人跳起 + 欢呼气泡 */}
      {cheer.map((c, i) => {
        const bob = Math.sin(frame / 8 + i * 1.8) * 3;
        const jp = c.jump > 0 ? Math.max(0, Math.sin(frame / 9 + i * 2.4)) * (14 * c.jump) : 0;
        const swing = Math.sin(frame / 5 + i * 2.2);
        return (
          <g key={i} transform={'translate(' + c.x + ',' + (c.y - jp) + ') scale(' + c.s + ')'}>
            <circle cx={0} cy={-40} r={14} fill="#161e30" />
            <path d="M-26 4 q0 -30 26 -30 q26 0 26 30 z" fill="#161e30" />
            <g stroke="#161e30" strokeWidth={10} strokeLinecap="round">
              <line x1={-19} y1={-20} x2={-34 - swing * 5} y2={-56 - Math.abs(swing) * 10} />
              <line x1={19} y1={-20} x2={34 + swing * 5} y2={-56 - Math.abs(swing) * 10} />
            </g>
            {c.bang && (
              <text x={0} y={-64 - Math.abs(swing) * 6} textAnchor="middle" fill="#f0d693"
                fontSize={26 + Math.abs(swing) * 8} fontFamily="'Segoe UI',sans-serif"
                opacity={0.75 + swing * 0.2}>!</text>
            )}
          </g>
        );
      })}
    </S>
  );
};


/* 五星红旗（规范：红底 #de2910 + 一大四小金星；整体轻摆，不扭曲旗面） */
const Star5: React.FC<{ cx: number; cy: number; r: number; rot?: number }> = ({ cx, cy, r, rot = 0 }) => {
  const pts: string[] = [];
  for (let i = 0; i < 10; i++) {
    const ang = (-90 + i * 36 + rot) * (Math.PI / 180);
    const rad = i % 2 === 0 ? r : r * 0.382;
    pts.push((cx + Math.cos(ang) * rad).toFixed(2) + ',' + (cy + Math.sin(ang) * rad).toFixed(2));
  }
  return <polygon points={pts.join(' ')} fill="#f7d54a" />;
};
const CNFlag: React.FC<{ sway: number }> = ({ sway }) => (
  <g transform={'rotate(' + (sway * 2.5) + ')'}>
    <rect x={0} y={0} width={68} height={45} rx={1.5} fill="#de2910" />
    <Star5 cx={16} cy={15} r={10} />
    <Star5 cx={33} cy={6} r={3.4} rot={-22} />
    <Star5 cx={39} cy={14} r={3.4} rot={-4} />
    <Star5 cx={39} cy={24} r={3.4} rot={14} />
    <Star5 cx={33} cy={32} r={3.4} rot={32} />
  </g>
);

/* 2008 教室地震：课桌摇晃 + 铅笔滚落 + 试卷飘落 + 挂钟摇摆（低饱和，沉重） */
const Quake2008: React.FC<SceneProps> = ({ frame }) => {
  const shake = Math.sin(frame / 1.7) * 4;
  return (
    <S>
      <Glow x={640} y={112} r={240} o={0.16} />
      {/* 挂钟（摆动） */}
      <g transform={'translate(1090,44) rotate(' + Math.sin(frame / 3) * 7 + ')'}>
        <circle cx={0} cy={0} r={17} fill="none" stroke="#5a6478" strokeWidth={2.4} />
        <line x1={0} y1={0} x2={0} y2={-10} stroke="#5a6478" strokeWidth={2} />
        <line x1={0} y1={0} x2={7} y2={4} stroke="#5a6478" strokeWidth={2} />
      </g>
      {/* 倾斜的相框 */}
      <g transform={'translate(980,40) rotate(-8)'}>
        <rect x={0} y={0} width={44} height={30} rx={2} fill="none" stroke="#3a4458" strokeWidth={2.4} />
      </g>
      {/* 三张课桌（剧烈摇晃）+ 椅子 */}
      {[{ x: 380, ph: 0 }, { x: 640, ph: 2.1 }, { x: 900, ph: 4.2 }].map((d, i) => (
        <g key={i} transform={'translate(' + (d.x + Math.sin(frame / 1.6 + d.ph) * 5) + ',150)'}>
          <rect x={-52} y={-18} width={104} height={9} rx={2} fill="#1c2436" />
          <line x1={-44} y1={-9} x2={-44} y2={34} stroke="#1c2436" strokeWidth={7} />
          <line x1={44} y1={-9} x2={44} y2={34} stroke="#1c2436" strokeWidth={7} />
          <line x1={78} y1={-2} x2={78} y2={36} stroke="#1c2436" strokeWidth={6} />
          <rect x={64} y={-6} width={30} height={7} rx={2} fill="#1c2436" />
          {/* 桌上的书/笔盒 */}
          <rect x={-30} y={-27} width={26} height={9} rx={1.5} fill="#232d44" />
        </g>
      ))}
      {/* 滚落的铅笔 */}
      <g transform={'translate(' + (540 + ((frame * 2.2) % 120)) + ',196) rotate(' + frame * 4 + ')'}>
        <rect x={-14} y={-2.5} width={28} height={5} rx={2} fill="#c9a45c" />
      </g>
      {/* 飘落的试卷 */}
      {[0, 1, 2].map((i) => {
        const py = -8 + ((frame * (1.3 + i * 0.4) + i * 60) % 240);
        const px = 460 + i * 190 + Math.sin(frame / 6 + i * 2) * 26;
        return <rect key={i} x={px} y={py} width={26} height={17} rx={1.5} fill="#cfc9b8" opacity={0.75}
          transform={'rotate(' + (frame * (1.5 + i) + i * 40) + ' ' + px + ' ' + py + ')'} />;
      })}
      {/* 地面线 */}
      <line x1={60} y1={218} x2={1220} y2={218} stroke="#232d44" strokeWidth={2} opacity={0.7} />
    </S>
  );
};

/* 2010 世博排队：太阳 + 蛇形护栏 + 人群缓步挪动 + 扇扇子/喝水 */
const ExpoQueue2010: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={240} y={70} r={160} o={0.34} />
    {/* 太阳（光芒缓转） */}
    <g transform={'translate(200,58)'}>
      <circle cx={0} cy={0} r={20} fill="#f0d693" opacity={0.92} />
      {Array.from({ length: 10 }).map((_, i) => {
        const a = (i * 36 + frame * 0.6) * (Math.PI / 180);
        return <line key={i} x1={Math.cos(a) * 27} y1={Math.sin(a) * 27} x2={Math.cos(a) * 36} y2={Math.sin(a) * 36} stroke="#f0d693" strokeWidth={3} opacity={0.75} />;
      })}
    </g>
    {/* 护栏（立柱 + 横带） */}
    {Array.from({ length: 13 }).map((_, i) => (
      <line key={i} x1={90 + i * 92} y1={148} x2={90 + i * 92} y2={206} stroke="#3a4458" strokeWidth={4} />
    ))}
    <line x1={90} y1={156} x2={1190} y2={156} stroke="#3a4458" strokeWidth={3.4} />
    <line x1={90} y1={182} x2={1190} y2={182} stroke="#3a4458" strokeWidth={3.4} opacity={0.7} />
    {/* 排队人群（缓步挪动 + 摇扇 + 喝水） */}
    {[{ x: 150, ph: 0 }, { x: 290, ph: 1.1 }, { x: 430, ph: 2.2 }, { x: 570, ph: 3.3 }, { x: 710, ph: 4.4 }, { x: 850, ph: 5.5 }, { x: 990, ph: 6.6 }, { x: 1130, ph: 7.7 }].map((q, i) => {
      const bob = Math.sin(frame / 8 + q.ph) * 2.4;
      const fan = Math.sin(frame / 4 + q.ph) * 22;
      return (
        <g key={i} transform={'translate(' + (q.x + Math.sin(frame / 9 + q.ph) * 5) + ',' + (176 + bob) + ')'}>
          <circle cx={0} cy={-34} r={12} fill="#161e30" />
          <path d="M-22 4 q0 -26 22 -26 q22 0 22 26 z" fill="#161e30" />
          {i % 3 === 1 ? (
            <g transform={'translate(-14,-22) rotate(' + (-30 + fan) + ')'}>
              <path d="M0 0 l26 -10 l0 24 z" fill="#c9a45c" opacity={0.9} />
            </g>
          ) : i % 3 === 2 ? (
            <g transform={'translate(16,-20) rotate(' + fan / 2 + ')'}>
              <rect x={-4} y={0} width={8} height={16} rx={3} fill="#232d44" />
            </g>
          ) : (
            <g stroke="#161e30" strokeWidth={8} strokeLinecap="round">
              <line x1={-16} y1={-18} x2={-24} y2={-2} />
              <line x1={16} y1={-18} x2={24} y2={-2} />
            </g>
          )}
        </g>
      );
    })}
  </S>
);

/* 2020 口罩出行：三个人隔开行走（戴口罩）+ 地面间隔标线 + 雾气 + 路灯 */
const MaskedWalk2020: React.FC<SceneProps> = ({ frame }) => (
  <S>
    <Glow x={1080} y={60} r={150} o={0.3} />
    {/* 路灯 */}
    <g transform={'translate(1080,30)'}>
      <line x1={0} y1={0} x2={0} y2={120} stroke="#3a4458" strokeWidth={4} />
      <line x1={0} y1={0} x2={-26} y2={8} stroke="#3a4458" strokeWidth={4} />
      <circle cx={-30} cy={12} r={6} fill="#f0d693" opacity={0.85} />
    </g>
    {/* 地面 + 间隔标线 */}
    <line x1={60} y1={214} x2={1220} y2={214} stroke="#232d44" strokeWidth={2} opacity={0.7} />
    {[220, 560, 900].map((x, i) => (
      <line key={i} x1={x} y1={214} x2={x + 46} y2={214} stroke="#c9a45c" strokeWidth={3} opacity={0.5} strokeDasharray="8 6" />
    ))}
    {/* 三个戴口罩的行人（拉开距离，交替行走） */}
    {[{ x: 320, ph: 0 }, { x: 640, ph: 2.1 }, { x: 960, ph: 4.2 }].map((w, i) => {
      const legA = Math.sin(frame / 3.2 + w.ph) * 9;
      const bob = Math.abs(Math.sin(frame / 3.2 + w.ph)) * 2.4;
      return (
        <g key={i} transform={'translate(' + (w.x + Math.sin(frame / 10 + w.ph) * 14) + ',' + (188 - bob) + ')'}>
          <circle cx={0} cy={-44} r={12} fill="#161e30" />
          <rect x={-9} y={-41} width={18} height={9} rx={3} fill="#cfc9b8" opacity={0.92} />
          <path d="M-20 6 q0 -26 20 -26 q20 0 20 26 z" fill="#161e30" />
          <g stroke="#161e30" strokeWidth={7.5} strokeLinecap="round">
            <line x1={-4} y1={-16} x2={-8 + legA} y2={24} />
            <line x1={4} y1={-16} x2={8 - legA} y2={24} />
          </g>
        </g>
      );
    })}
    {/* 雾气 */}
    <ellipse cx={640} cy={222} rx={520} ry={14} fill="#3a4458" opacity={0.35} />
  </S>
);

/* 现在·追着孩子喂饭：大人端碗追 + 小孩跑 + 速度线 */
const FeedNow: React.FC<SceneProps> = ({ frame }) => {
  const run = frame * 2.6;
  return (
    <S>
      <Glow x={640} y={120} r={240} o={0.2} />
      <line x1={60} y1={218} x2={1220} y2={218} stroke="#232d44" strokeWidth={2} opacity={0.7} />
      {/* 速度线 */}
      {[430, 470, 510].map((x, i) => (
        <line key={i} x1={x} y1={150 + i * 22} x2={x + 46} y2={150 + i * 22} stroke="#3a4458" strokeWidth={3} opacity={0.6} />
      ))}
      {[880, 920].map((x, i) => (
        <line key={'k' + i} x1={x} y1={160 + i * 18} x2={x + 40} y2={160 + i * 18} stroke="#3a4458" strokeWidth={3} opacity={0.6} />
      ))}
      {/* 大人：前倾端碗追 */}
      <g transform={'translate(' + (560 + Math.sin(run / 24) * 16) + ',' + (176 + Math.abs(Math.sin(run / 5)) * 3) + ')'}>
        <circle cx={10} cy={-40} r={13} fill="#161e30" />
        <path d="M-14 6 q-4 -30 18 -34 l16 14 q4 8 0 20 z" fill="#161e30" />
        {/* 端碗的手（前伸）+ 碗勺 */}
        <g stroke="#161e30" strokeWidth={8} strokeLinecap="round">
          <line x1={16} y1={-18} x2={44} y2={-30} />
        </g>
        <g transform={'translate(52,-34)'}>
          <path d="M-10 0 l20 0 l-4 12 l-12 0 z" fill="#c9a45c" />
          <line x1={8} y1={-2} x2={20} y2={-10} stroke="#c9a45c" strokeWidth={3} strokeLinecap="round" />
        </g>
        <g stroke="#161e30" strokeWidth={8} strokeLinecap="round">
          <line x1={-4} y1={4} x2={-10 + Math.sin(run / 4) * 10} y2={40} />
          <line x1={6} y1={4} x2={10 - Math.sin(run / 4) * 10} y2={40} />
        </g>
      </g>
      {/* 小孩：跑在前面（小腿倒腾） */}
      <g transform={'translate(' + (860 + Math.sin(run / 20 + 2) * 12) + ',' + (186 + Math.abs(Math.sin(run / 4.5)) * 4) + ') scale(0.62)'}>
        <circle cx={0} cy={-52} r={15} fill="#161e30" />
        <path d="M-18 8 q0 -30 18 -30 q18 0 18 30 z" fill="#161e30" />
        <g stroke="#161e30" strokeWidth={9} strokeLinecap="round">
          <line x1={-12} y1={-22} x2={-30} y2={-52 - Math.abs(Math.sin(run / 3)) * 8} />
          <line x1={12} y1={-22} x2={30} y2={-52 - Math.abs(Math.cos(run / 3)) * 8} />
        </g>
        <g stroke="#161e30" strokeWidth={9} strokeLinecap="round">
          <line x1={-4} y1={6} x2={-12 + Math.sin(run / 2.6) * 16} y2={44} />
          <line x1={4} y1={6} x2={12 - Math.sin(run / 2.6) * 16} y2={44} />
        </g>
      </g>
    </S>
  );
};

export const SCENES: Record<string, React.FC<SceneProps>[]> = {
  Crt1993: [Crt1993V0, Crt1993V1, Crt1993V2],
  Tv1997: [Tv1997V0, Tv1997V1, Tv1997V2, Tv1997V3],
  Y2K1999: [Y2KV0, Y2KV1, Y2KV2],
  Bid2001: [BidV0, BidV1, BidV2, CrowdCheer2001],
  Sars2003: [SarsV0, SarsV1, SarsV2],
  LiuXiang2004: [LiuV0, LiuV1, LiuV2, WatchTV2004],
  Fireworks2008: [FireworksV0, FireworksV1, FireworksV2, FireworksV3, FireworksV4, Quake2008],
  QqFarm2009: [QqFarmV0, QqFarmV1, QqFarmV2],
  Expo2010: [ExpoV0, ExpoV1, ExpoV2, ExpoQueue2010],
  Doomsday2012: [DoomV0, DoomV1, DoomV2],
  Phone2013: [PhoneV0, PhoneV1, PhoneV2],
  Live2016: [LiveV0, LiveV1, LiveV2],
  Mask2020: [MaskV0, MaskV1, MaskV2, MaskedWalk2020],
  Ai2024: [AiV0, AiV1, AiV2],
  NowLife: [NowV0, NowV1, NowV2, FeedNow],
  Umbrella: [UmbrellaV0, UmbrellaV1, UmbrellaV2],
};

/** 镜头 → 视图 的显式映射：保证画面情绪与台词内容一致，
 *  不做机械轮换（避免悲伤台词配喜庆画面这类错配）。
 *  未列出的段按视图组顺序依次使用。 */
export const SHOT_VIEW: Record<string, number[]> = {
  // 1997：镜 0 回归（灯笼）｜镜 1 洪水（巷子积水）——拆分后仅 2 镜
  Tv1997: [0, 3],
  // 2001：镜 2（哭/世贸）用中性五环，避免"哭"配庆祝牌
  Bid2001: [3],            // 唯一镜头＝街头欢呼人群
  // 2004：镜 0 田径/秒表｜镜 1 全校看直播（围观电视人群）
  LiuXiang2004: [0, 3],
  // 2008：镜 0/1/2 默哀与悲伤（蜡烛）｜镜 3 鸟巢 20:08｜镜 4/5 脚印烟花（喜庆）
  Fireworks2008: [5, 1, 0, 2, 3, 4, 4],   // 镜0 课桌晃了→地震教室(V5)
  // 1999：镜 3「澳门也回家了」用烟花画面
  Y2K1999: [0, 1, 1, 2],
  // 2009：QQ 号与「偷菜」都配农场
  QqFarm2009: [0, 0, 1, 2],
  // 2010：镜0 排队六小时→蛇形护栏队列(V3)｜镜1 通宵
  Expo2010: [3, 1],
  // 2012：镜 2「谁都没有末日」用烟花，镜 3 回日历
  Doomsday2012: [0, 1, 2, 0, 2],
  // 2020：镜0 口罩出行→戴口罩行人(V3)｜镜1 整屏卡
  Mask2020: [3, 1],
  // 现在：镜0 追孩子喂饭→追逐(V3)｜镜1 外婆→对比卡(V0)
  NowLife: [3, 0],
};
