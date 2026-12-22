/* eslint-disable */
import React from 'react';
import {Easing, interpolate, spring} from 'remotion';
import type {VisualTheme} from './themes';
import {
  AbyssWhirlpool,
  BalanceScale,
  BellAlert,
  BrainNodes,
  BridgeArc,
  ClockFace,
  ConceptPill,
  FlowArrow,
  GearUnit,
  HeartIcon,
  Hourglass,
  LanternGlow,
  LightBulb,
  LockShield,
  MagnifierLens,
  MountainMist,
  NeuronSynapse,
  OpenBook,
  OrbitAtom,
  PersonViewer,
  PhoneFeed,
  RadarDish,
  RocketShip,
  ServerStack,
  StatTile,
  SunHalo,
  TangledThread,
  ToggleSwitch,
  TreeRoots,
  TrendChart,
  VesselCup,
  WaterRipple,
} from './VisualProps';

export type ShotAnimProps = {
  frame: number;
  duration: number;
  fps: number;
  theme: VisualTheme;
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const easeOut = Easing.out(Easing.cubic);

const ShotAnim_00_scene_01_shot_01: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const ease = interpolate(frame, [0, 45], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.06);
  const drift = Math.sin(frame * 0.04);
  const cold = interpolate(frame, [0, duration], [1, 0.55], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const partArr = Array.from({length: 26}, (_, i) => {
    const seed = (i * 137.5) % 360;
    const rad = 150 + (i % 5) * 34;
    const ang = (seed + frame * (0.35 + (i % 3) * 0.12)) * Math.PI / 180;
    return {
      x: 600 + Math.cos(ang) * rad,
      y: 258 + Math.sin(ang) * rad * 0.52,
      r: 1.4 + (i % 4) * 0.65,
      o: 0.16 + 0.3 * ((i % 7) / 7) * (0.6 + 0.4 * Math.sin(frame * 0.07 + i)),
    };
  });
  return (
    <g>
      <defs>
        <radialGradient id="u00ColdHalo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#cfe3f2" stopOpacity={0.34 * cold} />
          <stop offset="62%" stopColor="#8fb2cc" stopOpacity={0.12 * cold} />
          <stop offset="100%" stopColor="#8fb2cc" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="u00Core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity={0.85} />
          <stop offset="55%" stopColor="#dbe9f5" stopOpacity={0.35} />
          <stop offset="100%" stopColor="#dbe9f5" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u00Ring" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#eaf3fb" stopOpacity="0.9" />
          <stop offset="100%" stopColor="#7fa0bb" stopOpacity="0.25" />
        </linearGradient>
      </defs>

      {/* 冷色天穹光晕 */}
      <ellipse cx="600" cy="258" rx={330 + 22 * breathe} ry={196 + 14 * breathe} fill="url(#u00ColdHalo)" />

      {/* 环绕流动粒子 */}
      {partArr.map((d, i) => (
        <circle key={i} cx={d.x + drift * 6} cy={d.y + drift * 3} r={d.r} fill="#e6f1fa" opacity={d.o} />
      ))}

      {/* 中央“不仁”冷面圆盘 */}
      <g transform={`translate(600, 258) scale(${0.86 + 0.14 * ease})`} opacity={0.35 + 0.65 * ease}>
        <circle r="152" fill="url(#u00Core)" opacity={0.5 + 0.3 * breathe} />
        <circle r="132" fill="none" stroke="url(#u00Ring)" strokeWidth="2.4" opacity={0.85} />
        <circle r="132" fill="none" stroke="#ffffff" strokeWidth="1" strokeDasharray="6 14"
          strokeDashoffset={-frame * 1.4} opacity={0.45} />
        <circle r="96" fill="none" stroke="#dceaf6" strokeWidth="1.2" opacity={0.5} />
        {/* 冷峻的“仁”字被冰封 */}
        <text x="0" y="20" textAnchor="middle" fontSize="86" fontWeight="700"
          fill="#f2f8fd" opacity={0.92} fontFamily="serif">不仁</text>
        {/* 冰裂纹 */}
        <path d="M-132 -34 L-74 -12 L-96 34 L-40 58" fill="none" stroke="#ffffff" strokeWidth="1.4"
          opacity={0.35 + 0.25 * ease} strokeLinecap="round" />
        <path d="M132 22 L78 6 L98 -40 L46 -64" fill="none" stroke="#ffffff" strokeWidth="1.4"
          opacity={0.35 + 0.25 * ease} strokeLinecap="round" />
      </g>

      {/* 左右冷风笔触 */}
      <path d="M170 200 C 250 176, 320 196, 384 186" fill="none" stroke="#b9d3e6"
        strokeWidth="2" opacity={0.42 * ease} strokeLinecap="round" />
      <path d="M1030 316 C 950 340, 880 320, 816 330" fill="none" stroke="#b9d3e6"
        strokeWidth="2" opacity={0.42 * ease} strokeLinecap="round" />

      {/* 语义标签 */}
      <ConceptPill x={250} y={455} text="天地不仁" highlight theme={theme} />
      <ConceptPill x={600} y={455} text="冷峻" theme={theme} />
      <ConceptPill x={950} y={455} text="你有想过吗" theme={theme} />

      <FlowArrow x1={360} y1={258} x2={452} y2={258} progress={ease} label="扑面" curved theme={theme} />
    </g>
  );
};

const ShotAnim_01_scene_01_shot_02: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const ease = (a: number, b: number, v: number) => interpolate(frame, [a, b], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const p1 = ease(0, 40, frame);
  const p2 = ease(35, 80, frame);
  const p3 = ease(70, 110, frame);
  const sway = Math.sin(frame * 0.06) * 2.5;
  const drift = Math.sin(frame * 0.045) * 6;

  const strawX = 250 + p3 * 150 + drift;
  const strawY = 235 + sway;

  return (
    <g>
      <defs>
        <radialGradient id="u01-heavenGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#F6E7C1" stopOpacity="0.55" />
          <stop offset="70%" stopColor="#E8D3A0" stopOpacity="0.18" />
          <stop offset="100%" stopColor="#E8D3A0" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u01-earthGrad" x1="0%" y1="0%" x2="0%" y2="100%">
          <stop offset="0%" stopColor="#8A7A63" stopOpacity="0.7" />
          <stop offset="100%" stopColor="#5C5142" stopOpacity="0.9" />
        </linearGradient>
      </defs>

      {/* 天地之间的柔光 */}
      <ellipse cx={600} cy={210} rx={380} ry={150} fill="url(#u01-heavenGlow)" opacity={0.5 + 0.25 * p1} />

      {/* 天：弧形苍穹 */}
      <path d="M 140 150 Q 600 -30 1060 150" fill="none" stroke="#D8C49A" strokeWidth={2.5} strokeOpacity={0.65 * p1} strokeDasharray="6 8" />
      <text x={600} y={92} textAnchor="middle" fontSize={26} fill="#C9B48A" opacity={0.85 * p1} fontFamily="serif" letterSpacing={8}>天</text>

      {/* 地：层峦墨色地平 */}
      <path d="M 120 400 Q 300 360 480 392 Q 660 420 840 388 Q 980 366 1080 400 L 1080 430 L 120 430 Z" fill="url(#u01-earthGrad)" opacity={0.85 * p1} />
      <text x={600} y={462} textAnchor="middle" fontSize={26} fill="#9C8A6E" opacity={0.85 * p1} fontFamily="serif" letterSpacing={8}>地</text>

      {/* 左侧：万物之始（太阳柔和光晕） */}
      <g opacity={p1}>
        <SunHalo x={250} y={250} scale={0.72} soften={0.55 + 0.2 * p1} phase={frame * 0.02} theme={theme} />
      </g>

      {/* 中段：刍狗草扎意象（左→右被天地视之若草） */}
      <g opacity={p2} transform={`translate(${strawX}, ${strawY})`}>
        {/* 草束躯干 */}
        <path d="M -26 0 Q 0 -18 26 0 Q 0 20 -26 0 Z" fill="#C7A76A" stroke="#8E7440" strokeWidth={2} />
        {/* 草茎散出 */}
        {[-18, -9, 0, 9, 18].map((dx, i) => (
          <line key={i} x1={dx} y1={-6} x2={dx * 1.5 + drift * 0.4} y2={-30 - (i % 2) * 6} stroke="#B8965A" strokeWidth={2.2} strokeLinecap="round" opacity={0.9} />
        ))}
        {/* 草扎头部 */}
        <circle cx={0} cy={-36} r={9} fill="#D4B77E" stroke="#8E7440" strokeWidth={2} />
        {/* 系绳 */}
        <path d="M -12 8 Q 0 16 12 8" fill="none" stroke="#7A5E33" strokeWidth={2} />
      </g>

      {/* 因果箭头：天地 → 视若刍狗 */}
      <FlowArrow x1={430} y1={250} x2={640} y2={250} progress={p2} label="视若刍狗" curved={true} theme={theme} />

      {/* 右侧：刍狗被天地平等对待（虚淡化） */}
      <g opacity={p3 * 0.9} transform={`translate(760, 250)`}>
        <circle cx={0} cy={0} r={70} fill="none" stroke="#C9B48A" strokeWidth={1.6} strokeDasharray="4 10" opacity={0.6} />
        <text x={0} y={8} textAnchor="middle" fontSize={22} fill="#C9B48A" fontFamily="serif" letterSpacing={4}>一视同仁</text>
      </g>

      {/* 底部核心概念 */}
      <ConceptPill x={360} y={455} text="天地不仁" highlight={true} theme={theme} />
      <ConceptPill x={600} y={455} text="万物刍狗" highlight={false} theme={theme} />
      <ConceptPill x={840} y={455} text="不偏不私" highlight={false} theme={theme} />
    </g>
  );
};

const ShotAnim_02_scene_01_shot_03: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const sway = Math.sin(frame * 0.045) * 3;
  const pulse = 0.75 + 0.25 * Math.sin(frame * 0.06);
  const beam = interpolate(frame, [10, 70], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const strokeInk = "#2b2a28";
  const gold = "#d9a94a";
  const jade = "#7fb7a4";
  const ink = "#3a3834";

  return (
    <g>
      <defs>
        <radialGradient id="u02SunGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={gold} stopOpacity={0.55 * pulse} />
          <stop offset="60%" stopColor={gold} stopOpacity={0.18 * pulse} />
          <stop offset="100%" stopColor={gold} stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u02Beam" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={gold} stopOpacity={0.42} />
          <stop offset="100%" stopColor={gold} stopOpacity={0} />
        </linearGradient>
      </defs>

      {/* 中央：和光同尘的太阳，不偏不倚地照向两侧 */}
      <g transform={`translate(600, 210)`}>
        <circle r={150} fill="url(#u02SunGlow)" />
        <circle r={46} fill="none" stroke={gold} strokeWidth={2} opacity={0.55 * pulse} />
        <circle r={30} fill={gold} opacity={0.85} />
        {Array.from({length: 12}).map((_, i) => {
          const a = (i / 12) * Math.PI * 2 + frame * 0.006;
          const r1 = 56 + Math.sin(frame * 0.05 + i) * 4;
          return (
            <line key={i} x1={Math.cos(a) * r1} y1={Math.sin(a) * r1} x2={Math.cos(a) * (r1 + 16)} y2={Math.sin(a) * (r1 + 16)} stroke={gold} strokeWidth={2} opacity={0.5} strokeLinecap="round" />
          );
        })}
      </g>

      {/* 左：偏私的倾斜天平（仁而有私） */}
      <g transform={`translate(250, 250)`} opacity={0.95}>
        <line x1={0} y1={-70} x2={0} y2={80} stroke={ink} strokeWidth={4} strokeLinecap="round" />
        <g transform={`rotate(${-14 + sway * 0.6})`}>
          <line x1={-88} y1={-70} x2={88} y2={-70} stroke={ink} strokeWidth={4} strokeLinecap="round" />
          <line x1={-88} y1={-70} x2={-88} y2={-34} stroke={ink} strokeWidth={2} />
          <line x1={88} y1={-70} x2={88} y2={-34} stroke={ink} strokeWidth={2} />
          <path d="M -116 -34 Q -88 6 -60 -34 Z" fill="none" stroke={ink} strokeWidth={2.5} />
          <path d="M 60 -34 Q 88 6 116 -34 Z" fill="none" stroke={ink} strokeWidth={2.5} />
        </g>
        <line x1={-40} y1={80} x2={40} y2={80} stroke={ink} strokeWidth={4} strokeLinecap="round" />
      </g>

      {/* 右：不偏私的澄澈水波，雨露均沾 */}
      <g transform={`translate(950, 250)`}>
        {Array.from({length: 4}).map((_, i) => {
          const ph = (frame * 0.02 + i * 0.25) % 1;
          return (
            <ellipse key={i} cx={0} cy={40} rx={40 + i * 26 + ph * 30} ry={10 + i * 6 + ph * 8} fill="none" stroke={jade} strokeWidth={2} opacity={(1 - ph) * 0.75} />
          );
        })}
        <circle cx={0} cy={40} r={7} fill={jade} opacity={0.9} />
      </g>

      {/* 光柱：太阳公平地洒向左右两侧 */}
      <g opacity={beam * 0.9}>
        <polygon points="560,240 330,300 330,360 560,270" fill="url(#u02Beam)" />
        <polygon points="640,240 870,300 870,360 640,270" fill="url(#u02Beam)" />
      </g>

      {/* 箭头：从中心向两侧，表达“不偏私”的普照 */}
      <FlowArrow x1={560} y1={300} x2={390} y2={300} progress={beam} label="均照" curved={false} theme={theme} />
      <FlowArrow x1={640} y1={300} x2={810} y2={300} progress={beam} label="普润" curved={false} theme={theme} />

      {/* 底部概念胶囊 */}
      <ConceptPill x={300} y={455} text="不偏私" highlight={false} theme={theme} />
      <ConceptPill x={600} y={455} text="天地不仁" highlight={true} theme={theme} />
      <ConceptPill x={900} y={455} text="非冷酷" highlight={false} theme={theme} />

      {/* 细墨线点缀，呼应水墨质感 */}
      <path d="M 110 430 Q 350 418 600 430 T 1090 430" fill="none" stroke={strokeInk} strokeWidth={1.2} opacity={0.18} />
    </g>
  );
};

const ShotAnim_04_scene_01_shot_05: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration * 0.85], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const fade = interpolate(frame, [0, 20], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.045);
  const sway = Math.sin(frame * 0.03) * 3;

  const straw1 = interpolate(p, [0, 0.5], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const straw2 = interpolate(p, [0.25, 0.8], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const straw3 = interpolate(p, [0.5, 1], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});

  const straw = (x: number, y: number, s: number, op: number, rot: number) => (
    <g transform={`translate(${x},${y}) rotate(${rot}) scale(${s})`} opacity={op}>
      <path d="M-14,18 Q-6,-6 0,-20 Q6,-6 14,18 Z" fill="#c9a24a" stroke="#8a6a2a" strokeWidth="1.4" />
      <path d="M-8,16 Q-3,0 0,-14 Q3,0 8,16" fill="none" stroke="#8a6a2a" strokeWidth="1" opacity="0.7" />
      <path d="M0,-20 L0,-26" stroke="#8a6a2a" strokeWidth="1.6" strokeLinecap="round" />
    </g>
  );

  return (
    <g>
      <defs>
        <radialGradient id="u04Halo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f6e7b8" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#f6e7b8" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u04Ground" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#2b3a4a" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#2b3a4a" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* 上层：柔光天穹（不刻意施恩的太阳） */}
      <g opacity={fade}>
        <circle cx="600" cy="150" r="150" fill="url(#u04Halo)" opacity={0.7 + 0.3 * breathe} />
        <circle cx="600" cy="150" r="46" fill="#f4e3ae" opacity="0.9" />
        <circle cx="600" cy="150" r="60" fill="none" stroke="#f4e3ae" strokeWidth="1.2" opacity={0.35 + 0.25 * breathe} />
        {/* 柔光向下均匀洒落，不偏不倚 */}
        {[-150, -75, 0, 75, 150].map((dx, i) => (
          <line key={i} x1={600 + dx} y1={200} x2={600 + dx * 1.15} y2={300}
            stroke="#f4e3ae" strokeWidth="1" opacity={0.12 + 0.1 * Math.sin(frame * 0.05 + i)} />
        ))}
      </g>

      {/* 下层：地面与刍狗群 */}
      <g opacity={fade}>
        <ellipse cx="600" cy="430" rx="420" ry="46" fill="url(#u04Ground)" />
        <path d="M180,400 Q600,368 1020,400" fill="none" stroke="#6b7c8c" strokeWidth="1.6" opacity="0.5" />
        {straw(360 + sway, 380, 1.15, straw1, -8)}
        {straw(600, 384, 1.3, straw2, 0)}
        {straw(840 - sway, 380, 1.15, straw3, 8)}
      </g>

      {/* 中轴：平等而不施恩的垂落丝线（不刻意偏私） */}
      <g opacity={fade * 0.9}>
        <path d={`M600,205 Q${600 + sway * 2},300 600,368`} fill="none" stroke="#8a9aa8" strokeWidth="1.4" strokeDasharray="5 7" opacity="0.55" />
        <path d={`M360,205 Q${360 + sway},300 360,378`} fill="none" stroke="#8a9aa8" strokeWidth="1.2" strokeDasharray="4 8" opacity="0.4" />
        <path d={`M840,205 Q${840 - sway},300 840,378`} fill="none" stroke="#8a9aa8" strokeWidth="1.2" strokeDasharray="4 8" opacity="0.4" />
      </g>

      {/* 语义标签 */}
      <g opacity={fade}>
        <ConceptPill x={330} y={455} text="刍狗" theme={theme} />
        <ConceptPill x={600} y={455} text="不施恩" highlight theme={theme} />
        <ConceptPill x={870} y={455} text="不偏私" theme={theme} />
        <FlowArrow x1={480} y1={255} x2={570} y2={190} progress={p} label="垂落" curved theme={theme} />
      </g>
    </g>
  );
};

