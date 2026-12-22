import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {ArtDirection, Scene} from '../types';
import type {ChoreoStep, RhythmData, SceneChoreography} from './types';
import type {VisualTheme} from './themes';
import {getBeatState} from './rhythm';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

/** 计算二次贝塞尔曲线上 t ∈ [0,1] 的精确坐标，让能量粒子沿曲线真实飞行 */
function quadPoint(
  x0: number,
  y0: number,
  cx: number,
  cy: number,
  x1: number,
  y1: number,
  t: number
): [number, number] {
  const u = 1 - t;
  return [u * u * x0 + 2 * u * t * cx + t * t * x1, u * u * y0 + 2 * u * t * cy + t * t * y1];
}

/** 生成实时流动的正弦波浪路径（每帧都在流动，彻底告别静态画面） */
function makeFlowingWavePath(
  width: number,
  baseY: number,
  amp: number,
  freq: number,
  phase: number,
  closeBottom?: number
): string {
  const pts: string[] = [];
  const step = 48;
  for (let x = 0; x <= width + step; x += step) {
    const y = baseY + Math.sin(x * freq + phase) * amp + Math.cos(x * freq * 0.55 - phase * 0.7) * (amp * 0.42);
    pts.push(`${x === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`);
  }
  if (closeBottom !== undefined) {
    pts.push(`L ${width + step} ${closeBottom} L 0 ${closeBottom} Z`);
  }
  return pts.join(' ');
}

/** AE 风格遮罩拉幕文字（文字从不可见水平线后弹性滑出，而不是生硬 PPT 淡入） */
const MaskRevealText: React.FC<{
  text: string;
  frame: number;
  delay?: number;
  fps: number;
  style: React.CSSProperties;
}> = ({text, frame, delay = 0, fps, style}) => {
  const prog = spring({frame: frame - delay, fps, config: {damping: 17, stiffness: 185}});
  return (
    <div style={{overflow: 'hidden', display: 'inline-block', paddingBottom: 6}}>
      <div
        style={{
          ...style,
          transform: `translateY(${interpolate(prog, [0, 1], [115, 0])}%)`,
          opacity: interpolate(prog, [0, 0.35], [0, 1], clamp),
        }}
      >
        {text}
      </div>
    </div>
  );
};

