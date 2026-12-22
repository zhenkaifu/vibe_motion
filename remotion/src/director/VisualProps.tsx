import React from 'react';
import type {VisualTheme} from './themes';

type BaseProp = {
  x?: number;
  y?: number;
  scale?: number;
  opacity?: number;
  theme: VisualTheme;
};

const toNum = (v: number | boolean | undefined, fallback: number, trueVal = 1): number =>
  typeof v === 'boolean' ? (v ? trueVal : 0) : (v ?? fallback);

const toBool = (v: boolean | number | undefined, fallback: boolean): boolean =>
  typeof v === 'number' ? v > 0.5 : (v ?? fallback);

/** 1. 精致智能手机与无限上滑视频流 */
export const PhoneFeed: React.FC<BaseProp & {scroll?: number; swipePhase?: number; idPrefix?: string}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  scroll = 0,
  swipePhase = 0,
  idPrefix = 'vp-phone',
}) => {
  const s = ((scroll % 116) + 116) % 116;
  const fingerY = 120 - ((swipePhase % 1) * 150);
  const fingerOp = Math.sin((swipePhase % 1) * Math.PI);
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <rect x={-105} y={-185} width={210} height={370} rx={30} fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3} />
      <rect x={-32} y={-172} width={64} height={6} rx={3} fill={theme.border} />
      <clipPath id={`${idPrefix}-clip`}>
        <rect x={-92} y={-156} width={184} height={316} rx={18} />
      </clipPath>
      <g clipPath={`url(#${idPrefix}-clip)`}>
        {[-1, 0, 1, 2, 3].map((k) => (
          <g key={k} transform={`translate(-80 ${-145 + k * 116 - s})`}>
            <rect width={160} height={102} rx={12} fill={theme.accent} fillOpacity={0.14} stroke={theme.border} strokeWidth={1.4} />
            <rect x={12} y={12} width={88} height={54} rx={8} fill={theme.accentSecondary} fillOpacity={0.2} />
            <polygon points="50,31 50,47 64,39" fill={theme.accentBright} />
            <rect x={12} y={76} width={96} height={8} rx={4} fill={theme.text} fillOpacity={0.5} />
            <circle cx={136} cy={30} r={10} fill={theme.accent} fillOpacity={0.4} />
            <circle cx={136} cy={58} r={8} fill={theme.accentSecondary} fillOpacity={0.4} />
            <circle cx={136} cy={82} r={8} fill={theme.muted} fillOpacity={0.35} />
          </g>
        ))}
        {swipePhase > 0 ? (
          <g opacity={fingerOp * 0.85}>
            <line x1={0} y1={fingerY + 46} x2={0} y2={fingerY} stroke={theme.accentBright} strokeWidth={4} strokeLinecap="round" opacity={0.45} />
            <circle cx={0} cy={fingerY} r={13} fill={theme.accentBright} fillOpacity={0.32} stroke={theme.accentBright} strokeWidth={2} />
          </g>
        ) : null}
      </g>
    </g>
  );
};