const ShotAnim_05_scene_01_shot_06: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = (a: number, b: number) => interpolate(frame, [a, b], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const breath = Math.sin(frame * 0.09);
  const bellows = p(8, 70);
  const bellowsOut = 1 + 0.12 * breath * bellows;
  const bellowsIn = 1 - 0.10 * breath * bellows;
  const center = p(50, 110);
  const centerGlow = 0.55 + 0.45 * Math.sin(frame * 0.07);
  const flowP = p(60, 140);
  const pillP = p(70, 130);
  const ringP = p(20, 90);

  // 流动粒子（风/气）
  const particles = Array.from({length: 14}).map((_, i) => {
    const t = ((frame * 0.9 + i * 37) % 100) / 100;
    const ang = (i / 14) * Math.PI * 2 + frame * 0.012;
    const r = 70 + t * 190;
    const x = 600 + Math.cos(ang) * r * 1.25;
    const y = 210 + Math.sin(ang) * r * 0.62;
    const op = Math.sin(t * Math.PI) * 0.75 * bellows;
    return {x, y, op, r: 2.5 + (i % 3) * 1.4};
  });

  return (
    <g>
      <defs>
        <radialGradient id="u05centerGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FFE9B8" stopOpacity={0.85 * centerGlow} />
          <stop offset="55%" stopColor="#F2C877" stopOpacity={0.28 * centerGlow} />
          <stop offset="100%" stopColor="#F2C877" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u05bellows" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#3A2E22" />
          <stop offset="50%" stopColor="#6B5334" />
          <stop offset="100%" stopColor="#3A2E22" />
        </linearGradient>
      </defs>

      {/* 背景柔光 */}
      <circle cx="600" cy="210" r="230" fill="url(#u05centerGlow)" />

      {/* 橐龠：左右两片风箱板，随呼吸开合 */}
      <g transform={`translate(600 210)`}>
        {/* 左板 */}
        <g transform={`translate(${-150 * bellowsIn} 0) rotate(${-6 * breath * bellows})`}>
          <rect x="-26" y="-118" width="26" height="236" rx="10" fill="url(#u05bellows)" opacity={0.92 * bellows} />
          <rect x="-20" y="-108" width="8" height="216" rx="4" fill="#C79A5B" opacity={0.55 * bellows} />
        </g>
        {/* 右板 */}
        <g transform={`translate(${150 * bellowsIn} 0) rotate(${6 * breath * bellows})`}>
          <rect x="0" y="-118" width="26" height="236" rx="10" fill="url(#u05bellows)" opacity={0.92 * bellows} />
          <rect x="12" y="-108" width="8" height="216" rx="4" fill="#C79A5B" opacity={0.55 * bellows} />
        </g>
        {/* 中轴气柱 */}
        <line x1="0" y1="-110" x2="0" y2="110" stroke="#F2C877" strokeWidth={3} opacity={0.35 * bellows} strokeDasharray="6 10" strokeDashoffset={-frame * 2} />
      </g>

      {/* 中：中央虚空圆（守中） */}
      <g transform="translate(600 210)">
        <circle r={58 * center} fill="none" stroke="#FFE9B8" strokeWidth={2.5} opacity={0.8 * center} />
        <circle r={40 * center} fill="#FFE9B8" opacity={0.16 * center * centerGlow} />
        <circle r={12 * center} fill="#FFF6DC" opacity={0.9 * center} />
        {/* 守中环形涟漪 */}
        <circle r={58 + 70 * ringP} fill="none" stroke="#F2C877" strokeWidth={1.6} opacity={(1 - ringP) * 0.6 * center} />
        <circle r={58 + 120 * ringP} fill="none" stroke="#F2C877" strokeWidth={1.2} opacity={(1 - ringP) * 0.35 * center} />
      </g>

      {/* 流动粒子（气） */}
      {particles.map((pt, i) => (
        <circle key={i} cx={pt.x} cy={pt.y} r={pt.r} fill="#FFE9B8" opacity={pt.op} />
      ))}

      {/* 左右流动箭头：橐龠 → 守中 */}
      <FlowArrow x1={330} y1={210} x2={520} y2={210} progress={flowP} curved label="鼓气" theme={theme} />
      <FlowArrow x1={870} y1={210} x2={680} y2={210} progress={flowP} curved label="虚而待" theme={theme} />

      {/* 关键词 ConceptPill */}
      <ConceptPill x={380} y={455} text="橐龠" highlight={pillP > 0.5} theme={theme} />
      <ConceptPill x={600} y={455} text="守中" highlight={center > 0.8} theme={theme} />
      <ConceptPill x={820} y={455} text="虚而不屈" highlight={pillP > 0.7} theme={theme} />
    </g>
  );
};

