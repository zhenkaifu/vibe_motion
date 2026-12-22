import React from 'react';
import {Easing, interpolate} from 'remotion';
import type {ShotAnimProps} from './GeneratedScenes';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const ease = Easing.out(Easing.cubic);

const SvgWrap: React.FC<{children: React.ReactNode}> = ({children}) => (
  <svg width="100%" height="100%" viewBox="0 0 1200 540" style={{overflow: 'visible', display: 'block'}}>
    {children}
  </svg>
);

/** 0. 流动信息卷轴与漩涡 */
const SceneVortex: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const enter = interpolate(frame, [0, 20], [0, 1], {...clamp, easing: ease});
  const scroll = (frame * 2.4) % 130;
  return (
    <SvgWrap>
      <g opacity={enter}>
        {[0, 1, 2, 3, 4].map((i) => {
          const r = 110 + i * 52;
          return (
            <ellipse
              key={i}
              cx={600}
              cy={270}
              rx={r * 1.6}
              ry={r * 0.56}
              fill="none"
              stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary}
              strokeWidth={1.6}
              strokeDasharray="16 14"
              opacity={0.42 - i * 0.06}
              transform={`rotate(${frame * (i % 2 === 0 ? 0.35 : -0.28) + i * 18} 600 270)`}
            />
          );
        })}
        <rect x={470} y={55} width={260} height={430} rx={30} fill={theme.surface} stroke={theme.accent} strokeWidth={3} />
        <clipPath id="fb-phone-clip">
          <rect x={486} y={76} width={228} height={388} rx={20} />
        </clipPath>
        <g clipPath="url(#fb-phone-clip)">
          {[-1, 0, 1, 2, 3].map((k) => (
            <g key={k} transform={`translate(502 ${90 + k * 130 - scroll})`}>
              <rect width={196} height={112} rx={14} fill={theme.accent} fillOpacity={0.14} stroke={theme.border} strokeWidth={1.5} />
              <circle cx={34} cy={38} r={14} fill={theme.accent} fillOpacity={0.55} />
              <rect x={60} y={28} width={110} height={10} rx={5} fill={theme.text} fillOpacity={0.45} />
              <rect x={60} y={46} width={74} height={8} rx={4} fill={theme.muted} fillOpacity={0.4} />
              <rect x={20} y={74} width={156} height={22} rx={6} fill={theme.accentSecondary} fillOpacity={0.22} />
            </g>
          ))}
        </g>
      </g>
    </SvgWrap>
  );
};

/** 1. 神经突触与信号传递 */
const SceneSynapse: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const enter = interpolate(frame, [0, 22], [0, 1], {...clamp, easing: ease});
  return (
    <SvgWrap>
      <g opacity={enter}>
        <path d="M 100 270 C 260 270 360 150 490 215 C 530 235 530 305 490 325 C 360 390 260 270 100 270" fill={theme.surface} stroke={theme.accent} strokeWidth={3} />
        <path d="M 1100 270 C 940 270 840 150 710 215 C 670 235 670 305 710 325 C 840 390 940 270 1100 270" fill={theme.surface} stroke={theme.accentSecondary} strokeWidth={3} />
        {[0, 1, 2, 3, 4, 5].map((i) => {
          const t = ((frame * 0.016) + i * 0.17) % 1;
          const x = interpolate(t, [0, 1], [505, 695]);
          const y = 270 + Math.sin(t * Math.PI * 2 + i * 1.4) * (36 + (i % 3) * 14);
          return (
            <g key={i}>
              <circle cx={x} cy={y} r={14} fill={theme.accent} opacity={0.18 * Math.sin(t * Math.PI)} />
              <circle cx={x} cy={y} r={6} fill={theme.accentBright} opacity={Math.sin(t * Math.PI)} />
            </g>
          );
        })}
        {[190, 270, 350].map((y, idx) => (
          <circle key={idx} cx={690} cy={y} r={12 + Math.sin(frame * 0.06 + idx) * 2} fill="none" stroke={theme.accentSecondary} strokeWidth={2.5} />
        ))}
      </g>
    </SvgWrap>
  );
};