/** 2. 优雅杂志风人物剪影（干净侧面/半身剪影，彻底告别怪异简笔笑脸） */
export const PersonViewer: React.FC<BaseProp & {facing?: 'left' | 'right'; glow?: number | boolean}> = ({
  x = 0,
  y = 0,
  scale = 1,
  opacity = 1,
  theme,
  facing = 'right',
  glow = 0.5,
}) => {
  const g = toNum(glow, 0.5, 0.85);
  const flip = facing === 'left' ? -1 : 1;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale * flip} ${scale})`} opacity={opacity}>
      {/* 柔和侧缘光晕 */}
      <path
        d="M -68 155 C -72 86 -46 56 -12 52 L 24 52 C 58 56 80 88 86 155 Z"
        fill={theme.surfaceActive}
        stroke={theme.accent}
        strokeWidth={2.5}
      />
      {/* 优雅侧面头部轮廓 */}
      <path
        d="M -26 48 C -46 38 -56 12 -52 -18 C -48 -58 -18 -82 14 -78 C 40 -75 56 -52 54 -26 C 54 -14 62 -4 64 4 C 65 10 56 14 54 20 C 52 34 40 46 22 48 Z"
        fill={theme.surfaceActive}
        stroke={theme.accent}
        strokeWidth={2.6}
      />
      {/* 屏幕映在面部轮廓上的柔和金色/青色高光边缘 */}
      <path
        d="M 22 -74 C 44 -66 56 -44 54 -22 C 55 -10 63 -2 63 5 C 62 11 54 15 52 24 C 48 36 38 44 26 48"
        fill="none"
        stroke={theme.accentBright}
        strokeWidth={3.5}
        strokeLinecap="round"
        opacity={0.4 + g * 0.55}
      />
      <circle cx={34} cy={-24} r={4.5} fill={theme.accentBright} opacity={0.75 + g * 0.25} />
    </g>
  );
};

/** 3. 发光大脑与内部神经网络 */
export const BrainNodes: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => {
  const nodes: [number, number][] = [
    [-70, -30], [-25, -58], [32, -52], [72, -16],
    [-62, 26], [-8, 4], [46, 20], [10, 56],
  ];
  const links: [number, number][] = [
    [0, 1], [1, 2], [2, 3], [0, 4], [1, 5], [2, 5], [3, 6], [4, 5], [5, 6], [5, 7], [6, 7],
  ];
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <path
        d="M -95 16 C -118 -8 -108 -56 -72 -74 C -56 -96 -14 -102 18 -88 C 56 -96 96 -72 104 -32 C 122 -6 112 42 80 58 C 66 82 26 88 -4 74 C -18 96 -52 94 -64 68 C -94 64 -106 38 -95 16 Z"
        fill={theme.surface}
        stroke={theme.accent}
        strokeWidth={3}
      />
      {links.map(([a, b], i) => {
        const [x1, y1] = nodes[a];
        const [x2, y2] = nodes[b];
        const active = 0.35 + 0.55 * (0.5 + 0.5 * Math.sin(phase * 0.08 + i * 0.9));
        return (
          <line
            key={i}
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary}
            strokeWidth={2.2}
            opacity={active}
          />
        );
      })}
      {nodes.map(([nx, ny], i) => {
        const p = 0.5 + 0.5 * Math.sin(phase * 0.1 + i * 1.3);
        return (
          <g key={i}>
            <circle cx={nx} cy={ny} r={11 + p * 4} fill={theme.accent} fillOpacity={0.18 * p} />
            <circle cx={nx} cy={ny} r={5.5} fill={i % 2 === 0 ? theme.accentBright : theme.accentSecondary} />
          </g>
        );
      })}
    </g>
  );
};

/** 4. 神经突触与多巴胺光点传递 */
export const NeuronSynapse: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    <path d="M -220 0 C -140 0 -100 -68 -36 -38 C -14 -28 -14 28 -36 38 C -100 68 -140 0 -220 0" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3} />
    <path d="M 220 0 C 140 0 100 -68 36 -38 C 14 -28 14 28 36 38 C 100 68 140 0 220 0" fill={theme.surfaceActive} stroke={theme.accentSecondary} strokeWidth={3} />
    {[0, 1, 2, 3, 4].map((i) => {
      const t = ((phase * 0.018) + i * 0.2) % 1;
      const px = -24 + t * 48;
      const py = Math.sin(t * Math.PI * 2 + i * 1.4) * 32;
      const op = Math.sin(t * Math.PI);
      return (
        <g key={i} opacity={op}>
          <circle cx={px} cy={py} r={12} fill={theme.accent} fillOpacity={0.24} />
          <circle cx={px} cy={py} r={5.5} fill={theme.accentBright} />
        </g>
      );
    })}
  </g>
);

/** 5. 精密时钟（支持指针旋转与时间碎片化） */
export const ClockFace: React.FC<BaseProp & {angle?: number; shatter?: number}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  angle = 0,
  shatter = 0,
}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    <circle r={92} fill={theme.surface} stroke={theme.accent} strokeWidth={3} opacity={1 - shatter * 0.45} />
    {Array.from({length: 12}, (_, i) => {
      const a = (i / 12) * Math.PI * 2;
      const drift = shatter * (28 + (i % 3) * 18);
      const tx = Math.cos(a) * (76 + drift);
      const ty = Math.sin(a) * (76 + drift);
      return shatter > 0.05 ? (
        <rect
          key={i}
          x={tx - 8}
          y={ty - 5}
          width={16}
          height={10}
          rx={2}
          fill={theme.accent}
          opacity={0.75}
          transform={`rotate(${i * 30 + shatter * 40} ${tx} ${ty})`}
        />
      ) : (
        <line
          key={i}
          x1={Math.cos(a) * 72}
          y1={Math.sin(a) * 72}
          x2={Math.cos(a) * 82}
          y2={Math.sin(a) * 82}
          stroke={theme.muted}
          strokeWidth={i % 3 === 0 ? 3 : 1.5}
          strokeLinecap="round"
        />
      );
    })}
    <line x1={0} y1={0} x2={0} y2={-58} stroke={theme.accent} strokeWidth={4} strokeLinecap="round" transform={`rotate(${angle})`} />
    <line x1={0} y1={0} x2={42} y2={0} stroke={theme.text} strokeWidth={3.5} strokeLinecap="round" transform={`rotate(${angle * 0.12})`} />
    <circle r={7} fill={theme.accentBright} />
  </g>
);

/** 6. 建筑感流动沙漏 */
export const Hourglass: React.FC<BaseProp & {progress?: number}> = ({x, y, scale = 1, opacity = 1, theme, progress = 0.35}) => {
  const p = Math.max(0.05, Math.min(0.95, progress));
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <path d="M -68 -108 L 68 -108 L 10 0 L 68 108 L -68 108 L -10 0 Z" fill={theme.surface} stroke={theme.accent} strokeWidth={3} />
      <line x1={-80} y1={-108} x2={80} y2={-108} stroke={theme.text} strokeWidth={5} strokeLinecap="round" />
      <line x1={-80} y1={108} x2={80} y2={108} stroke={theme.text} strokeWidth={5} strokeLinecap="round" />
      <polygon points={`${-52 * (1 - p * 0.7)},${-90 + p * 65} ${52 * (1 - p * 0.7)},${-90 + p * 65} 0,-8`} fill={theme.accent} fillOpacity={0.5} />
      <polygon points={`-58,102 58,102 0,${102 - 74 * p}`} fill={theme.accentSecondary} fillOpacity={0.55} />
      <line x1={0} y1={-4} x2={0} y2={92} stroke={theme.accentBright} strokeWidth={2.5} strokeDasharray="5 6" strokeDashoffset={-p * 120} />
    </g>
  );
};

/** 7. 算法雷达扫描仪 */
export const RadarDish: React.FC<BaseProp & {angle?: number}> = ({x, y, scale = 1, opacity = 1, theme, angle = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    {[42, 84, 126].map((r) => (
      <circle key={r} r={r} fill="none" stroke={theme.border} strokeWidth={1.6} />
    ))}
    <line x1={-130} y1={0} x2={130} y2={0} stroke={theme.border} strokeWidth={1.2} />
    <line x1={0} y1={-130} x2={0} y2={130} stroke={theme.border} strokeWidth={1.2} />
    <g transform={`rotate(${angle})`}>
      <path d="M 0 0 L 126 0 A 126 126 0 0 0 109 -63 Z" fill={theme.accent} fillOpacity={0.26} />
      <line x1={0} y1={0} x2={126} y2={0} stroke={theme.accent} strokeWidth={3} />
    </g>
    <circle r={7} fill={theme.accentBright} />
  </g>
);

/** 8. 精致点赞爱心 */
export const HeartIcon: React.FC<BaseProp & {filled?: boolean | number}> = ({x = 0, y = 0, scale = 1, opacity = 1, theme, filled = true}) => {
  const isFilled = toBool(filled, true);
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <path
        d="M 0 28 C -26 8 -40 -10 -40 -26 C -40 -42 -26 -52 -12 -52 C -2 -52 0 -42 0 -38 C 0 -42 2 -52 12 -52 C 26 -52 40 -42 40 -26 C 40 -10 26 8 0 28 Z"
        fill={isFilled ? theme.accent : 'none'}
        fillOpacity={isFilled ? 0.35 : 0}
        stroke={theme.accent}
        strokeWidth={3.5}
        strokeLinejoin="round"
      />
    </g>
  );
};

/** 9. 精致通知铃铛（支持震动与静音关闭） */
export const BellAlert: React.FC<BaseProp & {wobble?: number | boolean; muted?: boolean | number}> = ({
  x = 0,
  y = 0,
  scale = 1,
  opacity = 1,
  theme,
  wobble = 0,
  muted = false,
}) => {
  const w = toNum(wobble, 0, 8);
  const isMuted = toBool(muted, false);
  return (
    <g transform={`translate(${x} ${y}) scale(${scale}) rotate(${w})`} opacity={opacity}>
      <path
        d="M -38 24 L 38 24 C 30 14 28 -4 28 -18 C 28 -42 15 -56 0 -56 C -15 -56 -28 -42 -28 -18 C -28 -4 -30 14 -38 24 Z"
        fill={theme.surfaceActive}
        stroke={isMuted ? theme.muted : theme.accent}
        strokeWidth={3}
      />
      <path d="M -11 26 A 11 11 0 0 0 11 26" fill="none" stroke={isMuted ? theme.muted : theme.accent} strokeWidth={3} />
      {!isMuted ? <circle cx={26} cy={-40} r={10} fill={theme.accentSecondary} /> : null}
      {isMuted ? <line x1={-46} y1={-46} x2={46} y2={42} stroke={theme.accent} strokeWidth={4.5} strokeLinecap="round" /> : null}
    </g>
  );
};

/** 10. 动态开关滑块（on ∈ [0,1] 或 boolean） */
export const ToggleSwitch: React.FC<BaseProp & {on?: number | boolean; label?: string}> = ({
  x = 0,
  y = 0,
  scale = 1,
  opacity = 1,
  theme,
  on = 1,
  label = '',
}) => {
  const t = Math.max(0, Math.min(1, toNum(on, 1, 1)));
  const knobX = -32 + t * 64;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <rect
        x={-62}
        y={-30}
        width={124}
        height={60}
        rx={30}
        fill={t > 0.5 ? theme.accent : theme.surface}
        fillOpacity={t > 0.5 ? 0.35 : 0.9}
        stroke={t > 0.5 ? theme.accent : theme.border}
        strokeWidth={3}
      />
      <circle cx={knobX} cy={0} r={22} fill={t > 0.5 ? theme.accentBright : theme.muted} />
      {label ? (
        <text x={0} y={56} textAnchor="middle" fill={theme.text} fontFamily={theme.fontBody} fontSize={22} fontWeight={700}>
          {label}
        </text>
      ) : null}
    </g>
  );
};

/** 11. 真实齿廓机械齿轮 */
export const GearUnit: React.FC<BaseProp & {r?: number; rot?: number; teeth?: number; secondary?: boolean}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  r = 66,
  rot = 0,
  teeth = 10,
  secondary = false,
}) => {
  const color = secondary ? theme.accentSecondary : theme.accent;
  const pts: string[] = [];
  for (let i = 0; i < teeth * 2; i++) {
    const a = (i / (teeth * 2)) * Math.PI * 2;
    const rad = i % 2 === 0 ? r : r * 0.82;
    pts.push(`${(Math.cos(a) * rad).toFixed(1)},${(Math.sin(a) * rad).toFixed(1)}`);
  }
  return (
    <g transform={`translate(${x} ${y}) scale(${scale}) rotate(${rot})`} opacity={opacity}>
      <polygon points={pts.join(' ')} fill={theme.surfaceActive} stroke={color} strokeWidth={2.6} strokeLinejoin="round" />
      <circle r={r * 0.44} fill="none" stroke={color} strokeWidth={2.5} opacity={0.7} />
      <circle r={r * 0.18} fill={color} />
    </g>
  );
};

/** 12. 翻开的书卷/知识图册 */
export const OpenBook: React.FC<BaseProp & {pageLift?: number}> = ({x, y, scale = 1, opacity = 1, theme, pageLift = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    <path d="M 0 -52 C -38 -64 -92 -62 -128 -44 L -128 62 C -92 46 -38 46 0 60 Z" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={2.8} />
    <path d="M 0 -52 C 38 -64 92 -62 128 -44 L 128 62 C 92 46 38 46 0 60 Z" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={2.8} />
    {[-22, 0, 22].map((ly) => (
      <React.Fragment key={ly}>
        <line x1={-104} y1={ly} x2={-22} y2={ly - 4} stroke={theme.muted} strokeWidth={2.5} strokeLinecap="round" opacity={0.55} />
        <line x1={22} y1={ly - 4} x2={104} y2={ly} stroke={theme.muted} strokeWidth={2.5} strokeLinecap="round" opacity={0.55} />
      </React.Fragment>
    ))}
    <path
      d={`M 0 -52 C ${34 - pageLift * 68} ${-76 - Math.sin(pageLift * Math.PI) * 24} ${96 - pageLift * 192} ${-66} ${118 - pageLift * 236} -42 L ${118 - pageLift * 236} 58 C ${82 - pageLift * 164} 44 ${28 - pageLift * 56} 46 0 60 Z`}
      fill={theme.accent}
      fillOpacity={0.18}
      stroke={theme.accentBright}
      strokeWidth={2}
    />
  </g>
);

/** 13. 灵感灯泡 */
export const LightBulb: React.FC<BaseProp & {glow?: number | boolean}> = ({x = 0, y = 0, scale = 1, opacity = 1, theme, glow = 0.8}) => {
  const g = toNum(glow, 0.8, 0.9);
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <circle cy={-16} r={74} fill={theme.accent} fillOpacity={0.14 * g} />
      <path d="M -42 -20 A 46 46 0 1 1 42 -20 C 38 6 24 18 22 36 L -22 36 C -24 18 -38 6 -42 -20 Z" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3} />
      <rect x={-18} y={40} width={36} height={10} rx={4} fill={theme.accent} fillOpacity={0.6} />
      <rect x={-14} y={54} width={28} height={8} rx={4} fill={theme.muted} />
      <path d="M -10 18 L 0 -10 L 10 18" fill="none" stroke={theme.accentBright} strokeWidth={2.8} strokeLinecap="round" />
      {[-65, -35, 0, 35, 65].map((deg) => (
        <line
          key={deg}
          x1={Math.sin((deg * Math.PI) / 180) * 60}
          y1={-18 - Math.cos((deg * Math.PI) / 180) * 60}
          x2={Math.sin((deg * Math.PI) / 180) * (74 + g * 10)}
          y2={-18 - Math.cos((deg * Math.PI) / 180) * (74 + g * 10)}
          stroke={theme.accentBright}
          strokeWidth={2.8}
          strokeLinecap="round"
          opacity={0.4 + g * 0.6}
        />
      ))}
    </g>
  );
};

/** 14. 守护盾牌/锁 */
export const LockShield: React.FC<BaseProp & {locked?: boolean | number}> = ({x = 0, y = 0, scale = 1, opacity = 1, theme, locked = true}) => {
  const isLocked = toBool(locked, true);
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <path d="M 0 -86 L 68 -56 L 68 6 C 68 54 36 82 0 98 C -36 82 -68 54 -68 6 L -68 -56 Z" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3.2} />
      <rect x={-22} y={-2} width={44} height={36} rx={8} fill={theme.accent} fillOpacity={0.28} stroke={theme.accent} strokeWidth={2.5} />
      <path d={isLocked ? 'M -13 -2 L -13 -18 A 13 13 0 0 1 13 -18 L 13 -2' : 'M -13 -2 L -13 -24 A 13 13 0 0 1 13 -24'} fill="none" stroke={theme.accentBright} strokeWidth={3} strokeLinecap="round" />
      <circle cy={15} r={5} fill={theme.accentBright} />
    </g>
  );
};

/** 15. 精致放大镜 */
export const MagnifierLens: React.FC<BaseProp & {rot?: number}> = ({x, y, scale = 1, opacity = 1, theme, rot = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale}) rotate(${rot})`} opacity={opacity}>
    <circle cx={-12} cy={-12} r={54} fill={theme.accent} fillOpacity={0.1} stroke={theme.accent} strokeWidth={4} />
    <path d="M -38 -26 A 34 34 0 0 1 -6 -44" fill="none" stroke={theme.accentBright} strokeWidth={3} strokeLinecap="round" opacity={0.75} />
    <line x1={28} y1={28} x2={72} y2={72} stroke={theme.accent} strokeWidth={9} strokeLinecap="round" />
  </g>
);