const ShotAnim_06_scene_02_shot_01: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration * 0.55], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const breath = Math.sin(frame * 0.09);
  const pump = 0.5 + 0.5 * Math.sin(frame * 0.12);
  const drift = Math.sin(frame * 0.05) * 6;
  const bellowsCx = 300, bellowsCy = 250;

  return (
    <g>
      <defs>
        <radialGradient id="u06Glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f5d98b" stopOpacity={0.35} />
          <stop offset="100%" stopColor="#f5d98b" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u06Wood" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#8a5a34" />
          <stop offset="100%" stopColor="#5a3820" />
        </linearGradient>
      </defs>

      <circle cx={bellowsCx} cy={bellowsCy} r={180} fill="url(#u06Glow)" opacity={0.5 + 0.3 * pump} />

      {/* 橐龠风箱本体 */}
      <g transform={`translate(${bellowsCx},${bellowsCy})`}>
        {/* 木框 */}
        <rect x={-140} y={-70} width={280} height={140} rx={10} fill="url(#u06Wood)" opacity={0.9} />
        <rect x={-128} y={-58} width={256} height={116} rx={6} fill="#2a1c12" opacity={0.85} />
        {/* 折叠皮囊（随呼吸伸缩） */}
        {Array.from({length: 7}).map((_, i) => {
          const x = -110 + i * 34 + (i % 2 === 0 ? pump * 10 : -pump * 10);
          return (
            <path key={i} d={`M ${x} -50 Q ${x + 12} 0 ${x} 50`} stroke="#c9a06a" strokeWidth={3} fill="none" opacity={0.75} />
          );
        })}
        {/* 顶部拉杆 */}
        <rect x={-16} y={-92} width={32} height={26} rx={4} fill="#a9773f" />
        <rect x={-6} y={-106} width={12} height={20} rx={3} fill="#c9a06a" />
        {/* 左右风口 */}
        <circle cx={-140} cy={0} r={16} fill="#1a110a" />
        <circle cx={140} cy={0} r={16} fill="#1a110a" />
      </g>

      {/* 左风口吸入气流 */}
      {Array.from({length: 4}).map((_, i) => {
        const t = ((frame * 0.02 + i * 0.25) % 1);
        const x = 60 + t * 80;
        const y = bellowsCy - 30 + i * 20 + Math.sin(frame * 0.1 + i) * 4;
        return <path key={i} d={`M ${x} ${y} q 14 -6 28 0`} stroke="#8fb6c9" strokeWidth={2.5} fill="none" opacity={0.6 * (1 - t)} strokeLinecap="round" />;
      })}

      {/* 右风口呼出气流 */}
      {Array.from({length: 5}).map((_, i) => {
        const t = ((frame * 0.025 + i * 0.2) % 1);
        const x = 470 + t * 120;
        const y = bellowsCy - 40 + i * 18 + Math.sin(frame * 0.08 + i * 1.3) * 6;
        const r = 6 + t * 12;
        return <circle key={i} cx={x} cy={y} r={r} fill="#f5d98b" opacity={0.55 * (1 - t)} />;
      })}

      {/* 气流箭头 */}
      <FlowArrow x1={470} y1={bellowsCy} x2={700} y2={bellowsCy} progress={p} label="鼓荡" curved={false} theme={theme} />

      {/* 结果：天地之气流转（右侧漩涡） */}
      <g transform={`translate(${860 + drift},${bellowsCy})`}>
        <circle cx={0} cy={0} r={100} fill="url(#u06Glow)" opacity={0.4 + 0.25 * breath} />
        {[0, 1, 2].map((i) => (
          <path
            key={i}
            d={`M ${Math.cos(frame * 0.04 + i * 2.1) * 60} ${Math.sin(frame * 0.04 + i * 2.1) * 60} A 60 60 0 0 1 ${Math.cos(frame * 0.04 + i * 2.1 + 1.6) * 60} ${Math.sin(frame * 0.04 + i * 2.1 + 1.6) * 60}`}
            stroke="#e8c87a"
            strokeWidth={3}
            fill="none"
            opacity={0.7}
            strokeLinecap="round"
          />
        ))}
        <circle cx={0} cy={0} r={14 + pump * 4} fill="#f5d98b" opacity={0.85} />
      </g>

      <ConceptPill x={300} y={455} text="橐龠" highlight theme={theme} />
      <ConceptPill x={600} y={455} text="天地之气" theme={theme} />
      <ConceptPill x={860} y={455} text="虚而不屈" highlight theme={theme} />
    </g>
  );
};

const ShotAnim_07_scene_02_shot_02: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const t = frame / Math.max(1, duration - 1);
  const ease = (v: number) => 1 - Math.pow(1 - v, 3);
  const bellows = ease(Math.min(1, t * 1.6));
  const puff = (frame % 24) / 24;
  const centerX = 600;
  const centerY = 235;
  const halfW = 150 + bellows * 55;
  const halfH = 105 - bellows * 22;
  const bodyPath = `M ${centerX - halfW} ${centerY} Q ${centerX} ${centerY - halfH * 1.15} ${centerX + halfW} ${centerY} Q ${centerX} ${centerY + halfH * 1.15} ${centerX - halfW} ${centerY} Z`;
  const windLines = [0, 1, 2, 3, 4].map(i => {
    const p = (puff + i * 0.2) % 1;
    const y = centerY - 60 + i * 30;
    const x1 = centerX - halfW - 8;
    const x2 = x1 - 120 * ease(p);
    const op = p < 0.85 ? (1 - p / 0.85) * 0.85 : 0;
    return {x1, x2, y, op, key: i};
  });
  const rightWind = [0, 1, 2, 3, 4].map(i => {
    const p = (puff + i * 0.2 + 0.5) % 1;
    const y = centerY - 60 + i * 30;
    const x1 = centerX + halfW + 8;
    const x2 = x1 + 120 * ease(p);
    const op = p < 0.85 ? (1 - p / 0.85) * 0.85 : 0;
    return {x1, x2, y, op, key: i};
  });
  const glow = 0.35 + 0.35 * Math.sin(frame * 0.14);
  return (
    <g>
      <defs>
        <radialGradient id="u07CoreGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ffe9b0" stopOpacity={0.55 * bellows} />
          <stop offset="60%" stopColor="#ffd27a" stopOpacity={0.22 * bellows} />
          <stop offset="100%" stopColor="#ffd27a" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u07Body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#8a6a45" stopOpacity="0.9" />
          <stop offset="50%" stopColor="#5c4530" stopOpacity="0.85" />
          <stop offset="100%" stopColor="#3b2c1e" stopOpacity="0.9" />
        </linearGradient>
      </defs>

      <ellipse cx={centerX} cy={centerY} rx={halfW * 1.05} ry={halfH * 1.2} fill="url(#u07CoreGlow)" />

      {windLines.map(w => (
        <path key={`lw${w.key}`} d={`M ${w.x1} ${w.y} Q ${(w.x1 + w.x2) / 2} ${w.y - 10} ${w.x2} ${w.y}`}
          stroke="#cfe6ff" strokeWidth={3} strokeLinecap="round" fill="none" opacity={w.op} />
      ))}
      {rightWind.map(w => (
        <path key={`rw${w.key}`} d={`M ${w.x1} ${w.y} Q ${(w.x1 + w.x2) / 2} ${w.y + 10} ${w.x2} ${w.y}`}
          stroke="#cfe6ff" strokeWidth={3} strokeLinecap="round" fill="none" opacity={w.op} />
      ))}

      <path d={bodyPath} fill="url(#u07Body)" stroke="#d8b06a" strokeWidth={3} opacity={0.95} />
      <path d={`M ${centerX - halfW * 0.55} ${centerY} Q ${centerX} ${centerY - halfH * 0.55} ${centerX + halfW * 0.55} ${centerY} Q ${centerX} ${centerY + halfH * 0.55} ${centerX - halfW * 0.55} ${centerY} Z`}
        fill="#1d150e" opacity={0.85} />
      <ellipse cx={centerX} cy={centerY} rx={halfW * 0.32} ry={halfH * 0.32} fill="#ffe9b0" opacity={glow * bellows} />
      <text x={centerX} y={centerY + 8} textAnchor="middle" fontSize={26} fontWeight={700} fill="#3b2c1e" opacity={0.55}>空</text>

      <FlowArrow x1={centerX - halfW - 60} y1={centerY - 95} x2={centerX - halfW - 60} y2={centerY - 20}
        progress={bellows} label="鼓动" curved theme={theme} />
      <FlowArrow x1={centerX + halfW + 60} y1={centerY - 95} x2={centerX + halfW + 60} y2={centerY - 20}
        progress={bellows} label="生风" curved theme={theme} />

      <ConceptPill x={330} y={455} text="中空" highlight={bellows > 0.5} theme={theme} />
      <ConceptPill x={600} y={455} text="橐龠" highlight={true} theme={theme} />
      <ConceptPill x={870} y={455} text="风愈多" highlight={bellows > 0.6} theme={theme} />
    </g>
  );
};

