import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {Scene} from '../types';
import type {ChoreoStep, RhythmData, SceneChoreography} from './types';
import type {VisualTheme} from './themes';
import {getBeatState} from './rhythm';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

const TYPE_BADGES: Record<string, string> = {
  hero: '核心议题 · INTRO',
  flow: '机制推演 · PROCESS',
  compare: '深度对照 · COMPARE',
  text: '核心总结 · TAKEAWAY',
};

/** 精致几何视觉中心图腾（根据场景主题符号变化，随音乐节拍律动） */
const HeroEmblem: React.FC<{
  symbol: string;
  theme: VisualTheme;
  beatPulse: number;
  downbeatPulse: number;
  frame: number;
}> = ({symbol, theme, beatPulse, downbeatPulse, frame}) => {
  const rot = frame * 0.35;
  const revRot = -frame * 0.25;
  const ringScale = 1 + downbeatPulse * 0.045;
  const nodePulse = 1 + beatPulse * 0.14;

  return (
    <svg width="460" height="460" viewBox="0 0 460 460" style={{overflow: 'visible'}}>
      <defs>
        <radialGradient id={`emb-glow-${theme.id}`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={theme.accent} stopOpacity={theme.isLight ? 0.22 : 0.34} />
          <stop offset="100%" stopColor={theme.accent} stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`emb-stroke-${theme.id}`} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor={theme.accent} />
          <stop offset="100%" stopColor={theme.accentSecondary} />
        </linearGradient>
      </defs>

      <circle cx="230" cy="230" r={195 * ringScale} fill={`url(#emb-glow-${theme.id})`} />
      <g transform={`translate(230 230) rotate(${rot})`}>
        <circle r="176" fill="none" stroke={theme.border} strokeWidth="1.5" strokeDasharray="10 10" />
        <circle r="142" fill="none" stroke={`url(#emb-stroke-${theme.id})`} strokeWidth="2" strokeDasharray="64 24" opacity="0.72" />
      </g>
      <g transform={`translate(230 230) rotate(${revRot})`}>
        <circle r="106" fill="none" stroke={theme.accentSecondary} strokeWidth="1.5" opacity="0.55" strokeDasharray="4 8" />
        {[0, 90, 180, 270].map((deg) => (
          <circle
            key={deg}
            cx={Math.cos((deg * Math.PI) / 180) * 142}
            cy={Math.sin((deg * Math.PI) / 180) * 142}
            r={5 * nodePulse}
            fill={theme.accent}
          />
        ))}
      </g>

      {/* 主题差异化中心几何图形 */}
      {symbol === 'chip' || symbol === 'database' ? (
        <g transform={`translate(230 230) scale(${1 + beatPulse * 0.03})`}>
          <rect x="-58" y="-58" width="116" height="116" rx="18" fill={theme.surfaceActive} stroke={theme.accent} strokeWidth="3" />
          <rect x="-32" y="-32" width="64" height="64" rx="10" fill={theme.accent} fillOpacity="0.18" stroke={theme.accentSecondary} strokeWidth="2" />
          {[-34, 0, 34].map((p) => (
            <React.Fragment key={p}>
              <line x1={p} y1="-78" x2={p} y2="-58" stroke={theme.accent} strokeWidth="3" strokeLinecap="round" />
              <line x1={p} y1="58" x2={p} y2="78" stroke={theme.accent} strokeWidth="3" strokeLinecap="round" />
              <line x1="-78" y1={p} x2="-58" y2={p} stroke={theme.accent} strokeWidth="3" strokeLinecap="round" />
              <line x1="58" y1={p} x2="78" y2={p} stroke={theme.accent} strokeWidth="3" strokeLinecap="round" />
            </React.Fragment>
          ))}
        </g>
      ) : symbol === 'atom' || symbol === 'globe' ? (
        <g transform={`translate(230 230) scale(${1 + beatPulse * 0.04})`}>
          {[0, 60, 120].map((angle) => (
            <ellipse
              key={angle}
              rx="86"
              ry="32"
              fill="none"
              stroke={angle === 0 ? theme.accent : theme.accentSecondary}
              strokeWidth="2.8"
              transform={`rotate(${angle + frame * 0.4})`}
            />
          ))}
          <circle r={16 * nodePulse} fill={theme.accent} />
        </g>
      ) : (
        /* network / brain / shield / generic: 动态脉冲神经网络拓扑 */
        <g transform={`translate(230 230) scale(${1 + beatPulse * 0.03})`}>
          {[
            [-68, -44],
            [68, -44],
            [0, -76],
            [-74, 42],
            [74, 42],
            [0, 74],
          ].map(([x, y], i) => (
            <React.Fragment key={i}>
              <line x1="0" y1="0" x2={x} y2={y} stroke={theme.accent} strokeWidth="2.2" strokeOpacity="0.55" />
              <circle cx={x} cy={y} r={11 + (i % 2 === 0 ? beatPulse * 3 : 0)} fill={theme.surfaceActive} stroke={theme.accent} strokeWidth="2.5" />
            </React.Fragment>
          ))}
          <circle r={26 + downbeatPulse * 5} fill={theme.accent} fillOpacity="0.22" stroke={theme.accent} strokeWidth="3" />
          <circle r="10" fill={theme.accentBright} />
        </g>
      )}
    </svg>
  );
};