/** 1. 开篇动画世界：人文类渲染多层视差流动山海/日月画卷；科技/数理类渲染实时流动波浪+3D陀螺星核 */
const HeroAnimationWorld: React.FC<{
  scene: Scene;
  direction: ArtDirection;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
  downbeatPulse: number;
}> = ({scene, direction, steps, theme, frame, fps, beatPulse, downbeatPulse}) => {
  const isHumanities = direction.domain === 'humanities' || theme.id === 'black-gold' || theme.id === 'vox-editorial';
  const lineProg = spring({frame: frame - 6, fps, config: {damping: 18, stiffness: 140}});
  const subProg = spring({frame: frame - 12, fps, config: {damping: 19, stiffness: 150}});

  // 持续流动波浪路径
  const wave1 = makeFlowingWavePath(1920, 740, 42 + beatPulse * 14, 0.0042, frame * 0.055, 1080);
  const wave2 = makeFlowingWavePath(1920, 800, 34 + downbeatPulse * 18, 0.0055, -frame * 0.042 + 1.5, 1080);
  const waveStroke = makeFlowingWavePath(1920, 690, 48 + beatPulse * 16, 0.0048, frame * 0.068);

  return (
    <div style={{position: 'absolute', inset: 0}}>
      {/* 全幅动态 SVG 动画层（每帧都在流动） */}
      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        <defs>
          <linearGradient id={`hero-grad-${theme.id}`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor={theme.accent} stopOpacity="0.28" />
            <stop offset="100%" stopColor={theme.accentSecondary} stopOpacity="0.04" />
          </linearGradient>
          <radialGradient id={`sun-glow-${theme.id}`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={theme.accent} stopOpacity={theme.isLight ? 0.35 : 0.48} />
            <stop offset="60%" stopColor={theme.accentSecondary} stopOpacity="0.12" />
            <stop offset="100%" stopColor={theme.accent} stopOpacity="0" />
          </radialGradient>
        </defs>

        {isHumanities ? (
          /* 视差流动山川、升起日月与笔触河流动画 */
          <g>
            <circle
              cx={1420 - frame * 0.25}
              cy={340 - Math.sin(frame * 0.015) * 28}
              r={210 + downbeatPulse * 24}
              fill={`url(#sun-glow-${theme.id})`}
            />
            <circle
              cx={1420 - frame * 0.25}
              cy={340 - Math.sin(frame * 0.015) * 28}
              r={78 + beatPulse * 5}
              fill="none"
              stroke={theme.accent}
              strokeWidth="2.5"
              opacity="0.85"
            />
            <circle
              cx={1420 - frame * 0.25}
              cy={340 - Math.sin(frame * 0.015) * 28}
              r={124}
              fill="none"
              stroke={theme.accentSecondary}
              strokeWidth="1.5"
              strokeDasharray="12 16"
              transform={`rotate(${frame * 0.45} ${1420 - frame * 0.25} ${340 - Math.sin(frame * 0.015) * 28})`}
              opacity="0.6"
            />
            {/* 三层视差流动山脉/云波 */}
            <path d={wave1} fill={`url(#hero-grad-${theme.id})`} opacity={theme.isLight ? 0.55 : 0.48} />
            <path d={wave2} fill={theme.accentSecondary} fillOpacity={theme.isLight ? 0.14 : 0.16} />
            <path
              d={waveStroke}
              fill="none"
              stroke={theme.accent}
              strokeWidth="3"
              strokeOpacity="0.72"
              strokeDasharray="24 14"
              strokeDashoffset={-frame * 4.2}
            />
            {/* 向上漂浮的金粉/星火粒子 */}
            {Array.from({length: 18}, (_, i) => {
              const px = (i * 113 + frame * (0.6 + (i % 3) * 0.4)) % 1920;
              const py = 960 - ((frame * (1.2 + (i % 4) * 0.45) + i * 95) % 820);
              return (
                <circle
                  key={i}
                  cx={px}
                  cy={py}
                  r={2.5 + (i % 3) + beatPulse * 1.6}
                  fill={i % 2 === 0 ? theme.accent : theme.accentSecondary}
                  opacity={0.35 + Math.sin(frame * 0.12 + i) * 0.3}
                />
              );
            })}
          </g>
        ) : (
          /* 科技/数理：流动动态能量波 + 右侧3D多轨陀螺仪星核 + 飞驰彗星 */
          <g>
            <path d={wave1} fill={`url(#hero-grad-${theme.id})`} opacity="0.42" />
            <path d={waveStroke} fill="none" stroke={theme.accent} strokeWidth="2.8" opacity="0.65" />
            <path
              d={makeFlowingWavePath(1920, 725, 32, 0.0062, -frame * 0.075 + 2.2)}
              fill="none"
              stroke={theme.accentSecondary}
              strokeWidth="2"
              strokeDasharray="10 12"
              strokeDashoffset={frame * 3}
              opacity="0.55"
            />

            {/* 右侧动态旋转多维陀螺仪 */}
            <g transform="translate(1410 460)">
              <circle r={260 + downbeatPulse * 22} fill={`url(#sun-glow-${theme.id})`} />
              {[0, 52, 118].map((tilt, idx) => {
                const spin = frame * (idx % 2 === 0 ? 0.9 : -0.7) + tilt;
                const rx = 215 - idx * 36;
                const ry = 82 + idx * 14;
                const cometAngle = (frame * (0.045 + idx * 0.014) + idx * 2.1);
                const cx = Math.cos(cometAngle) * rx;
                const cy = Math.sin(cometAngle) * ry;
                return (
                  <g key={idx} transform={`rotate(${spin})`}>
                    <ellipse
                      rx={rx}
                      ry={ry}
                      fill="none"
                      stroke={idx === 0 ? theme.accent : theme.accentSecondary}
                      strokeWidth={idx === 0 ? 2.6 : 1.8}
                      strokeDasharray={idx === 1 ? '14 10' : undefined}
                      opacity={0.78}
                    />
                    <circle cx={cx} cy={cy} r={8 + beatPulse * 4} fill={theme.accentBright} />
                    <circle cx={cx} cy={cy} r={18 + beatPulse * 8} fill={theme.accent} opacity="0.24" />
                  </g>
                );
              })}
              {/* 脉冲核心 */}
              <circle r={34 + downbeatPulse * 10} fill={theme.accent} fillOpacity="0.22" stroke={theme.accent} strokeWidth="3" />
              <circle r={14 + beatPulse * 4} fill={theme.accentBright} />
            </g>
          </g>
        )}
      </svg>

      {/* 左侧动态排版与词同步飞入概念锚点（无卡片框） */}
      <div style={{position: 'absolute', left: 112, top: 185, width: 1020, display: 'flex', flexDirection: 'column', gap: 22}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
          <div style={{
            width: 38, height: 4, borderRadius: 2, background: theme.accent,
            transform: `scaleX(${lineProg})`, transformOrigin: 'left center',
          }} />
          <span style={{fontFamily: theme.fontMono, fontSize: 15, fontWeight: 700, letterSpacing: 3, color: theme.accent}}>
            EPISODE START · {scene.art?.motif || 'EXPLAINER'}
          </span>
        </div>

        <MaskRevealText
          text={scene.title}
          frame={frame}
          delay={2}
          fps={fps}
          style={{
            fontFamily: theme.fontDisplay,
            fontSize: scene.title.length > 16 ? 72 : 88,
            fontWeight: 850,
            lineHeight: 1.12,
            color: theme.text,
            letterSpacing: -1,
          }}
        />

        <div style={{
          width: interpolate(lineProg, [0, 1], [0, 260]),
          height: 5,
          borderRadius: 3,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
        }} />

        {scene.subtitle ? (
          <div style={{
            fontFamily: theme.fontBody, fontSize: 32, lineHeight: 1.45, color: theme.muted, maxWidth: 820,
            opacity: subProg, transform: `translateX(${interpolate(subProg, [0, 1], [-28, 0])}px)`,
          }}>
            {scene.subtitle}
          </div>
        ) : null}

        {/* 词同步爆发式飞入的浮动概念词（带脉冲涟漪圆环，绝非静态方框） */}
        <div style={{display: 'flex', flexWrap: 'wrap', gap: 28, marginTop: 22}}>
          {steps.map((step) => {
            const local = frame - step.triggerFrame;
            if (local < 0) return null;
            const pop = spring({frame: local, fps, config: {damping: 13, stiffness: 240}});
            const active = frame >= step.triggerFrame && frame < step.highlightEndFrame;
            const ripple = interpolate(local, [0, 22], [0.4, 2.2], clamp);
            const rippleOp = interpolate(local, [0, 22], [0.85, 0], clamp);

            return (
              <div
                key={step.index}
                style={{
                  display: 'inline-flex', alignItems: 'center', gap: 14, position: 'relative',
                  transform: `translateY(${interpolate(pop, [0, 1], [28, 0])}px) scale(${active ? 1.08 + beatPulse * 0.03 : 0.96})`,
                  opacity: active ? 1 : 0.62,
                }}
              >
                <div style={{position: 'relative', width: 22, height: 22, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                  <span style={{
                    position: 'absolute', inset: 0, borderRadius: '50%',
                    border: `2px solid ${theme.accent}`,
                    transform: `scale(${ripple})`, opacity: rippleOp,
                  }} />
                  <span style={{
                    width: active ? 14 : 9, height: active ? 14 : 9, borderRadius: '50%',
                    background: active ? theme.accent : theme.muted,
                    boxShadow: active ? `0 0 18px ${theme.accent}` : 'none',
                  }} />
                </div>
                <span style={{
                  fontFamily: theme.fontDisplay,
                  fontSize: active ? 34 : 28,
                  fontWeight: active ? 800 : 600,
                  color: active ? theme.text : theme.muted,
                  borderBottom: active ? `3px solid ${theme.accent}` : '2px solid transparent',
                  paddingBottom: 4,
                }}>
                  {step.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

/** 2. 动态运转机器与粒子信号流（完全无 PPT 卡片！能量粒子沿弯曲管道飞驰，依次引爆旋转反应核心） */
const MachineFlowWorld: React.FC<{
  scene: Scene;
  sceneIndex: number;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
  downbeatPulse: number;
}> = ({scene, sceneIndex, steps, theme, frame, fps, beatPulse, downbeatPulse}) => {
  const count = Math.max(2, steps.length);
  const activeIdx = Math.max(
    0,
    steps.reduce((acc, s, idx) => (frame >= s.triggerFrame ? idx : acc), 0)
  );

  // S 型动态波形轨道上的节点坐标（高低错落，告别死板一条直线排卡片）
  const nodes = steps.map((step, idx) => {
    const t = count === 1 ? 0.5 : idx / (count - 1);
    const x = 250 + t * 1420;
    const y = 525 + (idx % 2 === 0 ? -72 : 76) + Math.sin(frame * 0.05 + idx * 1.4) * 8;
    return {step, x, y, idx};
  });

  // 动态跟拍相机：随着当前说话节点平滑追踪，最后一步后拉全景
  const activeNode = nodes[activeIdx] ?? nodes[0];
  const targetPanX = (960 - activeNode.x) * 0.14;
  const targetPanY = (530 - activeNode.y) * 0.10;
  const camZoom = 1.03 + downbeatPulse * 0.015;

  return (
    <div style={{position: 'absolute', inset: 0}}>
      {/* 顶部简洁动态标题（遮罩滑入，无厚重边框） */}
      <div style={{position: 'absolute', top: 94, left: 112, zIndex: 10}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8}}>
          <span style={{fontFamily: theme.fontMono, fontSize: 14, fontWeight: 700, letterSpacing: 2.5, color: theme.accent}}>
            {String(sceneIndex + 1).padStart(2, '0')} / DYNAMIC FLOW
          </span>
          {scene.subtitle ? <span style={{fontSize: 19, color: theme.muted, fontFamily: theme.fontBody}}>— {scene.subtitle}</span> : null}
        </div>
        <MaskRevealText
          text={scene.title}
          frame={frame}
          fps={fps}
          style={{fontFamily: theme.fontDisplay, fontSize: 56, fontWeight: 850, color: theme.text, lineHeight: 1.15}}
        />
      </div>

      {/* 全幅矢量动画运转舞台 */}
      <svg
        width="1920"
        height="1080"
        viewBox="0 0 1920 1080"
        style={{
          position: 'absolute',
          inset: 0,
          transform: `translate(${targetPanX}px, ${targetPanY}px) scale(${camZoom})`,
          transformOrigin: '50% 52%',
        }}
      >
        <defs>
          <filter id={`orb-glow-${theme.id}`} x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur stdDeviation="8" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* 底部循环回环大弧线（象征反馈闭环，能量脉冲持续回流） */}
        {nodes.length >= 3 ? (
          <g opacity={activeIdx >= nodes.length - 1 ? 0.88 : 0.25}>
            <path
              d={`M ${nodes[nodes.length - 1].x} ${nodes[nodes.length - 1].y + 82} Q 960 880 ${nodes[0].x} ${nodes[0].y + 82}`}
              fill="none"
              stroke={theme.accentSecondary}
              strokeWidth="3"
              strokeDasharray="12 12"
              strokeDashoffset={-frame * 5}
            />
            {activeIdx >= nodes.length - 1 ? (() => {
              const t = (frame * 0.022) % 1;
              const [fx, fy] = quadPoint(
                nodes[nodes.length - 1].x,
                nodes[nodes.length - 1].y + 82,
                960,
                880,
                nodes[0].x,
                nodes[0].y + 82,
                t
              );
              return <circle cx={fx} cy={fy} r={9 + beatPulse * 4} fill={theme.accentSecondary} filter={`url(#orb-glow-${theme.id})`} />;
            })() : null}
          </g>
        ) : null}

        {/* 连接管道 + 实时沿贝塞尔曲线飞驰的能量粒子包 */}
        {nodes.slice(0, -1).map((from, i) => {
          const to = nodes[i + 1];
          const cx = (from.x + to.x) / 2;
          const cy = (from.y + to.y) / 2 + (i % 2 === 0 ? -95 : 95);
          const d = `M ${from.x} ${from.y} Q ${cx} ${cy} ${to.x} ${to.y}`;
          const linkProg = interpolate(frame, [to.step.triggerFrame - 14, to.step.triggerFrame + 2], [0, 1], clamp);
          const isFlowing = frame >= to.step.triggerFrame - 12;

          return (
            <g key={`conduit-${i}`}>
              {/* 管道底轨 */}
              <path d={d} fill="none" stroke={theme.border} strokeWidth="6" strokeLinecap="round" />
              {/* 点亮管道 */}
              {linkProg > 0 ? (
                <path
                  d={d}
                  fill="none"
                  stroke={theme.accent}
                  strokeWidth="4.5"
                  strokeLinecap="round"
                  pathLength={1}
                  strokeDasharray="1"
                  strokeDashoffset={1 - linkProg}
                />
              ) : null}
              {/* 持续流动虚线脉冲 */}
              {isFlowing ? (
                <path
                  d={d}
                  fill="none"
                  stroke={theme.accentBright}
                  strokeWidth="2.5"
                  strokeDasharray="10 22"
                  strokeDashoffset={-frame * 4.8}
                  opacity="0.85"
                />
              ) : null}
              {/* 2 颗沿管道真实飞驰的能量包 */}
              {isFlowing &&
                [0, 0.5].map((off) => {
                  const pt = (frame * 0.028 + off + i * 0.17) % 1;
                  if (pt > linkProg) return null;
                  const [px, py] = quadPoint(from.x, from.y, cx, cy, to.x, to.y, pt);
                  return (
                    <g key={off}>
                      <circle cx={px} cy={py} r={14 + beatPulse * 4} fill={theme.accent} opacity="0.28" />
                      <circle cx={px} cy={py} r={7} fill={theme.accentBright} filter={`url(#orb-glow-${theme.id})`} />
                    </g>
                  );
                })}
            </g>
          );
        })}

        {/* 旋转反应炉核心节点 + 爆发冲击波 + 无框动态标注 */}
        {nodes.map(({step, x, y, idx}) => {
          const local = frame - step.triggerFrame;
          const revealed = local >= 0;
          const active = idx === activeIdx && revealed;
          const completed = idx < activeIdx;
          const pop = spring({frame: local, fps, config: {damping: 13, stiffness: 220}});
          const shockR = interpolate(local, [0, 26], [36, 148], clamp);
          const shockOp = interpolate(local, [0, 26], [0.85, 0], clamp);
          const rotSpeed = active ? 1.8 : completed ? 0.65 : 0.15;
          const labelAbove = idx % 2 === 0;
          const labelY = labelAbove ? y - 128 : y + 148;

          return (
            <g key={step.index} opacity={revealed ? 1 : 0.25}>
              {/* 触发瞬间爆发的冲击波涟漪 */}
              {revealed && local < 28 ? (
                <circle cx={x} cy={y} r={shockR} fill="none" stroke={theme.accent} strokeWidth="3.5" opacity={shockOp} />
              ) : null}

              {/* 活跃状态随音乐节拍呼吸的外发光 */}
              {active ? (
                <circle
                  cx={x}
                  cy={y}
                  r={92 + beatPulse * 18}
                  fill={theme.accent}
                  fillOpacity={theme.isLight ? 0.14 : 0.20}
                />
              ) : null}

              {/* 旋转外齿轮环 */}
              <g transform={`translate(${x} ${y}) scale(${revealed ? 0.7 + pop * 0.3 : 0.72}) rotate(${frame * rotSpeed})`}>
                <circle
                  r={active ? 68 : 54}
                  fill="none"
                  stroke={active ? theme.accent : completed ? theme.accentSecondary : theme.border}
                  strokeWidth={active ? 3.5 : 2}
                  strokeDasharray="16 10"
                />
              </g>

              {/* 反向旋转内弧环 */}
              <g transform={`translate(${x} ${y}) scale(${revealed ? 0.7 + pop * 0.3 : 0.72}) rotate(${-frame * rotSpeed * 1.4})`}>
                <circle
                  r={active ? 50 : 40}
                  fill={active ? theme.surfaceActive : theme.surface}
                  stroke={active ? theme.accentBright : theme.border}
                  strokeWidth="2.5"
                  strokeDasharray="48 16"
                />
              </g>

              {/* 节点序号核心 */}
              <circle
                cx={x}
                cy={y}
                r={active ? 26 + beatPulse * 4 : 21}
                fill={active ? theme.accent : completed ? `${theme.accent}44` : theme.surface}
              />
              <text
                x={x}
                y={y + 8}
                textAnchor="middle"
                fill={active ? (theme.isLight ? '#FFFFFF' : '#050811') : theme.text}
                fontFamily={theme.fontMono}
                fontSize={active ? 22 : 18}
                fontWeight="800"
              >
                {completed ? '✓' : String(idx + 1).padStart(2, '0')}
              </text>

              {/* 动态指示引线 + 无框悬浮概念文字 */}
              <line
                x1={x}
                y1={labelAbove ? y - 74 : y + 74}
                x2={x}
                y2={labelAbove ? y - 102 : y + 108}
                stroke={active ? theme.accent : theme.border}
                strokeWidth="2"
              />
              <text
                x={x}
                y={labelY}
                textAnchor="middle"
                fill={active ? theme.text : theme.muted}
                fontFamily={theme.fontDisplay}
                fontSize={active ? 38 : 30}
                fontWeight={active ? 850 : 650}
              >
                {step.label}
              </text>
              {step.detail ? (
                <text
                  x={x}
                  y={labelY + 32}
                  textAnchor="middle"
                  fill={theme.muted}
                  fontFamily={theme.fontBody}
                  fontSize={20}
                >
                  {step.detail.slice(0, 16)}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </div>
  );
};

/** 3. 物理天平 / 能量对决世界（真弹簧物理摆动天平 + 双侧能量场与上升粒子，绝非两张 PPT 方框！） */
const BalanceCompareWorld: React.FC<{
  scene: Scene;
  sceneIndex: number;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
  downbeatPulse: number;
}> = ({scene, sceneIndex, steps, theme, frame, fps, beatPulse, downbeatPulse}) => {
  const activeIdx = Math.max(
    0,
    steps.reduce((acc, s, idx) => (frame >= s.triggerFrame ? idx : acc), 0)
  );

  // 2 项对比：真实弹簧物理倾斜天平！说到 A 时向左压低，说到 B 时带回弹摆向右侧
  if (steps.length === 2) {
    const leftStep = steps[0];
    const rightStep = steps[1];
    const shiftToRight = spring({
      frame: frame - rightStep.triggerFrame,
      fps,
      config: {damping: 11, stiffness: 120, mass: 1.1},
    });
    const tiltDeg = interpolate(shiftToRight, [0, 1], [-10.5, 10.5]);
    const tiltRad = (tiltDeg * Math.PI) / 180;
    const pivotX = 960;
    const pivotY = 580;
    const arm = 450;

    const leftX = pivotX - Math.cos(tiltRad) * arm;
    const leftY = pivotY - Math.sin(tiltRad) * arm;
    const rightX = pivotX + Math.cos(tiltRad) * arm;
    const rightY = pivotY + Math.sin(tiltRad) * arm;

    const leftActive = activeIdx === 0;
    const rightActive = activeIdx === 1;

    return (
      <div style={{position: 'absolute', inset: 0}}>
        <div style={{position: 'absolute', top: 92, left: 112, zIndex: 10}}>
          <div style={{display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8}}>
            <span style={{fontFamily: theme.fontMono, fontSize: 14, fontWeight: 700, letterSpacing: 2.5, color: theme.accent}}>
              {String(sceneIndex + 1).padStart(2, '0')} / DYNAMIC CONTRAST
            </span>
            {scene.subtitle ? <span style={{fontSize: 19, color: theme.muted, fontFamily: theme.fontBody}}>— {scene.subtitle}</span> : null}
          </div>
          <MaskRevealText
            text={scene.title}
            frame={frame}
            fps={fps}
            style={{fontFamily: theme.fontDisplay, fontSize: 54, fontWeight: 850, color: theme.text}}
          />
        </div>

        <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
          {/* 左右动态波形背景场 */}
          <path
            d={makeFlowingWavePath(960, 620, leftActive ? 34 + beatPulse * 12 : 12, 0.009, frame * 0.07)}
            fill="none"
            stroke={theme.accent}
            strokeWidth="2.5"
            opacity={leftActive ? 0.55 : 0.16}
          />
          <g transform="translate(960 0)">
            <path
              d={makeFlowingWavePath(960, 620, rightActive ? 34 + beatPulse * 12 : 12, 0.009, -frame * 0.07)}
              fill="none"
              stroke={theme.accentSecondary}
              strokeWidth="2.5"
              opacity={rightActive ? 0.55 : 0.16}
            />
          </g>

          {/* 中心几何底座支点 */}
          <polygon
            points={`${pivotX - 52},830 ${pivotX + 52},830 ${pivotX},${pivotY + 18}`}
            fill={theme.surface}
            stroke={theme.borderActive}
            strokeWidth="2.5"
          />
          <line x1={pivotX - 180} y1="830" x2={pivotX + 180} y2="830" stroke={theme.accent} strokeWidth="3" opacity="0.55" />

          {/* 物理摆动横梁 */}
          <line
            x1={leftX}
            y1={leftY}
            x2={rightX}
            y2={rightY}
            stroke={theme.text}
            strokeWidth="6"
            strokeLinecap="round"
            opacity="0.85"
          />
          {/* 支点发光转轴 + VS 脉冲环 */}
          <circle cx={pivotX} cy={pivotY} r={34 + downbeatPulse * 7} fill={theme.accent} />
          <circle cx={pivotX} cy={pivotY} r={52 + beatPulse * 10} fill="none" stroke={theme.accent} strokeWidth="2" opacity="0.45" />
          <text
            x={pivotX}
            y={pivotY + 8}
            textAnchor="middle"
            fill={theme.isLight ? '#FFFFFF' : '#050811'}
            fontFamily={theme.fontMono}
            fontSize="22"
            fontWeight="900"
          >
            VS
          </text>

          {/* 左侧能量星球（OPTION A） */}
          <g transform={`translate(${leftX} ${leftY - 96})`}>
            <line x1="0" y1="96" x2="0" y2="52" stroke={theme.accent} strokeWidth="3" />
            <circle r={leftActive ? 112 + beatPulse * 16 : 74} fill={theme.accent} fillOpacity={leftActive ? 0.18 : 0.06} />
            <g transform={`rotate(${frame * (leftActive ? 1.4 : 0.3)})`}>
              <circle r={leftActive ? 88 : 66} fill="none" stroke={theme.accent} strokeWidth={leftActive ? 3 : 1.5} strokeDasharray="18 10" />
            </g>
            <circle
              r={leftActive ? 62 + beatPulse * 4 : 50}
              fill={theme.surfaceActive}
              stroke={theme.accent}
              strokeWidth={leftActive ? 4 : 2}
            />
            <text y="8" textAnchor="middle" fill={theme.accent} fontFamily={theme.fontMono} fontSize="24" fontWeight="800">
              A
            </text>
          </g>

          {/* 右侧能量星球（OPTION B） */}
          <g transform={`translate(${rightX} ${rightY - 96})`} opacity={frame >= rightStep.triggerFrame - 6 ? 1 : 0.25}>
            <line x1="0" y1="96" x2="0" y2="52" stroke={theme.accentSecondary} strokeWidth="3" />
            <circle r={rightActive ? 112 + beatPulse * 16 : 74} fill={theme.accentSecondary} fillOpacity={rightActive ? 0.18 : 0.06} />
            <g transform={`rotate(${-frame * (rightActive ? 1.4 : 0.3)})`}>
              <circle r={rightActive ? 88 : 66} fill="none" stroke={theme.accentSecondary} strokeWidth={rightActive ? 3 : 1.5} strokeDasharray="18 10" />
            </g>
            <circle
              r={rightActive ? 62 + beatPulse * 4 : 50}
              fill={theme.surfaceActive}
              stroke={theme.accentSecondary}
              strokeWidth={rightActive ? 4 : 2}
            />
            <text y="8" textAnchor="middle" fill={theme.accentSecondary} fontFamily={theme.fontMono} fontSize="24" fontWeight="800">
              B
            </text>
          </g>
        </svg>

        {/* 左右无框悬浮大字（跟随天平重心上下浮动） */}
        <div style={{
          position: 'absolute', left: Math.max(80, leftX - 240), top: leftY + 34, width: 480, textAlign: 'center',
          opacity: leftActive ? 1 : 0.52,
          transform: `scale(${leftActive ? 1.05 : 0.94})`,
        }}>
          <div style={{fontFamily: theme.fontDisplay, fontSize: 46, fontWeight: 850, color: theme.text}}>
            {leftStep.label}
          </div>
          {leftStep.detail ? (
            <div style={{marginTop: 10, fontFamily: theme.fontBody, fontSize: 25, color: theme.muted, lineHeight: 1.45}}>
              {leftStep.detail}
            </div>
          ) : null}
        </div>

        <div style={{
          position: 'absolute', left: Math.min(1360, rightX - 240), top: rightY + 34, width: 480, textAlign: 'center',
          opacity: rightActive ? 1 : frame >= rightStep.triggerFrame ? 0.52 : 0.2,
          transform: `scale(${rightActive ? 1.05 : 0.94})`,
        }}>
          <div style={{fontFamily: theme.fontDisplay, fontSize: 46, fontWeight: 850, color: theme.text}}>
            {rightStep.label}
          </div>
          {rightStep.detail ? (
            <div style={{marginTop: 10, fontFamily: theme.fontBody, fontSize: 25, color: theme.muted, lineHeight: 1.45}}>
              {rightStep.detail}
            </div>
          ) : null}
        </div>
      </div>
    );
  }

  // 3–4 项对比：动态光柱光谱竞速舞台
  return (
    <div style={{position: 'absolute', inset: 0}}>
      <div style={{position: 'absolute', top: 92, left: 112}}>
        <span style={{fontFamily: theme.fontMono, fontSize: 14, fontWeight: 700, letterSpacing: 2.5, color: theme.accent}}>
          {String(sceneIndex + 1).padStart(2, '0')} / SPECTRUM COMPARE
        </span>
        <div style={{marginTop: 8}}>
          <MaskRevealText
            text={scene.title}
            frame={frame}
            fps={fps}
            style={{fontFamily: theme.fontDisplay, fontSize: 54, fontWeight: 850, color: theme.text}}
          />
        </div>
      </div>

      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        <line x1="160" y1="780" x2="1760" y2="780" stroke={theme.borderActive} strokeWidth="2.5" opacity="0.5" />
        {steps.map((step, idx) => {
          const revealed = frame >= step.triggerFrame;
          const active = idx === activeIdx && revealed;
          const rise = spring({frame: frame - step.triggerFrame, fps, config: {damping: 14, stiffness: 170}});
          const spacing = 1400 / Math.max(1, steps.length);
          const cx = 260 + spacing * (idx + 0.5);
          const colH = revealed ? rise * (220 + (idx % 3) * 65 + (active ? 70 + beatPulse * 24 : 0)) : 24;
          const colColor = idx % 2 === 0 ? theme.accent : theme.accentSecondary;

          return (
            <g key={step.index} opacity={revealed ? (active ? 1 : 0.65) : 0.2}>
              <rect
                x={cx - 42}
                y={780 - colH}
                width="84"
                height={colH}
                rx="42"
                fill={colColor}
                fillOpacity={active ? 0.34 : 0.16}
                stroke={colColor}
                strokeWidth={active ? 3.5 : 2}
              />
              <circle cx={cx} cy={780 - colH} r={active ? 16 + beatPulse * 5 : 10} fill={colColor} />
              <text x={cx} y={780 - colH - 34} textAnchor="middle" fill={theme.text} fontFamily={theme.fontDisplay} fontSize={active ? 34 : 26} fontWeight="800">
                {step.label}
              </text>
              {step.detail ? (
                <text x={cx} y={824} textAnchor="middle" fill={theme.muted} fontFamily={theme.fontBody} fontSize="20">
                  {step.detail.slice(0, 14)}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </div>
  );
};

/** 4. 星轨汇聚总结世界：要点化作流星从中心核飞出，点亮旋转星轨连线与爆发光环 */
const ConstellationFinaleWorld: React.FC<{
  scene: Scene;
  sceneIndex: number;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
  downbeatPulse: number;
}> = ({scene, sceneIndex, steps, theme, frame, fps, beatPulse, downbeatPulse}) => {
  const cx = 960;
  const cy = 545;
  const count = Math.max(1, steps.length);

  // 将总结要点均匀排布在动态椭圆星轨上
  const stars = steps.map((step, idx) => {
    const baseAngle = -Math.PI * 0.78 + (idx / Math.max(1, count - 1)) * Math.PI * 1.56;
    const angle = count === 1 ? -Math.PI / 2 : baseAngle + Math.sin(frame * 0.025 + idx) * 0.04;
    const rx = count <= 3 ? 470 : 540;
    const ry = count <= 3 ? 215 : 235;
    return {
      step,
      idx,
      x: cx + Math.cos(angle) * rx,
      y: cy + Math.sin(angle) * ry,
    };
  });

  return (
    <div style={{position: 'absolute', inset: 0}}>
      <div style={{position: 'absolute', top: 82, left: 0, right: 0, textAlign: 'center', zIndex: 10}}>
        <span style={{fontFamily: theme.fontMono, fontSize: 14, fontWeight: 700, letterSpacing: 3, color: theme.accent}}>
          {String(sceneIndex + 1).padStart(2, '0')} / KEY TAKEAWAY
        </span>
        <div style={{marginTop: 6}}>
          <MaskRevealText
            text={scene.title}
            frame={frame}
            fps={fps}
            style={{fontFamily: theme.fontDisplay, fontSize: 56, fontWeight: 850, color: theme.text}}
          />
        </div>
      </div>

      <svg width="1920" height="1080" viewBox="0 0 1920 1080" style={{position: 'absolute', inset: 0}}>
        {/* 旋转星盘轨道 */}
        <g transform={`translate(${cx} ${cy}) rotate(${frame * 0.35})`}>
          <ellipse rx="540" ry="235" fill="none" stroke={theme.border} strokeWidth="1.8" strokeDasharray="10 14" />
        </g>
        <g transform={`translate(${cx} ${cy}) rotate(${-frame * 0.55})`}>
          <circle r={150 + downbeatPulse * 14} fill="none" stroke={theme.accent} strokeWidth="2" strokeDasharray="36 18" opacity="0.55" />
        </g>

        {/* 中心发光反应核 */}
        <circle cx={cx} cy={cy} r={88 + downbeatPulse * 18} fill={theme.accent} fillOpacity={theme.isLight ? 0.14 : 0.22} />
        <circle cx={cx} cy={cy} r={46 + beatPulse * 6} fill={theme.surfaceActive} stroke={theme.accent} strokeWidth="3.5" />
        <text x={cx} y={cy + 8} textAnchor="middle" fill={theme.accent} fontFamily={theme.fontMono} fontSize="22" fontWeight="800">
          CORE
        </text>

        {/* 星辰之间的星座连线 */}
        {stars.slice(0, -1).map((from, i) => {
          const to = stars[i + 1];
          const p = interpolate(frame, [to.step.triggerFrame, to.step.triggerFrame + 16], [0, 1], clamp);
          if (p <= 0) return null;
          return (
            <line
              key={`bridge-${i}`}
              x1={from.x}
              y1={from.y}
              x2={interpolate(p, [0, 1], [from.x, to.x])}
              y2={interpolate(p, [0, 1], [from.y, to.y])}
              stroke={theme.accentSecondary}
              strokeWidth="2.5"
              strokeDasharray="6 6"
              opacity="0.72"
            />
          );
        })}

        {/* 从中心发射到星轨锚点的动态流星要点 */}
        {stars.map(({step, idx, x, y}) => {
          const local = frame - step.triggerFrame;
          if (local < 0) return null;
          const launch = spring({frame: local, fps, config: {damping: 15, stiffness: 185}});
          const curX = interpolate(launch, [0, 1], [cx, x]);
          const curY = interpolate(launch, [0, 1], [cy, y]);
          const active = frame >= step.triggerFrame && frame < step.highlightEndFrame;
          const burstR = interpolate(local, [4, 28], [16, 118], clamp);
          const burstOp = interpolate(local, [4, 28], [0.8, 0], clamp);

          return (
            <g key={step.index}>
              {/* 中心放射光束 */}
              <line x1={cx} y1={cy} x2={curX} y2={curY} stroke={theme.accent} strokeWidth={active ? 3 : 1.5} opacity={active ? 0.85 : 0.32} />
              {/* 到位爆发光环 */}
              {local >= 4 && local < 30 ? (
                <circle cx={x} cy={y} r={burstR} fill="none" stroke={theme.accentBright} strokeWidth="3" opacity={burstOp} />
              ) : null}
              <circle cx={curX} cy={curY} r={active ? 30 + beatPulse * 6 : 22} fill={theme.accent} fillOpacity="0.22" stroke={theme.accent} strokeWidth="3" />
              <text
                x={curX}
                y={curY + 7}
                textAnchor="middle"
                fill={theme.text}
                fontFamily={theme.fontMono}
                fontSize="18"
                fontWeight="800"
              >
                {String(idx + 1).padStart(2, '0')}
              </text>
              <text
                x={curX}
                y={curY + (curY < cy ? -46 : 62)}
                textAnchor="middle"
                fill={active ? theme.text : theme.muted}
                fontFamily={theme.fontDisplay}
                fontSize={active ? 40 : 32}
                fontWeight={active ? 850 : 700}
              >
                {step.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};

/** After Effects 级斜切色块快门转场（踩在每幕开场 0-12 帧极速扫屏，制造极强动画节奏感） */
const ShutterWipeOverlay: React.FC<{
  frame: number;
  theme: VisualTheme;
  sceneIndex: number;
}> = ({frame, theme, sceneIndex}) => {
  if (sceneIndex === 0 || frame > 14) return null;
  const x1 = interpolate(frame, [0, 12], [-30, 125], clamp);
  const x2 = interpolate(frame, [2, 14], [-35, 130], clamp);
  return (
    <div style={{position: 'absolute', inset: 0, pointerEvents: 'none', overflow: 'hidden', zIndex: 40}}>
      <div style={{
        position: 'absolute', top: '-10%', bottom: '-10%', width: '28%',
        left: `${x1}%`,
        transform: 'skewX(-18deg)',
        background: theme.accent,
        opacity: 0.92,
      }} />
      <div style={{
        position: 'absolute', top: '-10%', bottom: '-10%', width: '12%',
        left: `${x2}%`,
        transform: 'skewX(-18deg)',
        background: theme.accentSecondary,
        opacity: 0.85,
      }} />
    </div>
  );
};

export const AnimatedSceneStage: React.FC<{
  scene: Scene;
  direction: ArtDirection;
  choreo: SceneChoreography;
  theme: VisualTheme;
  rhythm?: RhythmData;
}> = ({scene, direction, choreo, theme, rhythm}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const globalFrame = scene.startFrame + frame;
  const {beatPulse, downbeatPulse} = getBeatState(globalFrame, rhythm);

  const enterSpring = spring({frame, fps, config: {damping: 19, stiffness: 220}});
  const exitAlpha = interpolate(frame, [scene.durationInFrames - 6, scene.durationInFrames], [1, 0], clamp);
  const zoomBeat = 1 + downbeatPulse * 0.013;

  // 随口播动态刷新的无框节奏焦点提示
  const activeCallout = choreo.callouts.find((c) => frame >= c.startFrame && frame <= c.endFrame + 8);

  return (
    <div style={{
      position: 'absolute', inset: 0,
      opacity: Math.min(1, enterSpring * 1.4, exitAlpha),
      transform: `scale(${interpolate(enterSpring, [0, 1], [0.96, 1]) * zoomBeat})`,
    }}>
      {scene.type === 'hero' ? (
        <HeroAnimationWorld
          scene={scene}
          direction={direction}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
          downbeatPulse={downbeatPulse}
        />
      ) : scene.type === 'flow' ? (
        <MachineFlowWorld
          scene={scene}
          sceneIndex={choreo.sceneIndex}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
          downbeatPulse={downbeatPulse}
        />
      ) : scene.type === 'compare' ? (
        <BalanceCompareWorld
          scene={scene}
          sceneIndex={choreo.sceneIndex}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
          downbeatPulse={downbeatPulse}
        />
      ) : (
        <ConstellationFinaleWorld
          scene={scene}
          sceneIndex={choreo.sceneIndex}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
          downbeatPulse={downbeatPulse}
        />
      )}

      {activeCallout && scene.type !== 'hero' ? (
        <div style={{
          position: 'absolute', top: 92, right: 108,
          display: 'inline-flex', alignItems: 'center', gap: 10,
          borderLeft: `4px solid ${theme.accent}`,
          paddingLeft: 14,
        }}>
          <span style={{fontFamily: theme.fontDisplay, fontSize: 22, fontWeight: 700, color: theme.text}}>
            {activeCallout.text}
          </span>
        </div>
      ) : null}

      <ShutterWipeOverlay frame={frame} theme={theme} sceneIndex={choreo.sceneIndex} />
    </div>
  );
};