const ShotAnim_08_scene_02_shot_03: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const t = frame / Math.max(1, duration);
  const ease = (v: number) => 1 - Math.pow(1 - v, 3);
  const bellowsPulse = 0.5 + 0.5 * Math.sin(frame * 0.16);
  const windProgress = interpolate(frame, [10, 150], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease});
  const swell = interpolate(frame, [0, 60], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease});
  const breath = 0.5 + 0.5 * Math.sin(frame * 0.09);

  const bellowsX = 330;
  const bellowsY = 265;

  const windStreams = Array.from({length: 7}).map((_, i) => {
    const delay = i * 12;
    const p = interpolate(frame, [delay, delay + 110], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease});
    const y0 = 175 + i * 26;
    const x0 = 470;
    const x1 = 1040;
    const y1 = 120 + i * 22 - 40;
    const cx = 760;
    const cy = y0 - 55 - i * 6 + Math.sin(frame * 0.07 + i) * 8;
    const d = `M ${x0} ${y0} Q ${cx} ${cy} ${x1} ${y1}`;
    return {d, p, i};
  });

  const defs = (
    <defs>
      <linearGradient id="u08wind" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stopColor="#f6e7c8" stopOpacity="0.15" />
        <stop offset="45%" stopColor="#f6e7c8" stopOpacity="0.85" />
        <stop offset="100%" stopColor="#f6e7c8" stopOpacity="0" />
      </linearGradient>
      <radialGradient id="u08core" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#ffe9b8" stopOpacity="0.9" />
        <stop offset="60%" stopColor="#e8b96a" stopOpacity="0.35" />
        <stop offset="100%" stopColor="#e8b96a" stopOpacity="0" />
      </radialGradient>
      <linearGradient id="u08leather" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#8a5a33" />
        <stop offset="100%" stopColor="#5a3a1e" />
      </linearGradient>
    </defs>
  );

  return (
    <g>
      {defs}
      {/* 背景柔和光晕 */}
      <ellipse cx={bellowsX} cy={bellowsY} rx={220 + bellowsPulse * 18} ry={150 + bellowsPulse * 12} fill="url(#u08core)" opacity={0.55} />

      {/* 橐龠（风箱）本体：中间虚空 */}
      <g transform={`translate(${bellowsX}, ${bellowsY})`}>
        {/* 上盖板 */}
        <path d={`M -150 ${-92 - bellowsPulse * 10} Q 0 ${-108 - bellowsPulse * 12} 150 ${-92 - bellowsPulse * 10} L 150 ${-72 - bellowsPulse * 10} Q 0 ${-88 - bellowsPulse * 12} -150 ${-72 - bellowsPulse * 10} Z`} fill="url(#u08leather)" />
        {/* 下盖板 */}
        <path d={`M -150 ${72 + bellowsPulse * 8} Q 0 ${88 + bellowsPulse * 10} 150 ${72 + bellowsPulse * 8} L 150 ${92 + bellowsPulse * 8} Q 0 ${108 + bellowsPulse * 10} -150 ${92 + bellowsPulse * 8} Z`} fill="url(#u08leather)" />
        {/* 虚空内腔：两侧弧形皮壁 */}
        <path d={`M -150 ${-72 - bellowsPulse * 10} Q -186 0 -150 ${72 + bellowsPulse * 8}`} fill="none" stroke="#7a4f2c" strokeWidth="7" strokeLinecap="round" />
        <path d={`M 150 ${-72 - bellowsPulse * 10} Q 186 0 150 ${72 + bellowsPulse * 8}`} fill="none" stroke="#7a4f2c" strokeWidth="7" strokeLinecap="round" />
        {/* 虚空内腔的呼吸光 */}
        <ellipse cx={0} cy={0} rx={120} ry={58 + bellowsPulse * 8} fill="#ffe9b8" opacity={0.14 + breath * 0.16} />
        {/* 拉杆 */}
        <line x1={-150} y1={0} x2={-250} y2={0} stroke="#c9a15c" strokeWidth="6" strokeLinecap="round" />
        <circle cx={-255} cy={0} r={12} fill="#d9b26a" />
      </g>

      {/* 出风口 */}
      <path d="M 470 232 L 500 245 L 500 285 L 470 298 Z" fill="#6a4526" opacity={0.9} />
      <ellipse cx={500} cy={265} rx={10} ry={20} fill="#ffe9b8" opacity={0.5 + bellowsPulse * 0.4} />

      {/* 斜向升腾的风流 */}
      {windStreams.map(({d, p, i}) => (
        <path
          key={i}
          d={d}
          fill="none"
          stroke="url(#u08wind)"
          strokeWidth={3 + i * 0.4}
          strokeLinecap="round"
          strokeDasharray="260 900"
          strokeDashoffset={260 - p * 260}
          opacity={p * 0.9}
        />
      ))}

      {/* 风粒子（叶/尘） */}
      {Array.from({length: 10}).map((_, i) => {
        const p = interpolate(frame, [i * 9, i * 9 + 100], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: ease});
        const x = 520 + p * 520;
        const y = 250 + i * 12 - p * 150 + Math.sin(frame * 0.08 + i) * 10;
        return <circle key={i} cx={x} cy={y} r={2.5 + (i % 3)} fill="#ffe9b8" opacity={(1 - p * 0.4) * p * 0.85} />;
      })}

      {/* 虚空不竭的循环标识：底部弧线 */}
      <path d={`M 560 410 Q 720 ${430 + breath * 8} 880 400`} fill="none" stroke="#c9a15c" strokeWidth="2.5" strokeDasharray="6 10" opacity={0.4 + windProgress * 0.3} />

      {/* 核心概念标签 */}
      <ConceptPill x={300} y={455} text="虚而不屈" highlight={true} theme={theme} />
      <ConceptPill x={640} y={455} text="动而愈出" highlight={true} theme={theme} />
      <ConceptPill x={900} y={455} text="源源不竭" theme={theme} />

      {/* 因果流动箭头 */}
      <FlowArrow x1={480} y1={340} x2={700} y2={300} progress={windProgress} label="鼓动" curved={true} theme={theme} />
      <FlowArrow x1={720} y1={300} x2={960} y2={210} progress={windProgress} label="生风" curved={true} theme={theme} />
    </g>
  );
};

const ShotAnim_10_scene_03_shot_01: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, 42], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const drift = Math.sin(frame * 0.045) * 6;
  const sway = Math.sin(frame * 0.06 + 1.2) * 3;
  const bias = interpolate(frame, [78, 122], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.quad)});
  const tilt = interpolate(bias, [0, 1], [0, -9]);
  const cx = 600, cy = 236;

  const rain = Array.from({length: 26}, (_, i) => {
    const seed = (i * 137.5) % 360;
    const ang = (seed * Math.PI) / 180;
    const t = ((frame * 0.006 + i * 0.11) % 1);
    const r0 = 120 + t * 250;
    const r1 = r0 + 26;
    return {
      x1: cx + Math.cos(ang) * r0,
      y1: cy + Math.sin(ang) * r0,
      x2: cx + Math.cos(ang) * r1,
      y2: cy + Math.sin(ang) * r1,
      o: (1 - t) * 0.5 * p,
    };
  });

  return (
    <g>
      <defs>
        <radialGradient id="u10core" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FFF7E4" stopOpacity="0.95" />
          <stop offset="45%" stopColor="#F2D9A0" stopOpacity="0.42" />
          <stop offset="100%" stopColor="#F2D9A0" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="u10halo" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FFE9B8" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#FFE9B8" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u10beam" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#FFF3D2" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#FFF3D2" stopOpacity="0" />
        </linearGradient>
      </defs>

      <circle cx={cx} cy={cy} r={300} fill="url(#u10halo)" opacity={0.85 * p} />

      {rain.map((d, i) => (
        <line key={i} x1={d.x1} y1={d.y1} x2={d.x2} y2={d.y2}
          stroke="#E8D7AE" strokeWidth={1.6} strokeLinecap="round" opacity={d.o} />
      ))}

      <g transform={`translate(${cx} ${cy})`} opacity={p}>
        <circle r={118} fill="url(#u10core)" />
        <circle r={64} fill="#FFF6E2" opacity={0.9} />
        <circle r={64} fill="none" stroke="#D9B978" strokeWidth={1.4} opacity={0.6} />
        <circle r={92} fill="none" stroke="#D9B978" strokeWidth={1} opacity={0.28} strokeDasharray="5 9" />
      </g>

      <g transform={`translate(${cx} ${cy + 8 + drift * 0.4}) rotate(${tilt})`} opacity={p}>
        <line x1={0} y1={-140} x2={0} y2={150} stroke="#C9A96A" strokeWidth={3.2} strokeLinecap="round" />
        <path d="M -104 -58 L 104 -58" stroke="#C9A96A" strokeWidth={3.2} strokeLinecap="round" />
        <path d="M -104 -58 L -104 -40 M 104 -58 L 104 -40" stroke="#C9A96A" strokeWidth={2.4} strokeLinecap="round" />
        <g transform={`translate(0 ${sway * 0.6})`}>
          <line x1={-92} y1={-58} x2={-92} y2={-16} stroke="#BFA067" strokeWidth={1.8} />
          <line x1={92} y1={-58} x2={92} y2={-16} stroke="#BFA067" strokeWidth={1.8} />
          <path d="M -122 -16 Q -92 24 -62 -16 Z" fill="#E5C98C" opacity={0.85} />
          <path d="M 62 -16 Q 92 24 122 -16 Z" fill="#E5C98C" opacity={0.85} />
          <path d="M -122 -16 Q -92 -2 -62 -16" fill="none" stroke="#FFF3D2" strokeWidth={1.6} opacity={0.8} />
          <path d="M 62 -16 Q 92 -2 122 -16" fill="none" stroke="#FFF3D2" strokeWidth={1.6} opacity={0.8} />
        </g>
        <circle r={9} fill="#FFF6E2" opacity={0.9} />
      </g>

      <FlowArrow x1={cx + 150} y1={cy - 96} x2={cx + 150} y2={cy + 96} progress={p} label="不偏爱" curved theme={theme} />

      <g opacity={0.9}>
        <ConceptPill x={300} y={455} text="仁爱" highlight={false} theme={theme} />
        <ConceptPill x={600} y={455} text="不仁" highlight theme={theme} />
        <ConceptPill x={900} y={455} text="不偏爱" highlight={false} theme={theme} />
      </g>
    </g>
  );
};