/** 16. 火箭与推进焰 */
export const RocketShip: React.FC<BaseProp & {rot?: number; flame?: number}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  rot = 35,
  flame = 1,
}) => (
  <g transform={`translate(${x} ${y}) scale(${scale}) rotate(${rot})`} opacity={opacity}>
    <path d="M 0 -84 C 32 -44 34 10 24 44 L -24 44 C -34 10 -32 -44 0 -84 Z" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3} />
    <path d="M -26 14 L -52 48 L -22 42 Z" fill={theme.accentSecondary} fillOpacity={0.5} stroke={theme.accentSecondary} strokeWidth={2} />
    <path d="M 26 14 L 52 48 L 22 42 Z" fill={theme.accentSecondary} fillOpacity={0.5} stroke={theme.accentSecondary} strokeWidth={2} />
    <circle cy={-16} r={14} fill={theme.accent} fillOpacity={0.32} stroke={theme.accentBright} strokeWidth={2.5} />
    <path d={`M -14 48 Q 0 ${86 + flame * 24} 14 48 Z`} fill={theme.accentBright} fillOpacity={0.75} />
  </g>
);

/** 17. 物理倾斜天平 */
export const BalanceScale: React.FC<BaseProp & {tiltDeg?: number; leftLabel?: string; rightLabel?: string}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  tiltDeg = 0,
  leftLabel = '',
  rightLabel = '',
}) => {
  const rad = (tiltDeg * Math.PI) / 180;
  const arm = 195;
  const lx = -Math.cos(rad) * arm;
  const ly = -Math.sin(rad) * arm;
  const rx = Math.cos(rad) * arm;
  const ry = Math.sin(rad) * arm;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <polygon points="-38,145 38,145 0,14" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={2.5} />
      <line x1={-110} y1={145} x2={110} y2={145} stroke={theme.accent} strokeWidth={3} />
      <line x1={lx} y1={ly} x2={rx} y2={ry} stroke={theme.text} strokeWidth={5} strokeLinecap="round" />
      <circle r={14} fill={theme.accent} />
      <line x1={lx} y1={ly} x2={lx} y2={ly + 48} stroke={theme.accent} strokeWidth={2.2} />
      <path d={`M ${lx - 54} ${ly + 48} Q ${lx} ${ly + 76} ${lx + 54} ${ly + 48} Z`} fill={theme.accent} fillOpacity={0.28} stroke={theme.accent} strokeWidth={2.4} />
      {leftLabel ? (
        <text x={lx} y={ly - 22} textAnchor="middle" fill={theme.text} fontFamily={theme.fontDisplay} fontSize={26} fontWeight={800}>
          {leftLabel}
        </text>
      ) : null}
      <line x1={rx} y1={ry} x2={rx} y2={ry + 48} stroke={theme.accentSecondary} strokeWidth={2.2} />
      <path d={`M ${rx - 54} ${ry + 48} Q ${rx} ${ry + 76} ${rx + 54} ${ry + 48} Z`} fill={theme.accentSecondary} fillOpacity={0.28} stroke={theme.accentSecondary} strokeWidth={2.4} />
      {rightLabel ? (
        <text x={rx} y={ry - 22} textAnchor="middle" fill={theme.text} fontFamily={theme.fontDisplay} fontSize={26} fontWeight={800}>
          {rightLabel}
        </text>
      ) : null}
    </g>
  );
};