/** 2. 精密咬合齿轮系统 */
const SceneGears: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const enter = interpolate(frame, [0, 20], [0, 1], {...clamp, easing: ease});
  const gears = [
    {cx: 380, cy: 290, r: 105, speed: 0.7, color: theme.accent},
    {cx: 590, cy: 215, r: 82, speed: -0.9, color: theme.accentSecondary},
    {cx: 775, cy: 310, r: 96, speed: 0.75, color: theme.accent},
  ];
  return (
    <SvgWrap>
      <g opacity={enter}>
        {gears.map((g, gi) => (
          <g key={gi} transform={`translate(${g.cx} ${g.cy}) rotate(${frame * g.speed})`}>
            <circle r={g.r} fill={theme.surface} stroke={g.color} strokeWidth={3} strokeDasharray="18 10" />
            <circle r={g.r * 0.68} fill="none" stroke={g.color} strokeWidth={2} opacity={0.6} />
            {[0, 60, 120, 180, 240, 300].map((deg) => (
              <line
                key={deg}
                x1={0}
                y1={0}
                x2={Math.cos((deg * Math.PI) / 180) * g.r * 0.68}
                y2={Math.sin((deg * Math.PI) / 180) * g.r * 0.68}
                stroke={g.color}
                strokeWidth={2}
                opacity={0.5}
              />
            ))}
            <circle r={18} fill={g.color} />
          </g>
        ))}
      </g>
    </SvgWrap>
  );
};

/** 3. 时钟与时间碎片漂浮 */
const SceneTimeFragments: React.FC<ShotAnimProps> = ({frame, duration, theme}) => {
  const split = interpolate(frame, [15, Math.max(45, duration * 0.65)], [0, 1], {...clamp, easing: ease});
  return (
    <SvgWrap>
      <g transform="translate(600 270)">
        <circle r={165} fill="none" stroke={theme.border} strokeWidth={2} strokeDasharray="8 10" opacity={1 - split * 0.4} />
        {Array.from({length: 12}, (_, i) => {
          const ang = (i / 12) * Math.PI * 2;
          const dist = 145 + split * (65 + (i % 3) * 35);
          const x = Math.cos(ang + split * 0.15) * dist;
          const y = Math.sin(ang + split * 0.15) * dist + Math.sin(frame * 0.05 + i) * 8;
          return (
            <rect
              key={i}
              x={x - 18}
              y={y - 12}
              width={36}
              height={24}
              rx={5}
              fill={i % 2 === 0 ? theme.accent : theme.accentSecondary}
              fillOpacity={0.25}
              stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary}
              strokeWidth={2}
              transform={`rotate(${i * 30 + split * 35} ${x} ${y})`}
            />
          );
        })}
        <line x1={0} y1={0} x2={0} y2={-90} stroke={theme.accent} strokeWidth={4} strokeLinecap="round" transform={`rotate(${frame * 1.4})`} />
        <line x1={0} y1={0} x2={68} y2={0} stroke={theme.text} strokeWidth={3} strokeLinecap="round" transform={`rotate(${frame * 0.25})`} />
        <circle r={10} fill={theme.accentBright} />
      </g>
    </SvgWrap>
  );
};

/** 4. 雷达光束扫描网络节点 */
const SceneRadar: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const sweep = (frame * 1.9) % 360;
  const targets = [
    [430, 175], [760, 165], [820, 325], [390, 365], [640, 125], [530, 395],
  ];
  return (
    <SvgWrap>
      <g>
        {[70, 140, 210].map((r) => (
          <circle key={r} cx={600} cy={270} r={r} fill="none" stroke={theme.border} strokeWidth={1.6} />
        ))}
        <line x1={380} y1={270} x2={820} y2={270} stroke={theme.border} strokeWidth={1} />
        <line x1={600} y1={50} x2={600} y2={490} stroke={theme.border} strokeWidth={1} />
        <g transform={`translate(600 270) rotate(${sweep})`}>
          <path d="M 0 0 L 210 0 A 210 210 0 0 0 182 -105 Z" fill={theme.accent} fillOpacity={0.22} />
          <line x1={0} y1={0} x2={210} y2={0} stroke={theme.accent} strokeWidth={3} />
        </g>
        {targets.map(([x, y], i) => (
          <g key={i}>
            <circle cx={x} cy={y} r={14 + Math.sin(frame * 0.08 + i) * 3} fill={theme.accentSecondary} fillOpacity={0.22} />
            <circle cx={x} cy={y} r={6} fill={theme.accentBright} />
          </g>
        ))}
        <circle cx={600} cy={270} r={10} fill={theme.accent} />
      </g>
    </SvgWrap>
  );
};