const ShotAnim_11_scene_03_shot_02: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = Math.min(1, frame / Math.max(1, duration));
  const ease = (t: number) => 1 - Math.pow(1 - t, 3);
  const intro = ease(Math.min(1, frame / 36));
  const revealA = ease(Math.min(1, frame / 50));
  const revealB = ease(Math.min(1, (frame - 40) / 60));
  const flow = ease(Math.min(1, (frame - 20) / 80));
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.05);
  const drift = Math.sin(frame * 0.04) * 4;

  // 左侧：人为仁义 —— 丝线被强行理直成方框刻度
  const threadY = 215 + drift * 0.4;
  const boxOpen = revealA;

  // 右侧：自然无为 —— 水波自化散开
  const ripplePhase = p * 1.6;
  const sunSoften = 0.4 + 0.6 * revealB;

  return (
    <g>
      <defs>
        <linearGradient id="u11LeftGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#c9a06a" stopOpacity={0.10 * intro} />
          <stop offset="100%" stopColor="#c9a06a" stopOpacity={0.02 * intro} />
        </linearGradient>
        <linearGradient id="u11RightGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#7fb8c9" stopOpacity={0.02 * intro} />
          <stop offset="100%" stopColor="#7fb8c9" stopOpacity={0.10 * intro} />
        </linearGradient>
      </defs>

      {/* 左右对照底衬（极淡） */}
      <rect x={110} y={150} width={360} height={190} rx={14} fill="url(#u11LeftGrad)" opacity={intro} />
      <rect x={730} y={150} width={360} height={190} rx={14} fill="url(#u11RightGrad)" opacity={intro} />

      {/* 左：人为的仁义 —— 强行理直的丝线与规矩方框 */}
      <g opacity={revealA}>
        {/* 规矩方框 */}
        <rect
          x={200} y={175} width={180} height={110} rx={6}
          fill="none" stroke="#b98a4e" strokeWidth={2.2}
          strokeDasharray={560} strokeDashoffset={560 * (1 - boxOpen)}
          opacity={0.85}
        />
        {/* 刻度尺纹：人为规训 */}
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <line
            key={i}
            x1={215 + i * 30} y1={175} x2={215 + i * 30} y2={175 + 14 * boxOpen}
            stroke="#b98a4e" strokeWidth={2} opacity={0.6 * boxOpen}
          />
        ))}
        {/* 被强行拉直成直线的丝线 */}
        <path
          d={`M 200 ${threadY} Q 290 ${threadY - 6 + 6 * boxOpen} 380 ${threadY}`}
          fill="none" stroke="#d8b47c" strokeWidth={2.4}
          strokeDasharray={200} strokeDashoffset={200 * (1 - revealA)}
        />
        {/* 规训小节点 */}
        {[0, 1, 2, 3].map((i) => (
          <circle
            key={i}
            cx={215 + i * 50} cy={threadY}
            r={3.2 * revealA} fill="#e0b877" opacity={0.85 * revealA}
          />
        ))}
      </g>

      {/* 中部：因果箭头 人为 → 自然 */}
      <FlowArrow
        x1={505} y1={230} x2={705} y2={230}
        progress={flow}
        label="不偏爱"
        curved
        theme={theme}
      />

      {/* 右：自然的无为 —— 水波自化 + 柔和日光 */}
      <g opacity={revealB}>
        <SunHalo x={900} y={205} scale={0.62} soften={sunSoften} phase={p * 2} theme={theme} opacity={0.9 * revealB} />
        <WaterRipple x={900} y={300} scale={0.68} phase={ripplePhase} theme={theme} opacity={0.85 * revealB} />
        {/* 自化散开的微粒 */}
        {[0, 1, 2, 3, 4].map((i) => {
          const t = (p * 1.2 + i * 0.2) % 1;
          const ang = -Math.PI / 2 + (i - 2) * 0.42;
          const r = 40 + t * 78;
          return (
            <circle
              key={i}
              cx={900 + Math.cos(ang) * r}
              cy={270 + Math.sin(ang) * r * 0.7}
              r={2.6 * (1 - t)}
              fill="#a8d6e0"
              opacity={(1 - t) * 0.8 * revealB}
            />
          );
        })}
      </g>

      {/* 核心概念标签 */}
      <ConceptPill x={290} y={455} text="人为仁义" highlight={false} theme={theme} />
      <ConceptPill x={900} y={455} text="自然无为" highlight={true} theme={theme} />
    </g>
  );
};

const ShotAnim_12_scene_03_shot_03: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration * 0.55], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const sway = Math.sin(frame * 0.045) * 3;
  const haloPulse = 0.75 + 0.25 * Math.sin(frame * 0.06);
  const pillIn = interpolate(frame, [duration * 0.45, duration * 0.72], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});

  // 左侧：纷乱丝线（人为仁义）逐渐被理顺
  const untangle = interpolate(frame, [duration * 0.2, duration * 0.85], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.quad)});
  // 右侧：柔和日光 + 树根生长（自然无为，自安）
  const growth = interpolate(frame, [duration * 0.15, duration * 0.9], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.quad)});

  return (
    <g>
      <defs>
        <radialGradient id="u12Warm" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FFE9B0" stopOpacity="0.55" />
          <stop offset="60%" stopColor="#FFD27A" stopOpacity="0.18" />
          <stop offset="100%" stopColor="#FFD27A" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u12Split" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#8FA6C0" stopOpacity="0" />
          <stop offset="50%" stopColor="#8FA6C0" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#8FA6C0" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* 中轴分隔线（双侧对照） */}
      <rect x="597" y="70" width="6" height="400" fill="url(#u12Split)" opacity={0.5 + 0.2 * p} />
      <circle cx="600" cy="270" r={10 + 4 * p} fill="#C9B27C" opacity={0.35 + 0.25 * p} />

      {/* 左侧：人为的仁义 —— 纷乱丝线渐次理顺 */}
      <g opacity={0.95}>
        <TangledThread x={300} y={255} scale={1.05} untangle={untangle} phase={frame * 0.02} theme={theme} />
      </g>
      <ConceptPill x={300} y={455} text="人为仁义" highlight={false} theme={theme} />

      {/* 右侧：自然无为 —— 日光柔和 + 生命树深根自安 */}
      <g transform={`translate(0, ${sway * 0.6})`}>
        <circle cx="900" cy="240" r={150} fill="url(#u12Warm)" opacity={haloPulse} />
        <SunHalo x={900} y={190} scale={0.95} soften={0.85} phase={frame * 0.03} theme={theme} />
        <TreeRoots x={900} y={300} scale={0.9} growth={growth} theme={theme} />
      </g>
      <ConceptPill x={900} y={455} text="无为自安" highlight={true} theme={theme} />

      {/* 中央因果推进：看似冷漠 → 大公平 */}
      <FlowArrow x1={430} y1={255} x2={770} y2={255} progress={p} label="看似冷漠" curved={true} theme={theme} />
      <g opacity={pillIn} transform={`translate(0, ${(1 - pillIn) * 12})`}>
        <ConceptPill x={600} y={150} text="大公平" highlight={true} theme={theme} />
      </g>
    </g>
  );
};

const ShotAnim_13_scene_04_shot_01: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const t = Math.min(1, frame / Math.max(1, duration - 1));
  const ease = (v: number) => 1 - Math.pow(1 - v, 3);
  const rise = ease(Math.min(1, t * 1.15));
  const calm = ease(Math.max(0, (t - 0.42) / 0.58));
  const sway = Math.sin(frame * 0.06);
  const pulse = 0.5 + 0.5 * Math.sin(frame * 0.05);

  // 斜向升腾的"多言"声浪丝线：从右下密集缠绕 → 向上消散
  const threadCount = 9;
  const lines = Array.from({length: threadCount}, (_, i) => {
    const seed = i * 1.37;
    const baseX = 700 + i * 32 + Math.sin(frame * 0.045 + seed) * (10 + 14 * (1 - calm));
    const baseY = 430 - i * 26 - rise * 120;
    const wobble = Math.sin(frame * 0.08 + seed * 2) * (18 + 26 * (1 - calm));
    const x1 = baseX + wobble;
    const y1 = baseY;
    const x2 = x1 + 150 + i * 6;
    const y2 = y1 - 90 - rise * 40;
    const op = (0.18 + 0.5 * (1 - calm)) * (0.5 + 0.5 * Math.sin(frame * 0.07 + seed));
    return {x1, y1, x2, y2, op, i};
  });

  // 右侧"困境"缠绕结
  const knotX = 830, knotY = 250;
  const knotR = 46 + 10 * (1 - calm) + sway * 4;

  // 左侧虚静器皿上升
  const vesselX = 330 + (1 - calm) * 24;
  const vesselY = 268 - calm * 12 + sway * 3;

  return (
    <g>
      <defs>
        <radialGradient id="u13glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f6e6b4" stopOpacity={0.45 * calm + 0.08} />
          <stop offset="100%" stopColor="#f6e6b4" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u13thread" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0%" stopColor="#c9a86a" stopOpacity="0.75" />
          <stop offset="100%" stopColor="#e8dcc0" stopOpacity="0.1" />
        </linearGradient>
      </defs>

      {/* 背景柔光 */}
      <circle cx={vesselX} cy={vesselY} r={150 + calm * 40} fill="url(#u13glow)" />

      {/* 斜向升腾声浪丝线（多言） */}
      {lines.map((l) => (
        <path
          key={l.i}
          d={`M ${l.x1} ${l.y1} C ${l.x1 + 60} ${l.y1 - 40}, ${l.x2 - 50} ${l.y2 + 30}, ${l.x2} ${l.y2}`}
          stroke="url(#u13thread)"
          strokeWidth={2.4 - l.i * 0.12}
          fill="none"
          strokeLinecap="round"
          opacity={l.op}
        />
      ))}

      {/* 右侧缠绕困境结（多言数穷） */}
      <g opacity={1 - calm * 0.55} transform={`translate(${knotX}, ${knotY}) rotate(${sway * 6})`}>
        {[0, 1, 2, 3].map((k) => (
          <ellipse
            key={k}
            rx={knotR - k * 8}
            ry={knotR * 0.55 - k * 5}
            fill="none"
            stroke="#b08a4c"
            strokeWidth={2.2}
            opacity={0.55 - k * 0.08}
            transform={`rotate(${k * 42 + frame * 0.4})`}
          />
        ))}
        <circle r={6} fill="#d9b877" opacity={0.7} />
      </g>

      {/* 左侧虚静器皿（保持内心虚静） */}
      <g transform={`translate(${vesselX}, ${vesselY})`}>
        <VesselCup x={0} y={0} scale={1.15} opacity={0.95} theme={theme} phase={frame * 0.05} />
      </g>

      {/* 从器皿上方升起的澄澈气韵 */}
      {[0, 1, 2].map((j) => {
        const p = ((frame * 0.014) + j * 0.33) % 1;
        return (
          <circle
            key={j}
            cx={vesselX + Math.sin(p * 6 + j) * 14}
            cy={vesselY - 60 - p * 110}
            r={3.5 * (1 - p) + 1}
            fill="#f3e9cf"
            opacity={(1 - p) * 0.7 * calm}
          />
        );
      })}

      {/* 斜向流动箭头：从困境结指向虚静器皿 */}
      <FlowArrow
        x1={knotX - 60}
        y1={knotY + 40}
        x2={vesselX + 90}
        y2={vesselY - 40}
        progress={ease(t)}
        label="少言"
        curved
        theme={theme}
      />

      {/* 概念标签 */}
      <ConceptPill x={knotX} y={455} text="多言数穷" highlight={calm < 0.5} theme={theme} />
      <ConceptPill x={vesselX} y={455} text="虚静" highlight={calm > 0.5} theme={theme} />
    </g>
  );
};