/** 18. 动态上升趋势曲线图 */
export const TrendChart: React.FC<BaseProp & {progress?: number; label?: string}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  progress = 1,
  label = '',
}) => {
  const p = Math.max(0.01, Math.min(1, progress));
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <line x1={-160} y1={90} x2={160} y2={90} stroke={theme.border} strokeWidth={2.5} />
      <line x1={-160} y1={90} x2={-160} y2={-95} stroke={theme.border} strokeWidth={2.5} />
      {[-110, -45, 20, 85].map((bx, i) => {
        const bh = (38 + i * 34) * p;
        return <rect key={i} x={bx} y={90 - bh} width={34} height={bh} rx={6} fill={theme.accentSecondary} fillOpacity={0.22 + i * 0.08} />;
      })}
      <path
        d="M -145 78 Q -40 62 30 10 T 148 -84"
        fill="none"
        stroke={theme.accent}
        strokeWidth={4.5}
        strokeLinecap="round"
        pathLength={1}
        strokeDasharray="1"
        strokeDashoffset={1 - p}
      />
      {label ? (
        <text x={0} y={128} textAnchor="middle" fill={theme.muted} fontFamily={theme.fontBody} fontSize={22} fontWeight={600}>
          {label}
        </text>
      ) : null}
    </g>
  );
};