/** 1. 开篇冲击布局：动态大标题 + 词同步关键词弹出 + 节拍脉冲几何图腾 */
const HeroStage: React.FC<{
  scene: Scene;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
  downbeatPulse: number;
}> = ({scene, steps, theme, frame, fps, beatPulse, downbeatPulse}) => {
  const titleSpring = spring({frame, fps, config: {damping: 18, stiffness: 190}});
  const subSpring = spring({frame: frame - 8, fps, config: {damping: 20, stiffness: 160}});
  const lineWidth = interpolate(frame, [4, 24], [0, 140], clamp);

  return (
    <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: '100%', padding: '110px 110px 170px', gap: 56}}>
      <div style={{flex: 1.25, display: 'flex', flexDirection: 'column', gap: 22}}>
        <div style={{display: 'inline-flex', alignItems: 'center', gap: 12, opacity: titleSpring}}>
          <span style={{
            padding: '6px 14px', borderRadius: 999, fontFamily: theme.fontMono, fontSize: 14, fontWeight: 700,
            letterSpacing: 2, background: `${theme.accent}22`, color: theme.accent, border: `1px solid ${theme.borderActive}`,
          }}>
            {TYPE_BADGES.hero}
          </span>
          <span style={{fontFamily: theme.fontBody, fontSize: 16, color: theme.muted}}>{scene.art?.motif || ''}</span>
        </div>

        <h1 style={{
          margin: 0, fontFamily: theme.fontDisplay, fontWeight: 800,
          fontSize: scene.title.length > 18 ? 64 : 78, lineHeight: 1.16,
          color: theme.text, letterSpacing: -0.5,
          transform: `translateY(${interpolate(titleSpring, [0, 1], [34, 0])}px)`,
          opacity: titleSpring,
        }}>
          {scene.title}
        </h1>

        <div style={{width: lineWidth, height: 5, borderRadius: 3, background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`}} />

        {scene.subtitle ? (
          <div style={{
            fontFamily: theme.fontBody, fontSize: 30, lineHeight: 1.45, color: theme.muted, maxWidth: 880,
            transform: `translateY(${interpolate(subSpring, [0, 1], [22, 0])}px)`,
            opacity: subSpring,
          }}>
            {scene.subtitle}
          </div>
        ) : null}

        {/* 词级时间戳同步弹出的核心概念标签 */}
        <div style={{display: 'flex', flexWrap: 'wrap', gap: 14, marginTop: 12}}>
          {steps.map((step) => {
            const visible = frame >= step.triggerFrame;
            const active = frame >= step.triggerFrame && frame < step.highlightEndFrame;
            const pop = spring({frame: frame - step.triggerFrame, fps, config: {damping: 15, stiffness: 230}});
            if (!visible) return null;
            return (
              <div
                key={step.index}
                style={{
                  display: 'inline-flex', alignItems: 'center', gap: 10,
                  padding: '13px 22px', borderRadius: 14,
                  background: active ? theme.surfaceActive : theme.surface,
                  border: `2px solid ${active ? theme.borderActive : theme.border}`,
                  boxShadow: active ? `0 12px 34px ${theme.accentGlow}` : 'none',
                  transform: `scale(${pop * (active ? 1.05 + beatPulse * 0.025 : 0.98)})`,
                  opacity: active ? 1 : 0.72,
                }}
              >
                <span style={{
                  width: 10, height: 10, borderRadius: '50%',
                  background: active ? theme.accent : theme.muted,
                  boxShadow: active ? `0 0 12px ${theme.accent}` : 'none',
                }} />
                <span style={{
                  fontFamily: theme.fontBody, fontSize: 24, fontWeight: active ? 750 : 600,
                  color: active ? theme.text : theme.muted,
                }}>
                  {step.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div style={{flex: 0.75, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        <HeroEmblem
          symbol={scene.visual?.symbol || 'network'}
          theme={theme}
          beatPulse={beatPulse}
          downbeatPulse={downbeatPulse}
          frame={frame}
        />
      </div>
    </div>
  );
};

/** 2. 动态流程推进布局：节点按真实词时间戳逐一亮起 + 激光连线推进 + 自动焦点平推运镜 */
const FlowStage: React.FC<{
  scene: Scene;
  sceneIndex: number;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
}> = ({scene, sceneIndex, steps, theme, frame, fps, beatPulse}) => {
  const headerSpring = spring({frame, fps, config: {damping: 20, stiffness: 200}});
  const activeIdx = Math.max(
    0,
    steps.reduce((acc, s, idx) => (frame >= s.triggerFrame ? idx : acc), 0)
  );
  // 随当前讲解步骤轻微横向跟拍（让画面持续有电影运镜感，绝不死板）
  const panOffset = steps.length > 1 ? ((activeIdx / (steps.length - 1)) - 0.5) * -56 : 0;

  return (
    <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'center', height: '100%', padding: '92px 96px 175px', gap: 36}}>
      <div style={{opacity: headerSpring, transform: `translateY(${interpolate(headerSpring, [0, 1], [20, 0])}px)`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 14, marginBottom: 12}}>
          <span style={{
            padding: '5px 12px', borderRadius: 999, fontFamily: theme.fontMono, fontSize: 13, fontWeight: 700,
            letterSpacing: 2, background: `${theme.accent}22`, color: theme.accent, border: `1px solid ${theme.borderActive}`,
          }}>
            {String(sceneIndex + 1).padStart(2, '0')} · {TYPE_BADGES.flow}
          </span>
          {scene.subtitle ? <span style={{fontSize: 20, color: theme.muted, fontFamily: theme.fontBody}}>{scene.subtitle}</span> : null}
        </div>
        <h2 style={{margin: 0, fontFamily: theme.fontDisplay, fontSize: 54, fontWeight: 800, color: theme.text, lineHeight: 1.2}}>
          {scene.title}
        </h2>
      </div>

      {/* 流程节点动态舞台 */}
      <div style={{
        display: 'flex', alignItems: 'stretch', justifyContent: 'center', gap: 0,
        transform: `translateX(${panOffset}px)`,
        transition: 'transform 0.3s ease',
      }}>
        {steps.map((step, idx) => {
          const revealed = frame >= step.triggerFrame;
          const active = idx === activeIdx && revealed;
          const completed = idx < activeIdx;
          const enter = spring({frame: frame - step.triggerFrame, fps, config: {damping: 16, stiffness: 210}});
          const lineProg = idx > 0 ? interpolate(frame, [step.triggerFrame - 10, step.triggerFrame + 6], [0, 1], clamp) : 0;

          return (
            <React.Fragment key={step.index}>
              {idx > 0 ? (
                <div style={{width: 68, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0}}>
                  <svg width="68" height="36" viewBox="0 0 68 36">
                    <line x1="2" y1="18" x2="58" y2="18" stroke={theme.border} strokeWidth="3" strokeDasharray="5 5" />
                    <line
                      x1="2" y1="18" x2={2 + 54 * lineProg} y2="18"
                      stroke={theme.accent} strokeWidth="4" strokeLinecap="round"
                    />
                    {lineProg > 0.7 ? (
                      <polygon points="52,10 66,18 52,26" fill={theme.accent} opacity={lineProg} />
                    ) : null}
                  </svg>
                </div>
              ) : null}

              <div style={{
                flex: 1, minWidth: 220, maxWidth: 370, minHeight: 290,
                padding: '28px 26px', borderRadius: 22,
                background: active ? theme.surfaceActive : theme.surface,
                border: `2.5px solid ${active ? theme.borderActive : completed ? `${theme.accent}66` : theme.border}`,
                boxShadow: active
                  ? `0 24px 60px ${theme.accentGlow}, 0 0 0 1px ${theme.accent}44`
                  : theme.isLight ? '0 10px 28px rgba(15,23,42,0.06)' : '0 14px 36px rgba(0,0,0,0.28)',
                display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
                opacity: revealed ? (active ? 1 : 0.78) : 0.22,
                transform: `translateY(${revealed ? (active ? -10 : 0) : 26}px) scale(${revealed ? (active ? 1.04 + beatPulse * 0.018 : 0.98) : 0.94})`,
              }}>
                <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between'}}>
                  <span style={{
                    width: 48, height: 48, borderRadius: 14, display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontFamily: theme.fontMono, fontSize: 20, fontWeight: 800,
                    background: active ? theme.accent : completed ? `${theme.accent}33` : `${theme.muted}22`,
                    color: active ? (theme.isLight ? '#FFFFFF' : '#060A14') : completed ? theme.accent : theme.muted,
                  }}>
                    {completed ? '✓' : String(idx + 1).padStart(2, '0')}
                  </span>
                  <span style={{
                    fontFamily: theme.fontMono, fontSize: 13, letterSpacing: 1.5,
                    color: active ? theme.accent : theme.muted,
                  }}>
                    {active ? '● ACTIVE' : completed ? 'DONE' : 'NEXT'}
                  </span>
                </div>

                <div style={{marginTop: 22}}>
                  <div style={{
                    fontFamily: theme.fontDisplay, fontSize: steps.length >= 5 ? 30 : 35, fontWeight: 780,
                    color: theme.text, lineHeight: 1.25,
                    transform: `scale(${0.92 + enter * 0.08})`, transformOrigin: 'left center',
                  }}>
                    {step.label}
                  </div>
                  {step.detail ? (
                    <div style={{marginTop: 12, fontFamily: theme.fontBody, fontSize: 20, color: theme.muted, lineHeight: 1.45}}>
                      {step.detail}
                    </div>
                  ) : null}
                </div>

                {/* 底部进度条，在当前步骤讲解期间平滑充满 */}
                <div style={{marginTop: 22, height: 5, borderRadius: 3, background: `${theme.muted}26`, overflow: 'hidden'}}>
                  <div style={{
                    height: '100%',
                    width: `${completed ? 100 : active ? interpolate(frame, [step.triggerFrame, Math.max(step.triggerFrame + 10, step.highlightEndFrame)], [8, 100], clamp) : 0}%`,
                    background: `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`,
                  }} />
                </div>
              </div>
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};

/** 3. 深度对照布局：分屏/多卡对比，说到哪一侧哪一侧弹起聚光，中间 VS 踩拍闪烁 */
const CompareStage: React.FC<{
  scene: Scene;
  sceneIndex: number;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
  downbeatPulse: number;
}> = ({scene, sceneIndex, steps, theme, frame, fps, beatPulse, downbeatPulse}) => {
  const headerSpring = spring({frame, fps, config: {damping: 20, stiffness: 200}});
  const activeIdx = Math.max(
    0,
    steps.reduce((acc, s, idx) => (frame >= s.triggerFrame ? idx : acc), 0)
  );
  const isPair = steps.length === 2;

  return (
    <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'center', height: '100%', padding: '92px 104px 175px', gap: 34}}>
      <div style={{opacity: headerSpring, transform: `translateY(${interpolate(headerSpring, [0, 1], [20, 0])}px)`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 14, marginBottom: 12}}>
          <span style={{
            padding: '5px 12px', borderRadius: 999, fontFamily: theme.fontMono, fontSize: 13, fontWeight: 700,
            letterSpacing: 2, background: `${theme.accent}22`, color: theme.accent, border: `1px solid ${theme.borderActive}`,
          }}>
            {String(sceneIndex + 1).padStart(2, '0')} · {TYPE_BADGES.compare}
          </span>
          {scene.subtitle ? <span style={{fontSize: 20, color: theme.muted, fontFamily: theme.fontBody}}>{scene.subtitle}</span> : null}
        </div>
        <h2 style={{margin: 0, fontFamily: theme.fontDisplay, fontSize: 54, fontWeight: 800, color: theme.text}}>
          {scene.title}
        </h2>
      </div>

      <div style={{
        display: 'grid',
        gridTemplateColumns: isPair ? '1fr 90px 1fr' : `repeat(${Math.min(4, steps.length)}, 1fr)`,
        alignItems: 'stretch',
        gap: isPair ? 0 : 24,
      }}>
        {steps.map((step, idx) => {
          const revealed = frame >= step.triggerFrame;
          const active = idx === activeIdx && revealed;
          const enter = spring({frame: frame - step.triggerFrame, fps, config: {damping: 16, stiffness: 200}});
          const isSecond = idx % 2 === 1;
          const cardAccent = isSecond ? theme.accentSecondary : theme.accent;

          const cardEl = (
            <div
              key={step.index}
              style={{
                padding: '38px 34px', borderRadius: 24, minHeight: 330,
                background: active ? theme.surfaceActive : theme.surface,
                border: `2.5px solid ${active ? cardAccent : theme.border}`,
                boxShadow: active
                  ? `0 26px 68px ${theme.accentGlow}`
                  : theme.isLight ? '0 10px 26px rgba(15,23,42,0.06)' : '0 14px 34px rgba(0,0,0,0.3)',
                display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
                opacity: revealed ? (active ? 1 : 0.62) : 0.18,
                transform: `translateY(${revealed ? (active ? -8 : 6) : 34}px) scale(${revealed ? (active ? 1.03 + beatPulse * 0.015 : 0.97) : 0.93})`,
              }}
            >
              <div>
                <div style={{display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 24}}>
                  <span style={{
                    padding: '6px 14px', borderRadius: 10, fontFamily: theme.fontMono, fontSize: 15, fontWeight: 700,
                    background: `${cardAccent}24`, color: cardAccent,
                  }}>
                    OPTION {String.fromCharCode(65 + idx)}
                  </span>
                  <div style={{width: 56, height: 6, borderRadius: 3, background: cardAccent, opacity: active ? 1 : 0.35}} />
                </div>

                <div style={{
                  fontFamily: theme.fontDisplay, fontSize: isPair ? 44 : 34, fontWeight: 800,
                  color: theme.text, lineHeight: 1.22, marginBottom: 18,
                  transform: `scale(${0.94 + enter * 0.06})`, transformOrigin: 'left center',
                }}>
                  {step.label}
                </div>

                {step.detail ? (
                  <div style={{fontFamily: theme.fontBody, fontSize: isPair ? 27 : 22, color: theme.muted, lineHeight: 1.55}}>
                    {step.detail}
                  </div>
                ) : null}
              </div>

              <div style={{display: 'flex', alignItems: 'center', gap: 10, marginTop: 28}}>
                <div style={{flex: 1, height: 6, borderRadius: 3, background: `${theme.muted}24`, overflow: 'hidden'}}>
                  <div style={{
                    height: '100%',
                    width: `${revealed ? interpolate(frame, [step.triggerFrame, step.triggerFrame + 24], [10, isSecond ? 92 : 68], clamp) : 0}%`,
                    background: cardAccent,
                  }} />
                </div>
                <span style={{fontFamily: theme.fontMono, fontSize: 13, color: cardAccent}}>
                  {active ? 'FOCUS' : ''}
                </span>
              </div>
            </div>
          );

          if (isPair && idx === 0) {
            return (
              <React.Fragment key="pair-wrap">
                {cardEl}
                <div style={{display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
                  <div style={{
                    width: 64, height: 64, borderRadius: '50%',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    background: theme.accent, color: theme.isLight ? '#FFFFFF' : '#060A14',
                    fontFamily: theme.fontMono, fontWeight: 900, fontSize: 22,
                    boxShadow: `0 0 34px ${theme.accentGlow}`,
                    transform: `scale(${1 + downbeatPulse * 0.14})`,
                  }}>
                    VS
                  </div>
                </div>
              </React.Fragment>
            );
          }
          return cardEl;
        })}
      </div>
    </div>
  );
};

/** 4. 金句总结 / Bento 矩阵布局：每个核心要点按念到的词逐一弹入点亮 */
const TakeawayStage: React.FC<{
  scene: Scene;
  sceneIndex: number;
  steps: ChoreoStep[];
  theme: VisualTheme;
  frame: number;
  fps: number;
  beatPulse: number;
}> = ({scene, sceneIndex, steps, theme, frame, fps, beatPulse}) => {
  const headerSpring = spring({frame, fps, config: {damping: 18, stiffness: 190}});
  const cols = steps.length <= 3 ? steps.length : steps.length === 4 ? 2 : 3;

  return (
    <div style={{display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', height: '100%', padding: '92px 120px 175px', gap: 36}}>
      <div style={{textAlign: 'center', maxWidth: 1200, opacity: headerSpring, transform: `translateY(${interpolate(headerSpring, [0, 1], [24, 0])}px)`}}>
        <span style={{
          display: 'inline-block', padding: '5px 14px', borderRadius: 999, marginBottom: 14,
          fontFamily: theme.fontMono, fontSize: 13, fontWeight: 700, letterSpacing: 2,
          background: `${theme.accent}22`, color: theme.accent, border: `1px solid ${theme.borderActive}`,
        }}>
          {String(sceneIndex + 1).padStart(2, '0')} · {TYPE_BADGES.text}
        </span>
        <h2 style={{margin: 0, fontFamily: theme.fontDisplay, fontSize: 60, fontWeight: 850, color: theme.text, lineHeight: 1.2}}>
          {scene.title}
        </h2>
        {scene.subtitle ? (
          <div style={{marginTop: 14, fontFamily: theme.fontBody, fontSize: 26, color: theme.muted}}>
            {scene.subtitle}
          </div>
        ) : null}
      </div>

      <div style={{
        width: '100%', maxWidth: 1420,
        display: 'grid',
        gridTemplateColumns: `repeat(${Math.max(1, cols)}, 1fr)`,
        gap: 22,
      }}>
        {steps.map((step, idx) => {
          const revealed = frame >= step.triggerFrame;
          const active = frame >= step.triggerFrame && frame < step.highlightEndFrame;
          const pop = spring({frame: frame - step.triggerFrame, fps, config: {damping: 15, stiffness: 220}});
          return (
            <div
              key={step.index}
              style={{
                padding: '30px 28px', borderRadius: 20,
                background: active ? theme.surfaceActive : theme.surface,
                border: `2.5px solid ${active ? theme.borderActive : revealed ? `${theme.accent}55` : theme.border}`,
                boxShadow: active ? `0 20px 50px ${theme.accentGlow}` : 'none',
                display: 'flex', alignItems: 'center', gap: 20,
                opacity: revealed ? 1 : 0.16,
                transform: `scale(${revealed ? (0.94 + pop * 0.06) * (active ? 1.03 + beatPulse * 0.015 : 1) : 0.9})`,
              }}
            >
              <div style={{
                width: 56, height: 56, borderRadius: 16, flexShrink: 0,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                background: revealed ? theme.accent : `${theme.muted}25`,
                color: revealed ? (theme.isLight ? '#FFFFFF' : '#060A14') : theme.muted,
                fontFamily: theme.fontMono, fontSize: 22, fontWeight: 850,
              }}>
                {String(idx + 1).padStart(2, '0')}
              </div>
              <div>
                <div style={{fontFamily: theme.fontDisplay, fontSize: 34, fontWeight: 780, color: theme.text, lineHeight: 1.25}}>
                  {step.label}
                </div>
                {step.detail ? (
                  <div style={{marginTop: 6, fontFamily: theme.fontBody, fontSize: 19, color: theme.muted}}>
                    {step.detail}
                  </div>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export const MotionStage: React.FC<{
  scene: Scene;
  choreo: SceneChoreography;
  theme: VisualTheme;
  rhythm?: RhythmData;
}> = ({scene, choreo, theme, rhythm}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const globalFrame = scene.startFrame + frame;
  const {beatPulse, downbeatPulse} = getBeatState(globalFrame, rhythm);

  // 干脆利落的场景切换转场（5 种交替，拒绝呆板淡入）
  const enterSpring = spring({frame, fps, config: {damping: 20, stiffness: 210}});
  const exitAlpha = interpolate(frame, [scene.durationInFrames - 6, scene.durationInFrames], [1, 0], clamp);

  let transTransform = '';
  const beatCameraZoom = 1 + downbeatPulse * 0.011;
  if (choreo.transition === 'slide-left') {
    transTransform = `translateX(${interpolate(enterSpring, [0, 1], [110, 0])}px) scale(${beatCameraZoom})`;
  } else if (choreo.transition === 'slide-right') {
    transTransform = `translateX(${interpolate(enterSpring, [0, 1], [-110, 0])}px) scale(${beatCameraZoom})`;
  } else if (choreo.transition === 'wipe-up') {
    transTransform = `translateY(${interpolate(enterSpring, [0, 1], [76, 0])}px) scale(${beatCameraZoom})`;
  } else if (choreo.transition === 'scale-drop') {
    transTransform = `scale(${interpolate(enterSpring, [0, 1], [1.09, 1]) * beatCameraZoom})`;
  } else {
    transTransform = `scale(${interpolate(enterSpring, [0, 1], [0.94, 1]) * beatCameraZoom})`;
  }

  // 当前正在说的短语聚焦徽章（每 2-3 秒自动刷新，不与底部字幕冲突）
  const activeCallout = choreo.callouts.find((c) => frame >= c.startFrame && frame <= c.endFrame + 10);

  return (
    <div style={{position: 'absolute', inset: 0, opacity: Math.min(enterSpring, exitAlpha), transform: transTransform}}>
      {scene.type === 'hero' ? (
        <HeroStage
          scene={scene}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
          downbeatPulse={downbeatPulse}
        />
      ) : scene.type === 'flow' ? (
        <FlowStage
          scene={scene}
          sceneIndex={choreo.sceneIndex}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
        />
      ) : scene.type === 'compare' ? (
        <CompareStage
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
        <TakeawayStage
          scene={scene}
          sceneIndex={choreo.sceneIndex}
          steps={choreo.steps}
          theme={theme}
          frame={frame}
          fps={fps}
          beatPulse={beatPulse}
        />
      )}

      {/* 顶部右侧：随口播实时切换的节奏聚焦短签 */}
      {activeCallout && scene.type !== 'hero' ? (
        <div style={{
          position: 'absolute', top: 88, right: 104,
          display: 'inline-flex', alignItems: 'center', gap: 10,
          padding: '9px 18px', borderRadius: 12,
          background: theme.surface, border: `1.5px solid ${theme.borderActive}`,
          boxShadow: `0 8px 24px ${theme.accentGlow}`,
          transform: `scale(${1 + beatPulse * 0.025})`,
        }}>
          <span style={{width: 8, height: 8, borderRadius: '50%', background: theme.accent}} />
          <span style={{fontFamily: theme.fontBody, fontSize: 18, fontWeight: 650, color: theme.text}}>
            {activeCallout.text}
          </span>
        </div>
      ) : null}
    </div>
  );
};