const ShotAnim_15_scene_04_shot_03: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = (a: number, b: number) => interpolate(frame, [a, b], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const bellows = p(0, 70);
  const wind = p(55, 190);
  const calm = p(170, 230);
  const bob = Math.sin(frame * 0.055) * 3;
  const puff = 0.55 + 0.45 * Math.sin(frame * 0.11);
  const cx = 600, cy = 245;

  const windPaths = [
    "M0,0 C40,-26 80,26 120,0 S200,-26 240,0",
    "M0,0 C36,22 76,-22 116,0 S196,22 236,0",
    "M0,0 C44,-14 84,14 124,0 S204,-14 244,0",
    "M0,0 C38,30 78,-30 118,0 S198,30 238,0",
    "M0,0 C42,-8 82,8 122,0 S202,-8 242,0",
  ];

  return (
    <g>
      <defs>
        <radialGradient id="u15Glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f6e7c1" stopOpacity={0.5} />
          <stop offset="60%" stopColor="#e8c98a" stopOpacity={0.16} />
          <stop offset="100%" stopColor="#e8c98a" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u15Wood" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#c9a269" />
          <stop offset="100%" stopColor="#8a6a3c" />
        </linearGradient>
      </defs>

      {/* 背景柔光 */}
      <circle cx={cx} cy={cy} r={260} fill="url(#u15Glow)" opacity={0.55 + 0.35 * calm} />

      {/* 风箱主体（大特写居中） */}
      <g transform={`translate(${cx},${cy + bob})`} opacity={0.35 + 0.65 * bellows}>
        {/* 后板 */}
        <rect x={-135} y={-78} width={26} height={156} rx={8} fill="url(#u15Wood)" opacity={0.85} />
        {/* 风箱皮囊（鼓胀） */}
        <path
          d={`M-109,-72 C ${-40 - 22 * puff},-92 40,${-92 + 10 * puff} 109,-72 L109,72 C40,${92 - 10 * puff} ${-40 + 22 * puff},92 -109,72 Z`}
          fill="#d9b57c" opacity={0.55} stroke="#8a6a3c" strokeWidth={2.5}
        />
        {/* 皮囊褶皱 */}
        {[-0.6, -0.2, 0.2, 0.6].map((t, i) => (
          <path key={i} d={`M${-95 + i * 12},${t * 70} C-30,${t * 74 + 6} 40,${t * 74 - 6} 100,${t * 70}`}
            fill="none" stroke="#8a6a3c" strokeWidth={1.6} opacity={0.5} />
        ))}
        {/* 前板 + 风口 */}
        <rect x={109} y={-78} width={26} height={156} rx={8} fill="url(#u15Wood)" />
        <rect x={135} y={-22} width={34} height={44} rx={6} fill="#6f542c" opacity={0.9} />
        {/* 拉杆 */}
        <rect x={-160} y={-9} width={26} height={18} rx={6} fill="#a3803f" />
        <rect x={-186} y={-26} width={26} height={52} rx={10} fill="#8a6a3c" />
      </g>

      {/* 鼓出的风：流动粒子 */}
      <g opacity={wind * (1 - 0.55 * calm)}>
        {windPaths.map((d, i) => (
          <g key={i} transform={`translate(${740 + i * 8},${cy - 50 + i * 25})`} opacity={0.35 + 0.45 * Math.abs(Math.sin(frame * 0.07 + i))}>
            <path d={d} fill="none" stroke="#f3e3bd" strokeWidth={2.4} strokeLinecap="round"
              strokeDasharray={260} strokeDashoffset={260 * (1 - wind)} />
          </g>
        ))}
        {Array.from({length: 14}).map((_, i) => {
          const t = ((frame * 0.012 + i * 0.07) % 1);
          const x = 745 + t * 330;
          const y = cy - 70 + Math.sin(i * 1.9 + frame * 0.06) * 68;
          return <circle key={i} cx={x} cy={y} r={2.4 + (i % 3)} fill="#f6e7c1" opacity={wind * (1 - t) * 0.75} />;
        })}
      </g>

      {/* 左侧：静听的水波（少说多听） */}
      <g transform={`translate(250,${cy})`} opacity={0.35 + 0.65 * calm}>
        <WaterRipple x={0} y={0} scale={0.62} phase={frame * 0.035} theme={theme} />
      </g>

      {/* 下方概念词 */}
      <ConceptPill x={430} y={455} text="空则生风" highlight={bellows > 0.6} theme={theme} />
      <ConceptPill x={770} y={455} text="少言多听" highlight={calm > 0.6} theme={theme} />

      {/* 因果箭头：风箱 → 从容 */}
      <FlowArrow x1={420} y1={392} x2={780} y2={392} progress={wind} label="鼓风生从容" curved theme={theme} />
    </g>
  );
};

const ShotAnim_16_scene_05_shot_01: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, 90], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const p2 = interpolate(frame, [60, 140], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic)});
  const bob = Math.sin(frame * 0.05) * 4;
  const hover = Math.sin(frame * 0.045 + 1) * 3;
  const arcR = 150 * p2;
  const arcPath = `M 810 250 Q 930 ${250 - arcR} 1050 250`;
  const spill = interpolate(frame, [0, 70], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const spillY = 250 + spill * 70;
  const spillOpacity = interpolate(frame, [40, 90], [0.9, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});

  return (
    <g>
      <defs>
        <radialGradient id="u16glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f5e6c8" stopOpacity="0.55" />
          <stop offset="70%" stopColor="#e8c98a" stopOpacity="0.15" />
          <stop offset="100%" stopColor="#e8c98a" stopOpacity="0" />
        </radialGradient>
      </defs>

      <circle cx="330" cy="250" r="180" fill="url(#u16glow)" opacity={0.5 + 0.3 * p} />

      <VesselCup x={330} y={250 + bob * 0.4} scale={1.15} phase={frame * 0.04} theme={theme} />

      <g opacity={spillOpacity}>
        <path
          d={`M 330 250 Q 300 ${spillY} 285 ${spillY + 55}`}
          stroke="#c9a35c"
          strokeWidth="3"
          fill="none"
          strokeLinecap="round"
        />
        <circle cx="285" cy={spillY + 62} r={3 + 2 * spill} fill="#c9a35c" />
      </g>

      <FlowArrow
        x1={520}
        y1={250}
        x2={700}
        y2={250}
        progress={p}
        label="守中"
        curved={false}
        theme={theme}
      />

      <g transform={`translate(0 ${hover})`}>
        <VesselCup x={900} y={250} scale={1.15} phase={frame * 0.03 + 2} theme={theme} />
      </g>

      <path
        d={arcPath}
        stroke="#e8c98a"
        strokeWidth="2.5"
        fill="none"
        strokeLinecap="round"
        opacity={p2 * 0.85}
        strokeDasharray="6 8"
      />

      <ConceptPill x={330} y={455} text="满则溢" highlight={false} theme={theme} />
      <ConceptPill x={900} y={455} text="空则容" highlight={true} theme={theme} />
    </g>
  );
};