/** 19. AI 服务器/算法机柜 */
export const ServerStack: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    {[-68, 0, 68].map((ry, i) => {
      const blink = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(phase * 0.14 + i * 1.6));
      return (
        <g key={i} transform={`translate(0 ${ry})`}>
          <rect x={-96} y={-24} width={192} height={48} rx={10} fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={2.4} />
          <line x1={-70} y1={0} x2={22} y2={0} stroke={theme.border} strokeWidth={4} strokeLinecap="round" />
          <circle cx={56} cy={0} r={6} fill={theme.accent} opacity={blink} />
          <circle cx={76} cy={0} r={6} fill={theme.accentSecondary} opacity={1 - blink * 0.5} />
        </g>
      );
    })}
  </g>
);

/** 20. 动态能量连接箭头（支持中间带清晰中文标注，curved 同时兼容数字与布尔） */
export const FlowArrow: React.FC<{
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  progress?: number;
  label?: string;
  curved?: number | boolean;
  theme: VisualTheme;
}> = ({x1, y1, x2, y2, progress = 1, label = '', curved = 0, theme}) => {
  const p = Math.max(0, Math.min(1, progress));
  const curveVal = toNum(curved, 0, -40);
  const mx = (x1 + x2) / 2;
  const my = (y1 + y2) / 2 + curveVal;
  const d = curveVal ? `M ${x1} ${y1} Q ${mx} ${my} ${x2} ${y2}` : `M ${x1} ${y1} L ${x2} ${y2}`;
  const ang = (Math.atan2(y2 - my, x2 - mx) * 180) / Math.PI;
  return (
    <g opacity={p > 0.02 ? 1 : 0}>
      <path d={d} fill="none" stroke={theme.accent} strokeWidth={3.2} strokeLinecap="round" pathLength={1} strokeDasharray="1" strokeDashoffset={1 - p} />
      {p > 0.8 ? (
        <polygon points="-12,-7 4,0 -12,7" fill={theme.accent} transform={`translate(${x2} ${y2}) rotate(${ang})`} />
      ) : null}
      {label && p > 0.4 ? (
        <text x={mx} y={my - 14} textAnchor="middle" fill={theme.accentBright} fontFamily={theme.fontBody} fontSize={21} fontWeight={700}>
          {label}
        </text>
      ) : null}
    </g>
  );
};

