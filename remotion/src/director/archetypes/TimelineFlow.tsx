import React from 'react';
import {interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {EASING, SPRING_SNAPPY, clamp01, easeSpring} from '../../motion/primitives';
import {MaskedRevealText, textAlpha} from '../../motion/Typography';
import type {ArchetypeComponentProps, VisualStep} from '../types';
import type {VisualTheme} from '../themes';
import {ArchetypeStage, KickerLabel, STAGE_INSET, fitFontSize, useAccentPulse} from './shared';

type Pt = {x: number; y: number};

/** 平滑 Catmull-Rom → 三次贝塞尔路径（纯函数） */
const smoothPath = (pts: Pt[]): string => {
  if (pts.length < 2) return '';
  let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const c1x = p1.x + (p2.x - p0.x) / 6;
    const c1y = p1.y + (p2.y - p0.y) / 6;
    const c2x = p2.x - (p3.x - p1.x) / 6;
    const c2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
  }
  return d;
};

/** 沿折线近似弧长采样，用于光点平滑沿轨道滑行 */
const buildSamples = (pts: Pt[], perSeg = 24): Pt[] => {
  const out: Pt[] = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i];
    const b = pts[i + 1];
    for (let s = 0; s < perSeg; s++) {
      const t = s / perSeg;
      out.push({x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t});
    }
  }
  out.push(pts[pts.length - 1]);
  return out;
};

const VIEW_W = 1624;
const VIEW_H = 500;

/**
 * 过程时间线推演（TimelineFlow）
 *
 * 流光沿非对称起伏光轨平滑绘制，节点依次弹性点亮并浮出说明卡；
 * 节点间保持 >380px 横向间距，画面通透无遮挡。
 */