const ShotAnim_17_scene_05_shot_02: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration * 0.85], [0, 1], {extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.12);
  const windPuff = interpolate(frame, [10, 70], [0, 1], {extrapolateRight: "clamp", easing: Easing.out(Easing.quad)});
  const cupFill = interpolate(frame, [0, 60], [0, 1], {extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const windLines = [0, 1, 2, 3].map(i => {
    const t = ((frame * 0.03 + i * 0.25) % 1);
    return {x: 330 + t * 170, o: Math.sin(t * Math.PI) * windPuff * 0.7, yOff: (i - 1.5) * 14};
  });
  const cupGlow = 0.35 + 0.25 * breathe;
  return (<g>
    <defs>
      <radialGradient id="u17cupGlow" cx="0.5" cy="0.5" r="0.5">
        <stop offset="0%" stopColor="#f7e2a8" stopOpacity={cupGlow}/>
        <stop offset="100%" stopColor="#f7e2a8" stopOpacity="0"/>
      </radialGradient>
      <linearGradient id="u17bellows" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stopColor="#8a6d4a"/>
        <stop offset="50%" stopColor="#c9a878"/>
        <stop offset="100%" stopColor="#6d5334"/>
      </linearGradient>
    </defs>

    {/* 左侧：风箱 */}
    <g transform="translate(260 250)">
      <ellipse cx="0" cy="118" rx="150" ry="14" fill="#000" opacity="0.18"/>
      {/* 风箱主体 */}
      <rect x="-110" y="-70" width="220" height="140" rx="10" fill="url(#u17bellows)" opacity="0.95"/>
      {/* 风箱褶皱 */}
      {[0,1,2,3,4,5].map(i => (
        <line key={i} x1={-90 + i * 36} y1="-64" x2={-90 + i * 36} y2="64"
          stroke="#3d2c17" strokeWidth="3" opacity={0.55}/>
      ))}
      {/* 风箱内腔（空） */}
      <rect x="-88" y="-52" width="176" height="104" rx="6" fill="#1a1410" opacity={0.55}/>
      {/* 活塞推杆 */}
      <rect x={-118 - 18 * p} y="-8" width="56" height="16" rx="4" fill="#4a3826"/>
      <circle cx={-128 - 18 * p} cy="0" r="12" fill="#6d5334" stroke="#3d2c17" strokeWidth="3"/>
      {/* 出风口 */}
      <path d="M110,-26 L150,-36 L150,36 L110,26 Z" fill="#6d5334" opacity="0.9"/>
      {/* 鼓出的风 */}
      {windLines.map((w, i) => (
        <path key={i} d={`M${w.x},${-30 + w.yOff} q30,-10 60,0`}
          stroke="#e8d9b8" strokeWidth="4" fill="none" strokeLinecap="round" opacity={w.o}/>
      ))}
    </g>

    {/* 中间箭头：空 → 鼓风 */}
    <FlowArrow x1={430} y1={250} x2={560} y2={250} progress={p} label="虚则鼓" curved={false} theme={theme}/>

    {/* 右侧：虚空器皿 */}
    <g transform="translate(760 250)">
      <circle cx="0" cy="-10" r="120" fill="url(#u17cupGlow)"/>
      <VesselCup x={0} y={0} scale={1.15} phase={p} theme={theme} opacity={1}/>
      {/* 容物：缓缓落入的光点 */}
      {[0,1,2,3,4].map(i => {
        const t = ((frame * 0.025 + i * 0.2) % 1);
        const yy = -120 + t * 100;
        return <circle key={i} cx={-30 + i * 15} cy={yy} r={3.5}
          fill="#f7e2a8" opacity={Math.sin(t * Math.PI) * cupFill * 0.9}/>;
      })}
      {/* 器皿内虚空微光 */}
      <ellipse cx="0" cy="-6" rx={44 * cupFill} ry={10 * cupFill} fill="#f7e2a8" opacity={0.28}/>
    </g>

    {/* 底部概念标签 */}
    <ConceptPill x={300} y={455} text="风箱虚" highlight={false} theme={theme}/>
    <ConceptPill x={600} y={455} text="守中" highlight={true} theme={theme}/>
    <ConceptPill x={900} y={455} text="心容物" highlight={false} theme={theme}/>
  </g>);
};

const ShotAnim_19_scene_06_shot_01: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration * 0.85], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const sway = Math.sin(frame * 0.045);
  const sway2 = Math.sin(frame * 0.045 + 1.6);
  const breath = 0.5 + 0.5 * Math.sin(frame * 0.06);

  // 天光自上而下均匀铺开（不偏不倚）
  const rayGrow = interpolate(frame, [0, 42], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  // 左右两株对称生长，速度完全一致 = 不偏私
  const grow = interpolate(frame, [10, 70], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const stemH = 150 * grow;

  const cx = 600;

  return (
    <g>
      <defs>
        <radialGradient id="u19SunGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FFF3C4" stopOpacity={0.85} />
          <stop offset="55%" stopColor="#FFD98A" stopOpacity={0.28} />
          <stop offset="100%" stopColor="#FFD98A" stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u19Ray" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#FFE9A8" stopOpacity={0.55} />
          <stop offset="100%" stopColor="#FFE9A8" stopOpacity={0} />
        </linearGradient>
        <linearGradient id="u19Ground" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#4A4038" stopOpacity={0.55} />
          <stop offset="100%" stopColor="#2E2722" stopOpacity={0.12} />
        </linearGradient>
      </defs>

      {/* 上半：天穹圆日，光均匀洒下 */}
      <circle cx={cx} cy={118} r={92} fill="url(#u19SunGlow)" opacity={0.6 + 0.4 * breath} />
      <circle cx={cx} cy={118} r={40} fill="#FFF6D8" opacity={0.95} />
      <circle cx={cx} cy={118} r={40} fill="none" stroke="#FFE7A6" strokeWidth={2} opacity={0.7} />

      {/* 均匀放射的光束：左右对称，无偏无私 */}
      {[-3, -2, -1, 1, 2, 3].map((k) => {
        const ang = k * 0.26;
        const x2 = cx + Math.sin(ang) * 300;
        const y2 = 118 + Math.cos(ang) * 300;
        return (
          <line
            key={k}
            x1={cx}
            y1={118}
            x2={cx + (x2 - cx) * rayGrow}
            y2={118 + (y2 - 118) * rayGrow}
            stroke="url(#u19Ray)"
            strokeWidth={14}
            strokeLinecap="round"
            opacity={0.35 + 0.25 * breath}
          />
        );
      })}

      {/* 下半：地平根基 */}
      <rect x={150} y={352} width={900} height={104} fill="url(#u19Ground)" rx={6} />
      <line x1={150} y1={352} x2={1050} y2={352} stroke="#6B5B4A" strokeWidth={2.5} opacity={0.6} />

      {/* 左右对称双株：同等光照，同等生长 */}
      {[-1, 1].map((side) => {
        const bx = cx + side * 210;
        const swayV = side === -1 ? sway : sway2;
        const tipX = bx + swayV * 16;
        const tipY = 352 - stemH;
        const leafDir = side;
        return (
          <g key={side}>
            <path
              d={`M ${bx} 352 C ${bx + swayV * 6} ${352 - stemH * 0.4}, ${tipX - leafDir * 10} ${352 - stemH * 0.75}, ${tipX} ${tipY}`}
              stroke="#7C9A6B"
              strokeWidth={4}
              fill="none"
              strokeLinecap="round"
            />
            {/* 对称叶片 */}
            <ellipse
              cx={tipX + leafDir * 20}
              cy={tipY + 22}
              rx={22 * grow}
              ry={11 * grow}
              fill="#8FB07A"
              transform={`rotate(${leafDir * 24} ${tipX} ${tipY + 22})`}
              opacity={0.9}
            />
            <ellipse
              cx={tipX - leafDir * 20}
              cy={tipY + 34}
              rx={20 * grow}
              ry={10 * grow}
              fill="#A2C08C"
              transform={`rotate(${-leafDir * 24} ${tipX} ${tipY + 34})`}
              opacity={0.85}
            />
            <ellipse
              cx={tipX}
              cy={tipY - 6}
              rx={14 * grow}
              ry={9 * grow}
              fill="#B7D2A0"
              opacity={0.9}
            />
            {/* 根部光斑 */}
            <ellipse cx={bx} cy={352} rx={34} ry={8} fill="#FFE9A8" opacity={0.22 + 0.12 * breath} />
          </g>
        );
      })}

      {/* 中央平衡轴：不偏不倚 */}
      <line
        x1={cx}
        y1={150}
        x2={cx}
        y2={150 + 200 * grow}
        stroke="#FFE7A6"
        strokeWidth={2}
        strokeDasharray="6 8"
        opacity={0.55}
      />

      {/* 流动箭头：光自天而落，均分两侧 */}
      <FlowArrow x1={cx} y1={172} x2={cx - 210} y2={330} progress={p} curved theme={theme} />
      <FlowArrow x1={cx} y1={172} x2={cx + 210} y2={330} progress={p} curved theme={theme} />

      {/* 语义标签 */}
      <ConceptPill x={cx - 210} y={455} text="不偏私" highlight theme={theme} />
      <ConceptPill x={cx + 210} y={455} text="不冷漠" theme={theme} />
      <ConceptPill x={cx} y={455} text="守中" highlight theme={theme} />
    </g>
  );
};

const ShotAnim_20_scene_06_shot_02: React.FC<ShotAnimProps> = ({ frame, duration, fps, theme }) => {
  const p = (a: number, b: number) => interpolate(frame, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const ease = p(0, 42);
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.055);
  const drift = Math.sin(frame * 0.04);
  const calm = p(30, 95);
  const isDark = (theme as unknown as string) === "dark";
  const ink = isDark ? "#E8E2D4" : "#2B2A26";
  const gold = isDark ? "#D9B36C" : "#9C7A3C";
  const soft = isDark ? "rgba(232,226,212," : "rgba(43,42,38,";

  // 中心大特写：一只虚空器皿，内部澄澈，不刻意地盛着一汪静水
  const cx = 600, cy = 232;
  const rimW = 150 + 14 * ease;
  const rimH = 30 + 4 * ease;
  const bodyH = 150 + 20 * ease;
  const waterY = cy + 12 + 10 * (1 - ease) + 3 * drift;
  const waterW = rimW * 0.80;

  // 周围流动粒子：不推不拉，只是缓缓环绕
  const particles = Array.from({ length: 16 }).map((_, i) => {
    const ang = (i / 16) * Math.PI * 2 + frame * 0.012;
    const rad = 250 + 26 * Math.sin(frame * 0.03 + i * 1.7);
    return {
      x: cx + Math.cos(ang) * rad,
      y: cy + Math.sin(ang) * rad * 0.46,
      r: 2.2 + 1.6 * Math.abs(Math.sin(frame * 0.05 + i)),
      o: 0.18 + 0.42 * (0.5 + 0.5 * Math.sin(frame * 0.045 + i * 0.9)),
    };
  });

  return (
    <g>
      <defs>
        <radialGradient id="u20Glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={gold} stopOpacity={0.30 * (0.6 + 0.4 * breathe)} />
          <stop offset="55%" stopColor={gold} stopOpacity={0.10} />
          <stop offset="100%" stopColor={gold} stopOpacity={0} />
        </radialGradient>
        <linearGradient id="u20Water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={isDark ? "#BFD6D8" : "#7FA6AA"} stopOpacity={0.55} />
          <stop offset="100%" stopColor={isDark ? "#6E8E92" : "#3F5F63"} stopOpacity={0.30} />
        </linearGradient>
        <clipPath id="u20Clip">
          <path d={`M ${cx - rimW} ${cy} Q ${cx} ${cy + rimH * 1.9} ${cx + rimW} ${cy} L ${cx + rimW * 0.72} ${cy + bodyH} Q ${cx} ${cy + bodyH + 44} ${cx - rimW * 0.72} ${cy + bodyH} Z`} />
        </clipPath>
      </defs>

      {/* 柔和光晕 */}
      <ellipse cx={cx} cy={cy + 40} rx={330} ry={200} fill="url(#u20Glow)" />

      {/* 环绕粒子（不刻意地流动） */}
      {particles.map((pt, i) => (
        <circle key={i} cx={pt.x} cy={pt.y} r={pt.r} fill={gold} opacity={pt.o * (0.4 + 0.6 * calm)} />
      ))}

      {/* 器皿主体 */}
      <g opacity={0.35 + 0.65 * ease}>
        <path
          d={`M ${cx - rimW} ${cy} Q ${cx} ${cy + rimH * 1.9} ${cx + rimW} ${cy} L ${cx + rimW * 0.72} ${cy + bodyH} Q ${cx} ${cy + bodyH + 44} ${cx - rimW * 0.72} ${cy + bodyH} Z`}
          fill="none"
          stroke={ink}
          strokeWidth={3.2}
          strokeLinejoin="round"
        />
        {/* 器口椭圆 */}
        <ellipse cx={cx} cy={cy} rx={rimW} ry={rimH} fill="none" stroke={ink} strokeWidth={2.6} opacity={0.85} />
      </g>

      {/* 器内静水（不刻意，自然澄澈） */}
      <g clipPath="url(#u20Clip)">
        <rect x={cx - waterW} y={waterY} width={waterW * 2} height={bodyH + 60} fill="url(#u20Water)" opacity={0.5 + 0.5 * calm} />
        <path
          d={`M ${cx - waterW} ${waterY} Q ${cx} ${waterY + 10 * drift} ${cx + waterW} ${waterY}`}
          fill="none"
          stroke={isDark ? "#DDEBEC" : "#5E868A"}
          strokeWidth={2}
          opacity={0.75}
        />
        <ellipse cx={cx} cy={waterY + 6} rx={waterW * 0.9} ry={6 + 2 * breathe} fill="none" stroke={isDark ? "#DDEBEC" : "#5E868A"} strokeWidth={1.4} opacity={0.35} />
      </g>

      {/* 中心静点：不刻意的心 */}
      <circle cx={cx} cy={cy + 92} r={7 + 2 * breathe} fill={gold} opacity={0.55 + 0.35 * breathe} />

      {/* 左右不推不拉的箭头（不刻意） */}
      <FlowArrow x1={cx - 300} y1={cy + 60} x2={cx - 190} y2={cy + 60} progress={ease} label="不推" curved theme={theme} />
      <FlowArrow x1={cx + 300} y1={cy + 60} x2={cx + 190} y2={cy + 60} progress={ease} label="不拉" curved theme={theme} />

      {/* 底部核心概念词 */}
      <ConceptPill x={cx - 150} y={455} text="不刻意" highlight theme={theme} />
      <ConceptPill x={cx + 150} y={455} text="守中" theme={theme} />
    </g>
  );
};

const ShotAnim_21_scene_06_shot_03: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = interpolate(frame, [0, duration * 0.85], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)});
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.055);
  const scroll = frame * 0.9;

  const bellowsTop = 150 - breathe * 14;
  const bellowsBot = 250 + breathe * 14;
  const bellowsMid = (bellowsTop + bellowsBot) / 2;
  const bellowsH = bellowsBot - bellowsTop;

  const hubX = 860;
  const hubY = 200;
  const hubR = 58 + breathe * 5;

  const rippleR = 26 + ((scroll % 70) / 70) * 46;
  const rippleOp = 0.55 * (1 - (scroll % 70) / 70);

  return (
    <g>
      <defs>
        <radialGradient id="u21hubGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#f6d9a0" stopOpacity={0.55} />
          <stop offset="60%" stopColor="#e8b978" stopOpacity={0.18} />
          <stop offset="100%" stopColor="#e8b978" stopOpacity={0} />
        </radialGradient>
      </defs>

      <MountainMist x={600} y={430} scale={1.5} opacity={0.28} phase={frame * 0.02} theme={theme} />

      <g opacity={0.9}>
        <path d={`M 250 ${bellowsTop} Q 330 ${bellowsTop - 22} 410 ${bellowsTop}`} stroke="#c9a86a" strokeWidth={4} fill="none" strokeLinecap="round" />
        <path d={`M 250 ${bellowsBot} Q 330 ${bellowsBot + 22} 410 ${bellowsBot}`} stroke="#c9a86a" strokeWidth={4} fill="none" strokeLinecap="round" />
        {[0, 1, 2, 3, 4].map((i) => {
          const y = bellowsTop + (bellowsH * (i + 0.5)) / 5;
          const inset = 18 + i * 2;
          return (
            <line key={i} x1={250 + inset} y1={y} x2={410 - inset} y2={y} stroke="#b8945a" strokeWidth={2} opacity={0.6} strokeLinecap="round" />
          );
        })}
        <path d={`M 250 ${bellowsTop} L 250 ${bellowsBot}`} stroke="#a8824a" strokeWidth={5} strokeLinecap="round" />
        <path d={`M 410 ${bellowsTop} L 410 ${bellowsBot}`} stroke="#a8824a" strokeWidth={5} strokeLinecap="round" />
        <circle cx={330} cy={bellowsMid} r={10 + breathe * 4} fill="#f6d9a0" opacity={0.25 + breathe * 0.35} />
      </g>

      <FlowArrow x1={430} y1={bellowsMid} x2={620} y2={bellowsMid} progress={p} curved={false} label="守中" theme={theme} />

      {[0, 1, 2].map((i) => {
        const t = ((frame + i * 30) % 90) / 90;
        const cx = 660 + t * 120;
        const cy = bellowsMid + Math.sin(t * Math.PI * 2 + i) * 26;
        return <circle key={i} cx={cx} cy={cy} r={4.5 - t * 2} fill="#f6d9a0" opacity={(1 - t) * 0.75} />;
      })}

      <g>
        <circle cx={hubX} cy={hubY} r={hubR + 34} fill="url(#u21hubGlow)" />
        <circle cx={hubX} cy={hubY} r={hubR} fill="none" stroke="#c9a86a" strokeWidth={3} opacity={0.85} />
        <circle cx={hubX} cy={hubY} r={hubR - 16} fill="none" stroke="#e8c98a" strokeWidth={2} opacity={0.5} />
        <circle cx={hubX} cy={hubY} r={rippleR} fill="none" stroke="#f6d9a0" strokeWidth={2} opacity={rippleOp} />
        <circle cx={hubX} cy={hubY} r={12} fill="#f6d9a0" opacity={0.7} />
        <text x={hubX} y={hubY + 5} textAnchor="middle" fontSize={18} fill="#3a2a14" fontFamily="serif" fontWeight="bold">中</text>
      </g>

      <PersonViewer x={1040} y={bellowsMid + 22} scale={0.78} facing="left" glow={0.35} theme={theme} />

      <ConceptPill x={330} y={455} text="橐龠虚空" highlight={false} theme={theme} />
      <ConceptPill x={600} y={455} text="生生不息" highlight={true} theme={theme} />
      <ConceptPill x={860} y={455} text="不如守中" highlight={true} theme={theme} />
    </g>
  );
};