/** 21. 语义概念锚点徽章（让每个道具和台词核心词强绑定，观众一眼看懂） */
export const ConceptPill: React.FC<BaseProp & {text: string; highlight?: boolean | number}> = ({
  x = 0,
  y = 0,
  scale = 1,
  opacity = 1,
  theme,
  text,
  highlight = false,
}) => {
  const isHi = toBool(highlight, false);
  const w = Math.max(110, text.length * 26 + 44);
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <rect
        x={-w / 2}
        y={-22}
        width={w}
        height={44}
        rx={22}
        fill={isHi ? theme.accent : theme.surfaceActive}
        fillOpacity={isHi ? 0.22 : 0.9}
        stroke={isHi ? theme.accent : theme.border}
        strokeWidth={isHi ? 2.4 : 1.6}
      />
      <text
        x={0}
        y={8}
        textAnchor="middle"
        fill={isHi ? theme.accentBright : theme.text}
        fontFamily={theme.fontBody}
        fontSize={22}
        fontWeight={750}
      >
        {text}
      </text>
    </g>
  );
};

/** 22. 紧凑数值/时间仪表牌 */
export const StatTile: React.FC<BaseProp & {label: string; value: string}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  label,
  value,
}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    <rect x={-96} y={-46} width={192} height={92} rx={14} fill={theme.surfaceActive} stroke={theme.border} strokeWidth={1.8} />
    <text x={0} y={-14} textAnchor="middle" fill={theme.muted} fontFamily={theme.fontBody} fontSize={17} fontWeight={600}>
      {label}
    </text>
    <text x={0} y={26} textAnchor="middle" fill={theme.accentBright} fontFamily={theme.fontMono} fontSize={34} fontWeight={850}>
      {value}
    </text>
  </g>
);

/** 23. 古典虚空器皿/瓷碗（支持水气涌动而不盈满，契合“道冲而用之或不盈”） */
export const VesselCup: React.FC<BaseProp & {fill?: number; phase?: number}> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  theme,
  fill = 0.55,
  phase = 0,
}) => {
  const f = Math.max(0.08, Math.min(0.88, fill));
  const waveY = 48 - f * 92;
  const ripple = Math.sin(phase * 0.08) * 5;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      {/* 器皿内部虚空与涌动水流 */}
      <path
        d={`M -92 ${waveY} Q -46 ${waveY - 10 + ripple} 0 ${waveY} T 92 ${waveY} L 76 58 Q 0 86 -76 58 Z`}
        fill={theme.accent}
        fillOpacity={0.22}
      />
      {/* 器皿优雅外轮廓 */}
      <path
        d="M -112 -52 C -106 30 -72 78 0 82 C 72 78 106 30 112 -52"
        fill="none"
        stroke={theme.accent}
        strokeWidth={3.5}
        strokeLinecap="round"
      />
      <ellipse cx={0} cy={-52} rx={112} ry={22} fill={theme.surfaceActive} fillOpacity={0.6} stroke={theme.accent} strokeWidth={3} />
      <path d="M -52 82 L -44 102 L 44 102 L 52 82" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={2.5} />
      {/* 向上升腾的虚空光点 */}
      {[0, 1, 2, 3].map((i) => {
        const t = ((phase * 0.015) + i * 0.25) % 1;
        const px = -42 + i * 28 + Math.sin(phase * 0.05 + i) * 8;
        const py = waveY - t * 95;
        return <circle key={i} cx={px} cy={py} r={3.5} fill={theme.accentBright} opacity={Math.sin(t * Math.PI) * 0.85} />;
      })}
    </g>
  );
};

/** 24. 深渊漩涡与万物本源（层叠深邃旋涡 + 涌出微光） */
export const AbyssWhirlpool: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    {[0, 1, 2, 3, 4].map((i) => {
      const rx = 148 - i * 24;
      const ry = 54 - i * 8;
      const cy = -30 + i * 24;
      return (
        <ellipse
          key={i}
          cx={0}
          cy={cy}
          rx={rx}
          ry={ry}
          fill="none"
          stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary}
          strokeWidth={2.6 - i * 0.3}
          strokeDasharray="24 14"
          strokeDashoffset={-phase * (1.2 + i * 0.5)}
          opacity={0.78 - i * 0.1}
        />
      );
    })}
    <circle cx={0} cy={58} r={16 + Math.sin(phase * 0.06) * 3} fill={theme.accent} fillOpacity={0.35} stroke={theme.accentBright} strokeWidth={2} />
    {[0, 1, 2, 3, 4].map((i) => {
      const t = ((phase * 0.014) + i * 0.2) % 1;
      const ang = i * 1.25 + t * 3.2;
      const px = Math.cos(ang) * (24 + t * 115);
      const py = 54 - t * 125;
      return <circle key={i} cx={px} cy={py} r={4} fill={theme.accentBright} opacity={Math.sin(t * Math.PI) * 0.85} />;
    })}
  </g>
);