/** 5. 3Blue1Brown 动态函数曲线与切线追踪点 */
const SceneCurve: React.FC<ShotAnimProps> = ({frame, duration, theme}) => {
  const drawP = interpolate(frame, [0, Math.min(60, duration * 0.55)], [0, 1], {...clamp, easing: ease});
  const pts: [number, number][] = [];
  for (let i = 0; i <= 40; i++) {
    const t = i / 40;
    const x = 160 + t * 880;
    const y = 390 - Math.pow(t, 1.8) * 260 + Math.sin(t * 7 + frame * 0.04) * 26;
    pts.push([x, y]);
  }
  const d = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
  const tracerIdx = Math.min(pts.length - 1, Math.floor(((frame * 0.45) % 40)));
  const [tx, ty] = pts[tracerIdx];
  return (
    <SvgWrap>
      <line x1={140} y1={430} x2={1060} y2={430} stroke={theme.border} strokeWidth={2} />
      <line x1={160} y1={450} x2={160} y2={70} stroke={theme.border} strokeWidth={2} />
      <path d={d} fill="none" stroke={theme.accent} strokeWidth={4} pathLength={1} strokeDasharray="1" strokeDashoffset={1 - drawP} />
      <line x1={tx} y1={430} x2={tx} y2={ty} stroke={theme.accentSecondary} strokeWidth={2} strokeDasharray="6 6" opacity={drawP} />
      <circle cx={tx} cy={ty} r={16} fill={theme.accent} fillOpacity={0.25} opacity={drawP} />
      <circle cx={tx} cy={ty} r={7} fill={theme.accentBright} opacity={drawP} />
    </SvgWrap>
  );
};

/** 6. 柔和物理天平 */
const SceneScale: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const tilt = Math.sin(frame * 0.035) * 9;
  const rad = (tilt * Math.PI) / 180;
  const lx = 600 - Math.cos(rad) * 280;
  const ly = 280 - Math.sin(rad) * 280;
  const rx = 600 + Math.cos(rad) * 280;
  const ry = 280 + Math.sin(rad) * 280;
  return (
    <SvgWrap>
      <polygon points="560,460 640,460 600,295" fill={theme.surface} stroke={theme.accent} strokeWidth={2.5} />
      <line x1={lx} y1={ly} x2={rx} y2={ry} stroke={theme.text} strokeWidth={5} strokeLinecap="round" />
      <circle cx={600} cy={280} r={16} fill={theme.accent} />
      <circle cx={lx} cy={ly - 56} r={44} fill={theme.surface} stroke={theme.accent} strokeWidth={3} />
      <circle cx={rx} cy={ry - 56} r={44} fill={theme.surface} stroke={theme.accentSecondary} strokeWidth={3} />
    </SvgWrap>
  );
};

/** 7. 几何沙漏流动粒子 */
const SceneHourglass: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const drain = (frame * 0.006) % 1;
  return (
    <SvgWrap>
      <g transform="translate(600 270)">
        <path d="M -120 -185 L 120 -185 L 18 0 L 120 185 L -120 185 L -18 0 Z" fill={theme.surface} stroke={theme.accent} strokeWidth={3.5} />
        <line x1={-140} y1={-185} x2={140} y2={-185} stroke={theme.text} strokeWidth={6} strokeLinecap="round" />
        <line x1={-140} y1={185} x2={140} y2={185} stroke={theme.text} strokeWidth={6} strokeLinecap="round" />
        <polygon points={`${-95 * (1 - drain * 0.65)},${-150 + drain * 95} ${95 * (1 - drain * 0.65)},${-150 + drain * 95} 0,-12`} fill={theme.accent} fillOpacity={0.45} />
        <polygon points={`${-100},178 100,178 0,${178 - 115 * (0.3 + drain * 0.65)}`} fill={theme.accentSecondary} fillOpacity={0.5} />
        {[0, 1, 2, 3, 4].map((i) => {
          const y = ((frame * 3.2 + i * 34) % 165);
          return <circle key={i} cx={Math.sin(frame * 0.1 + i) * 3} cy={y} r={4} fill={theme.accentBright} />;
        })}
      </g>
    </SvgWrap>
  );
};