const ShotAnim_22_scene_06_shot_04: React.FC<ShotAnimProps> = ({frame, duration, fps, theme}) => {
  const p = Math.min(1, Math.max(0, frame / Math.max(1, duration - 1)));
  const ease = (t: number) => 1 - Math.pow(1 - t, 3);
  const e = ease(p);
  const breathe = 0.5 + 0.5 * Math.sin(frame * 0.045);
  const soft = 1 - e;

  const leftX = 330, rightX = 870, midX = 600, cy = 205;

  // 天平：从轻微倾斜回到水平
  const tilt = (1 - e) * 6 * Math.sin(frame * 0.06 + 0.6) + soft * 4;
  const tiltDeg = tilt.toFixed(2);

  // 小舟顺流而下
  const boatX = interpolate(e, [0, 1], [midX - 70, midX + 55]);
  const boatBob = Math.sin(frame * 0.07) * 3;

  // 水波扩散
  const rippleR = interpolate(p, [0, 1], [26, 120]);

  return (
    <g>
      <defs>
        <radialGradient id="u22Glow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#FFE9B8" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#FFE9B8" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="u22Mist" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#8FA9B8" stopOpacity="0.0" />
          <stop offset="55%" stopColor="#8FA9B8" stopOpacity="0.28" />
          <stop offset="100%" stopColor="#8FA9B8" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* 中央柔光：和光同尘 */}
      <circle cx={midX} cy={cy - 20} r={210} fill="url(#u22Glow)" opacity={0.55 + 0.35 * breathe} />

      {/* 左侧：内心天平（守中） */}
      <g transform={`translate(${leftX}, ${cy})`}>
        <g transform={`rotate(${tiltDeg})`}>
          <line x1={-92} y1={0} x2={92} y2={0} stroke="#D9C7A3" strokeWidth={5} strokeLinecap="round" />
          <line x1={0} y1={0} x2={0} y2={-66} stroke="#D9C7A3" strokeWidth={5} strokeLinecap="round" />
          <circle cx={0} cy={-72} r={9} fill="#F4E3BE" />
          {/* 左盘 */}
          <g transform="translate(-92, 0)">
            <line x1={0} y1={0} x2={-22} y2={48} stroke="#B9A67E" strokeWidth={2.5} />
            <line x1={0} y1={0} x2={22} y2={48} stroke="#B9A67E" strokeWidth={2.5} />
            <path d="M -26 48 Q 0 74 26 48 Z" fill="#C9B58C" opacity={0.9} />
          </g>
          {/* 右盘 */}
          <g transform="translate(92, 0)">
            <line x1={0} y1={0} x2={-22} y2={48} stroke="#B9A67E" strokeWidth={2.5} />
            <line x1={0} y1={0} x2={22} y2={48} stroke="#B9A67E" strokeWidth={2.5} />
            <path d="M -26 48 Q 0 74 26 48 Z" fill="#C9B58C" opacity={0.9} />
          </g>
        </g>
        {/* 底座 */}
        <path d="M -34 100 L 34 100 L 22 78 L -22 78 Z" fill="#8E7B57" />
        <line x1={-40} y1={100} x2={40} y2={100} stroke="#6E5E40" strokeWidth={4} strokeLinecap="round" />
      </g>

      {/* 右侧：静水小舟（顺其自然） */}
      <g>
        {/* 水面 */}
        <path d={`M ${rightX - 150} ${cy + 96} Q ${rightX - 75} ${cy + 86} ${rightX} ${cy + 96} T ${rightX + 150} ${cy + 96}`}
          fill="none" stroke="#7FB0C4" strokeWidth={3.5} strokeLinecap="round" opacity={0.85} />
        <path d={`M ${rightX - 130} ${cy + 118} Q ${rightX - 60} ${cy + 110} ${rightX + 10} ${cy + 118} T ${rightX + 140} ${cy + 118}`}
          fill="none" stroke="#7FB0C4" strokeWidth={2.5} strokeLinecap="round" opacity={0.5} />
        {/* 涟漪 */}
        <ellipse cx={boatX} cy={cy + 92} rx={rippleR} ry={rippleR * 0.22}
          fill="none" stroke="#A9D2E0" strokeWidth={2} opacity={(1 - p) * 0.8} />
        {/* 小舟 */}
        <g transform={`translate(${boatX}, ${cy + 78 + boatBob})`}>
          <path d="M -52 0 Q 0 26 52 0 L 40 -12 L -40 -12 Z" fill="#8A6A48" />
          <path d="M -52 0 Q 0 26 52 0" fill="none" stroke="#5E472E" strokeWidth={3} />
          {/* 舟中人剪影 */}
          <circle cx={6} cy={-30} r={8} fill="#3A4A52" />
          <path d="M -6 -22 Q 6 -30 18 -22 L 16 -8 L -4 -8 Z" fill="#3A4A52" />
          <line x1={24} y1={-26} x2={48} y2={-52} stroke="#5E472E" strokeWidth={3} strokeLinecap="round" />
        </g>
      </g>

      {/* 中央：流动箭头（少说多做） */}
      <FlowArrow x1={midX - 24} y1={cy - 8} x2={midX + 24} y2={cy - 8} progress={e} label="守中" curved theme={theme} />

      {/* 底部概念标签 */}
      <ConceptPill x={midX - 150} y={455} text="少言" highlight={p > 0.4} theme={theme} />
      <ConceptPill x={midX} y={455} text="守中" highlight theme={theme} />
      <ConceptPill x={midX + 150} y={455} text="自然" highlight={p > 0.6} theme={theme} />
    </g>
  );
};

export const GENERATED_SCENES: Record<string, React.FC<ShotAnimProps>> = {
  "scene-01-shot-01": ShotAnim_00_scene_01_shot_01,
  "scene-01-shot-02": ShotAnim_01_scene_01_shot_02,
  "scene-01-shot-03": ShotAnim_02_scene_01_shot_03,
  "scene-01-shot-05": ShotAnim_04_scene_01_shot_05,
  "scene-01-shot-06": ShotAnim_05_scene_01_shot_06,
  "scene-02-shot-01": ShotAnim_06_scene_02_shot_01,
  "scene-02-shot-02": ShotAnim_07_scene_02_shot_02,
  "scene-02-shot-03": ShotAnim_08_scene_02_shot_03,
  "scene-03-shot-01": ShotAnim_10_scene_03_shot_01,
  "scene-03-shot-02": ShotAnim_11_scene_03_shot_02,
  "scene-03-shot-03": ShotAnim_12_scene_03_shot_03,
  "scene-04-shot-01": ShotAnim_13_scene_04_shot_01,
  "scene-04-shot-03": ShotAnim_15_scene_04_shot_03,
  "scene-05-shot-01": ShotAnim_16_scene_05_shot_01,
  "scene-05-shot-02": ShotAnim_17_scene_05_shot_02,
  "scene-06-shot-01": ShotAnim_19_scene_06_shot_01,
  "scene-06-shot-02": ShotAnim_20_scene_06_shot_02,
  "scene-06-shot-03": ShotAnim_21_scene_06_shot_03,
  "scene-06-shot-04": ShotAnim_22_scene_06_shot_04
};