/** 25. 澄澈水波与静谧涟漪（契合“湛兮似或存”） */
export const WaterRipple: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    {[0, 1, 2, 3].map((i) => {
      const t = ((phase * 0.012) + i * 0.25) % 1;
      const rx = 26 + t * 140;
      const ry = 10 + t * 48;
      return (
        <ellipse
          key={i}
          cx={0}
          cy={32}
          rx={rx}
          ry={ry}
          fill="none"
          stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary}
          strokeWidth={2.4 * (1 - t * 0.5)}
          opacity={(1 - t) * 0.82}
        />
      );
    })}
    {/* 水滴缓缓落下并化为清波 */}
    {(() => {
      const dt = (phase * 0.024) % 1;
      const dy = -88 + dt * 116;
      return (
        <path
          d={`M 0 ${dy - 14} C 9 ${dy} 9 ${dy + 10} 0 ${dy + 12} C -9 ${dy + 10} -9 ${dy} 0 ${dy - 14} Z`}
          fill={theme.accentBright}
          opacity={dt < 0.85 ? 0.85 : (1 - dt) * 5}
        />
      );
    })()}
  </g>
);

/** 26. 水墨层峦与流动云雾 */
export const MountainMist: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => {
  const drift = Math.sin(phase * 0.025) * 18;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <path d="M -210 85 L -110 -55 L -15 45 L 95 -80 L 210 85 Z" fill={theme.surface} stroke={theme.border} strokeWidth={2} />
      <path d="M -180 95 L -45 -22 L 55 58 L 150 -28 L 230 95 Z" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={2.4} opacity={0.9} />
      <path
        d={`M ${-190 + drift} 42 Q ${-60 + drift} 24 ${40 + drift} 46 T ${210 + drift} 36`}
        fill="none"
        stroke={theme.accentBright}
        strokeWidth={3}
        strokeLinecap="round"
        opacity={0.48}
      />
      <path
        d={`M ${-160 - drift * 0.7} 66 Q ${-20 - drift * 0.7} 52 ${100 - drift * 0.7} 70 T ${200 - drift * 0.7} 60`}
        fill="none"
        stroke={theme.accentSecondary}
        strokeWidth={2}
        strokeLinecap="round"
        opacity={0.4}
      />
    </g>
  );
};

/** 27. 柔和日光与微尘共舞（契合“和其光，同其尘”） */
export const SunHalo: React.FC<BaseProp & {soften?: number | boolean; phase?: number}> = ({
  x = 0,
  y = 0,
  scale = 1,
  opacity = 1,
  theme,
  soften = 0.5,
  phase = 0,
}) => {
  const s = Math.max(0, Math.min(1, toNum(soften, 0.5, 0.8)));
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <circle r={92 + s * 28} fill={theme.accent} fillOpacity={0.14 + (1 - s) * 0.14} />
      <circle r={54} fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3} />
      <circle r={26} fill={theme.accentBright} fillOpacity={0.75 - s * 0.3} />
      {Array.from({length: 10}, (_, i) => {
        const a = (i / 10) * Math.PI * 2 + phase * 0.01;
        const r1 = 64;
        const r2 = 82 + (1 - s) * 32;
        return (
          <line
            key={i}
            x1={Math.cos(a) * r1}
            y1={Math.sin(a) * r1}
            x2={Math.cos(a) * r2}
            y2={Math.sin(a) * r2}
            stroke={theme.accent}
            strokeWidth={2.4 - s * 0.8}
            strokeLinecap="round"
            opacity={0.85 - s * 0.4}
          />
        );
      })}
      {/* 柔和漂浮尘埃微粒 */}
      {Array.from({length: 8}, (_, i) => {
        const dx = -120 + i * 34 + Math.sin(phase * 0.04 + i) * 14;
        const dy = 74 + Math.cos(phase * 0.035 + i * 1.5) * 26;
        return <circle key={i} cx={dx} cy={dy} r={3 + (i % 2)} fill={theme.accentSecondary} opacity={0.35 + s * 0.5} />;
      })}
    </g>
  );
};

/** 28. 纷乱丝线渐次理顺（untangle ∈ [0,1]，契合“解其纷”） */
export const TangledThread: React.FC<BaseProp & {untangle?: number | boolean; phase?: number}> = ({
  x = 0,
  y = 0,
  scale = 1,
  opacity = 1,
  theme,
  untangle = 0.5,
  phase = 0,
}) => {
  const u = Math.max(0, Math.min(1, toNum(untangle, 0.5, 0.85)));
  const chaos = 1 - u;
  const offsets = [-48, -16, 16, 48];
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      {offsets.map((oy, i) => {
        const c1y = oy + Math.sin(i * 2.1 + phase * 0.04) * 95 * chaos;
        const c2y = oy - Math.cos(i * 1.7 + phase * 0.04) * 95 * chaos;
        return (
          <path
            key={i}
            d={`M -165 ${oy} C -65 ${c1y} 65 ${c2y} 165 ${oy}`}
            fill="none"
            stroke={i % 2 === 0 ? theme.accent : theme.accentSecondary}
            strokeWidth={3}
            strokeLinecap="round"
            opacity={0.85}
          />
        );
      })}
    </g>
  );
};