/** 8. 数据光柱稳步攀升 */
const SceneRisingBars: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const heights = [110, 165, 220, 290, 355];
  return (
    <SvgWrap>
      <line x1={200} y1={445} x2={1000} y2={445} stroke={theme.border} strokeWidth={2.5} />
      {heights.map((h, i) => {
        const p = interpolate(frame, [i * 6, i * 6 + 24], [0, 1], {...clamp, easing: ease});
        const curH = h * p + Math.sin(frame * 0.05 + i) * 6;
        const x = 260 + i * 155;
        return (
          <g key={i}>
            <rect x={x} y={445 - curH} width={76} height={curH} rx={12} fill={i === 4 ? theme.accent : theme.accentSecondary} fillOpacity={0.28 + i * 0.1} stroke={i === 4 ? theme.accent : theme.accentSecondary} strokeWidth={2.5} />
            <circle cx={x + 38} cy={445 - curH - 18} r={7} fill={theme.accentBright} opacity={p} />
          </g>
        );
      })}
    </SvgWrap>
  );
};

/** 9. 视差山峦与升起旭日 */
const SceneHorizon: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const rise = interpolate(frame, [0, 70], [60, 0], {...clamp, easing: ease});
  return (
    <SvgWrap>
      <circle cx={600} cy={220 + rise} r={110} fill={theme.accent} fillOpacity={0.2} />
      <circle cx={600} cy={220 + rise} r={62} fill="none" stroke={theme.accent} strokeWidth={3} />
      <path d={`M 80 420 Q ${340 - frame * 0.3} 210 600 360 T 1120 350 L 1120 480 L 80 480 Z`} fill={theme.surface} stroke={theme.border} strokeWidth={2} />
      <path d={`M 80 460 Q ${420 + frame * 0.45} 300 760 400 T 1120 390`} fill="none" stroke={theme.accent} strokeWidth={3} strokeDasharray="16 12" strokeDashoffset={-frame * 2.5} />
    </SvgWrap>
  );
};

/** 10. 旋转星盘与卫星轨道 */
const SceneAstrolabe: React.FC<ShotAnimProps> = ({frame, theme}) => (
  <SvgWrap>
    <g transform="translate(600 270)">
      {[0, 50, 110].map((tilt, i) => {
        const ang = frame * (0.03 + i * 0.01) + i * 2;
        const rx = 260 - i * 42;
        const ry = 95 + i * 16;
        return (
          <g key={i} transform={`rotate(${tilt + frame * (i % 2 === 0 ? 0.35 : -0.25)})`}>
            <ellipse rx={rx} ry={ry} fill="none" stroke={i === 0 ? theme.accent : theme.accentSecondary} strokeWidth={2.2} opacity={0.75} />
            <circle cx={Math.cos(ang) * rx} cy={Math.sin(ang) * ry} r={8} fill={theme.accentBright} />
          </g>
        );
      })}
      <circle r={34} fill={theme.accent} fillOpacity={0.22} stroke={theme.accent} strokeWidth={3} />
      <circle r={12} fill={theme.accentBright} />
    </g>
  </SvgWrap>
);

/** 11. 几何繁花星阵绽放 */
const SceneMandala: React.FC<ShotAnimProps> = ({frame, theme}) => {
  const bloom = interpolate(frame, [0, 32], [0.2, 1], {...clamp, easing: ease});
  return (
    <SvgWrap>
      <g transform={`translate(600 270) rotate(${frame * 0.25}) scale(${bloom})`}>
        {Array.from({length: 8}, (_, i) => (
          <g key={i} transform={`rotate(${i * 45})`}>
            <ellipse cx={0} cy={-110} rx={36} ry={92} fill={i % 2 === 0 ? theme.accent : theme.accentSecondary} fillOpacity={0.14} stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary} strokeWidth={2} />
            <circle cx={0} cy={-188} r={7} fill={theme.accentBright} />
          </g>
        ))}
        <circle r={38} fill={theme.surface} stroke={theme.accent} strokeWidth={3} />
      </g>
    </SvgWrap>
  );
};

const TECH_FALLBACKS: React.FC<ShotAnimProps>[] = [
  SceneVortex,
  SceneSynapse,
  SceneGears,
  SceneTimeFragments,
  SceneRadar,
  SceneCurve,
  SceneScale,
  SceneHourglass,
  SceneRisingBars,
  SceneAstrolabe,
  SceneMandala,
  SceneHorizon,
];

const HUMANITIES_FALLBACKS: React.FC<ShotAnimProps>[] = [
  SceneHorizon,
  SceneHourglass,
  SceneScale,
  SceneMandala,
  SceneAstrolabe,
  SceneTimeFragments,
  SceneCurve,
];

export function getFallbackScene(shotIndex: number, domain?: string): React.FC<ShotAnimProps> {
  const pool = domain === 'humanities' ? HUMANITIES_FALLBACKS : TECH_FALLBACKS;
  return pool[Math.abs(shotIndex) % pool.length];
}