export const TimelineFlow: React.FC<ArchetypeComponentProps> = ({shot, payload, theme}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const rawSteps = (payload.steps || []).filter((s) => s && s.label);
  const fallbackSteps: VisualStep[] = (payload.emphasisWords || []).map((w) => ({label: w, detail: ''}));
  const source = rawSteps.length >= 2 ? rawSteps : fallbackSteps;
  const steps: VisualStep[] = (source.length >= 3 ? source : [
    ...source,
    {label: '持续演化', detail: payload.headline || ''},
    {label: '闭环验证', detail: ''},
  ]).slice(0, 4);
  while (steps.length < 3) {
    steps.push({label: `阶段 ${steps.length + 1}`, detail: ''});
  }

  const n = steps.length;
  const nodes: Pt[] = steps.map((_, i) => ({
    x: n === 1 ? VIEW_W * 0.5 : VIEW_W * (0.11 + (0.78 * i) / (n - 1)),
    y: i % 2 === 0 ? 168 : 238,
  }));
  const samples = buildSamples(nodes);
  const pathD = smoothPath(nodes);

  const drawProgress = interpolate(frame, [4, Math.max(30, Math.round(shot.durationInFrames * 0.68))], [0, 1], {
    easing: EASING.cinema,
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const samplesPos = clamp01(drawProgress) * (samples.length - 1);
  const sIdx = Math.min(samples.length - 2, Math.floor(samplesPos));
  const sFrac = samplesPos - sIdx;
  const dot: Pt = {
    x: samples[sIdx].x + (samples[sIdx + 1].x - samples[sIdx].x) * sFrac,
    y: samples[sIdx].y + (samples[sIdx + 1].y - samples[sIdx].y) * sFrac,
  };

  const headline = (payload.headline || shot.text || '').trim();
  const kicker = (payload.kicker || 'EVOLUTION · 推演路径').trim();
  const pulse = useAccentPulse(shot.beatAccentFrames);
  const pathLength = VIEW_W * 1.15;

  return (
    <ArchetypeStage theme={theme}>
      <div
        style={{
          position: 'absolute',
          left: STAGE_INSET.left,
          right: STAGE_INSET.right,
          top: STAGE_INSET.top,
          bottom: STAGE_INSET.bottom,
          display: 'flex',
          flexDirection: 'column',
          gap: 18,
        }}
      >
        <div style={{display: 'flex', flexDirection: 'column', gap: 12, maxWidth: '82%'}}>
          <KickerLabel text={kicker} theme={theme} fontSize={18} />
          <MaskedRevealText
            text={headline || '过程推演'}
            delay={0}
            color={theme.text}
            accent={theme.accent}
            style={{
              fontFamily: theme.fontDisplay,
              fontSize: fitFontSize(headline, [[14, 50], [20, 42]], 36),
              fontWeight: theme.headlineWeight,
              lineHeight: 1.16,
              letterSpacing: `${theme.headlineTracking}em`,
            }}
          />
        </div>

        <div style={{position: 'relative', flex: 1, minHeight: 0}}>
          <svg
            width="100%"
            height="100%"
            viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
            preserveAspectRatio="none"
            style={{position: 'absolute', inset: 0, overflow: 'visible'}}
          >
            {/* 底轨：极淡基线 */}
            <path d={pathD} fill="none" stroke={textAlpha(theme.accent, theme.isLight ? 0.18 : 0.20)} strokeWidth={2} strokeDasharray="4 8" />
            {/* 流光主轨：strokeDashoffset 非线性绘制 */}
            <path
              d={pathD}
              fill="none"
              stroke={theme.accent}
              strokeWidth={3.5}
              strokeLinecap="round"
              strokeDasharray={pathLength}
              strokeDashoffset={pathLength * (1 - drawProgress)}
            />
          </svg>

          {/* 沿光轨滑行的高亮光点（DOM 圆点避免 SVG 非等比拉伸） */}
          <div
            aria-hidden
            style={{
              position: 'absolute',
              left: `${(dot.x / VIEW_W) * 100}%`,
              top: `${(dot.y / VIEW_H) * 100}%`,
              width: 14,
              height: 14,
              marginLeft: -7,
              marginTop: -7,
              borderRadius: '50%',
              background: theme.accentBright,
              boxShadow: `0 0 ${(22 + 16 * pulse).toFixed(1)}px ${theme.accent}`,
            }}
          />

          {nodes.map((pt, i) => {
            const trigger = (i / n) * 0.82;
            const localSpring = easeSpring(frame, fps, SPRING_SNAPPY, 6 + i * 7);
            const lit = clamp01((drawProgress - trigger) / 0.18);
            const nodeScale = 0.78 + 0.22 * localSpring + 0.06 * pulse * lit;
            const glowAlpha = 0.22 + 0.38 * lit + 0.2 * pulse * lit;

            return (
              <div
                key={`node-${i}`}
                style={{
                  position: 'absolute',
                  left: `${(pt.x / VIEW_W) * 100}%`,
                  top: `${(pt.y / VIEW_H) * 100}%`,
                  transform: 'translate(-50%, -50%)',
                  width: 0,
                  height: 0,
                  zIndex: 3,
                }}
              >
                {/* 节点圆盘 */}
                <div
                  style={{
                    position: 'absolute',
                    left: -31,
                    top: -31,
                    width: 62,
                    height: 62,
                    borderRadius: '50%',
                    background: theme.glassSurface,
                    border: `2px solid ${textAlpha(theme.accent, 0.35 + 0.65 * lit)}`,
                    boxShadow: `0 10px 32px ${textAlpha(theme.accent, 0.14)}, 0 0 ${(12 + 26 * lit).toFixed(1)}px ${textAlpha(theme.accent, glowAlpha * 0.5)}`,
                    transform: `scale(${nodeScale.toFixed(4)})`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontFamily: theme.fontMono,
                    fontSize: 21,
                    fontWeight: 800,
                    color: lit > 0.4 ? theme.accent : theme.muted,
                  }}
                >
                  {String(i + 1).padStart(2, '0')}
                </div>

                {/* 步骤文案：居中窄栏，与相邻节点保持充足间距 */}
                <div
                  style={{
                    position: 'absolute',
                    top: 48,
                    left: -152,
                    width: 304,
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: 'center',
                    gap: 8,
                    textAlign: 'center',
                    transform: `translateY(${((1 - localSpring) * 24).toFixed(1)}px)`,
                  }}
                >
                  <div
                    style={{
                      fontFamily: theme.fontDisplay,
                      fontSize: fitFontSize(steps[i].label, [[6, 28], [10, 24]], 21),
                      fontWeight: 700,
                      color: lit > 0.25 ? theme.text : theme.muted,
                      lineHeight: 1.3,
                    }}
                  >
                    {steps[i].label}
                  </div>
                  {steps[i].detail ? (
                    <div style={{fontSize: 18, lineHeight: 1.45, color: theme.muted, maxWidth: 280}}>
                      {steps[i].detail}
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </ArchetypeStage>
  );
};

export default TimelineFlow;