/** 29. 生命之树与深扎根系（成长/演变/万物本源） */
export const TreeRoots: React.FC<BaseProp & {growth?: number}> = ({x, y, scale = 1, opacity = 1, theme, growth = 1}) => {
  const g = Math.max(0.1, Math.min(1, growth));
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <line x1={-120} y1={28} x2={120} y2={28} stroke={theme.border} strokeWidth={2} />
      {/* 树干与枝桠 */}
      <path d={`M 0 28 L 0 ${28 - 105 * g}`} stroke={theme.accent} strokeWidth={5} strokeLinecap="round" />
      <path d={`M 0 ${28 - 55 * g} Q ${-42 * g} ${28 - 82 * g} ${-72 * g} ${28 - 106 * g}`} fill="none" stroke={theme.accent} strokeWidth={3} strokeLinecap="round" />
      <path d={`M 0 ${28 - 65 * g} Q ${46 * g} ${28 - 90 * g} ${74 * g} ${28 - 112 * g}`} fill="none" stroke={theme.accent} strokeWidth={3} strokeLinecap="round" />
      <circle cx={0} cy={28 - 112 * g} r={22 * g} fill={theme.accent} fillOpacity={0.22} stroke={theme.accentBright} strokeWidth={2} />
      <circle cx={-72 * g} cy={28 - 108 * g} r={16 * g} fill={theme.accentSecondary} fillOpacity={0.22} stroke={theme.accentSecondary} strokeWidth={2} />
      <circle cx={74 * g} cy={28 - 114 * g} r={16 * g} fill={theme.accentSecondary} fillOpacity={0.22} stroke={theme.accentSecondary} strokeWidth={2} />
      {/* 地下深根 */}
      <path d={`M 0 28 Q -24 ${28 + 38 * g} -64 ${28 + 72 * g}`} fill="none" stroke={theme.accentSecondary} strokeWidth={2.5} opacity={0.75} />
      <path d={`M 0 28 Q 28 ${28 + 42 * g} 68 ${28 + 74 * g}`} fill="none" stroke={theme.accentSecondary} strokeWidth={2.5} opacity={0.75} />
      <path d={`M 0 28 L 0 ${28 + 82 * g}`} fill="none" stroke={theme.accentSecondary} strokeWidth={2.5} opacity={0.75} />
    </g>
  );
};

/** 30. 温暖古典灯笼/启明之火 */
export const LanternGlow: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => {
  const sway = Math.sin(phase * 0.04) * 4;
  return (
    <g transform={`translate(${x} ${y}) scale(${scale}) rotate(${sway} 0 -90)`} opacity={opacity}>
      <line x1={0} y1={-105} x2={0} y2={-62} stroke={theme.accent} strokeWidth={2.5} />
      <circle cy={0} r={88} fill={theme.accent} fillOpacity={0.14 + Math.sin(phase * 0.08) * 0.04} />
      <ellipse cx={0} cy={0} rx={52} ry={62} fill={theme.surfaceActive} stroke={theme.accent} strokeWidth={3} />
      <ellipse cx={0} cy={0} rx={26} ry={62} fill="none" stroke={theme.accent} strokeWidth={1.6} opacity={0.65} />
      <rect x={-26} y={-68} width={52} height={12} rx={4} fill={theme.accent} />
      <rect x={-22} y={56} width={44} height={12} rx={4} fill={theme.accent} />
      <line x1={0} y1={68} x2={0} y2={104} stroke={theme.accentSecondary} strokeWidth={3} strokeLinecap="round" />
      <circle cy={0} r={14} fill={theme.accentBright} fillOpacity={0.75} />
    </g>
  );
};

/** 31. 拱桥连接两岸 */
export const BridgeArc: React.FC<BaseProp & {progress?: number}> = ({x, y, scale = 1, opacity = 1, theme, progress = 1}) => {
  const p = Math.max(0.05, Math.min(1, progress));
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
      <path d="M -180 56 Q 0 -64 180 56" fill="none" stroke={theme.accent} strokeWidth={5} strokeLinecap="round" pathLength={1} strokeDasharray="1" strokeDashoffset={1 - p} />
      <path d="M -160 56 Q 0 -30 160 56" fill="none" stroke={theme.accentSecondary} strokeWidth={2.5} opacity={p * 0.8} />
      <line x1={-195} y1={64} x2={195} y2={64} stroke={theme.border} strokeWidth={3} />
      {[-110, -55, 0, 55, 110].map((px) => (
        <line key={px} x1={px} y1={56} x2={px} y2={Math.abs(px) * 0.36 - 10} stroke={theme.accent} strokeWidth={2} opacity={p * 0.7} />
      ))}
    </g>
  );
};

/** 32. 原子/天体运行轨道（数理与宇宙通用） */
export const OrbitAtom: React.FC<BaseProp & {phase?: number}> = ({x, y, scale = 1, opacity = 1, theme, phase = 0}) => (
  <g transform={`translate(${x} ${y}) scale(${scale})`} opacity={opacity}>
    {[0, 60, 120].map((tilt, i) => {
      const a = phase * (0.04 + i * 0.01) + i * 2.1;
      return (
        <g key={i} transform={`rotate(${tilt})`}>
          <ellipse rx={105} ry={38} fill="none" stroke={i === 0 ? theme.accent : theme.accentSecondary} strokeWidth={2.4} opacity={0.8} />
          <circle cx={Math.cos(a) * 105} cy={Math.sin(a) * 38} r={7.5} fill={theme.accentBright} />
        </g>
      );
    })}
    <circle r={18} fill={theme.accent} fillOpacity={0.3} stroke={theme.accentBright} strokeWidth={2.5} />
    <circle r={7} fill={theme.accentBright} />
  </g>
);
